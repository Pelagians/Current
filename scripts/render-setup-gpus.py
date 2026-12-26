#!/usr/bin/env python3
"""Refresh the offline PCI catalogue using NVIDIA's published driver data only."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import urllib.request

OUTPUT = Path(__file__).resolve().parents[1] / 'files/setup/usr/share/current/setup-compatibility.json'
BASE = 'https://developer.download.nvidia.com/compute/cuda/repos/rhel9'
# Check both architectures before sharing PCI records across them.
INPUTS = {
    '580.196.11': {
        'x86_64': '216fdbebb7b9433d0cb8b82b208d137976ceb9191e7a796d6a6765d82df86925',
        'aarch64': '8ca3f87eae190972d3c8c47d6448e5ba1551e50485a4e8ed935fb8d199ec59d4',
    },
    '620.70.10': {
        'x86_64': '2e8c2bc6af93c20c8678c333e704fe161400bd4da1d0a3303e56e7f8203f3708',
        'aarch64': '03bdd4230986fc382d0cbb7a0f988a95ee339f6ad699534c17827668e9f99fc7',
    },
}


def tables(version, directory):
    previous = None
    for arch, digest in INPUTS[version].items():
        repo = 'sbsa' if arch == 'aarch64' else arch
        name = f'nvidia-driver-{version}-1.el9.{arch}.rpm'
        if directory:
            rpm = (directory / name).read_bytes()
        else:
            with urllib.request.urlopen(f'{BASE}/{repo}/{name}', timeout=60) as response:
                rpm = response.read()
        if hashlib.sha256(rpm).hexdigest() != digest:
            raise ValueError(f'Unexpected NVIDIA RPM checksum for {name}')
        # Read one metadata file on stdout. No RPM installation or scriptlets.
        archive = subprocess.check_output(['rpm2cpio', '-'], input=rpm)
        data = subprocess.check_output(['cpio', '--quiet', '-i', '--to-stdout',
                                        './usr/share/doc/nvidia-driver/supported-gpus.json'], input=archive)
        if previous is not None and previous != data:
            raise ValueError('NVIDIA PCI tables differ by architecture; review before sharing')
        previous = data
    return json.loads(previous)['chips']


def records(chips, driver):
    result = {}
    for chip in chips:
        if 'legacybranch' in chip:
            continue
        features = chip['features']
        if driver == 'nvidia-open':
            if 'kernelopen' not in features:
                continue
        elif 'kernelopen' in features and 'gsp_proprietary_supported' not in features:
            # Open-only platforms, including Blackwell and Grace Hopper.
            continue
        fields = ['devid']
        if 'subvendorid' in chip or 'subdevid' in chip:
            fields += ['subvendorid', 'subdevid']
        if not all(re.fullmatch(r'0x[0-9a-fA-F]{4}', chip[field]) for field in fields):
            raise ValueError('Invalid PCI metadata')
        key = ':'.join(chip[field][2:].lower() for field in fields)
        if key in result:
            raise ValueError(f'Duplicate PCI entry {key}')
        result[key] = chip['name'].removeprefix('NVIDIA ')
    return result


def render(directory):
    old, new = INPUTS
    branches = {'nvidia-open': records(tables(new, directory), 'nvidia-open'),
                'nvidia-580': records(tables(old, directory), 'nvidia-580')}
    entries = {}
    for key in sorted(set.union(*(set(table) for table in branches.values()))):
        generic = key.split(':')[0]
        drivers = [d for d, table in branches.items() if key in table or generic in table]
        name = next(table[key] for table in branches.values() if key in table)
        # Collapse redundant OEM aliases only where a generic match exists.
        if generic in entries and drivers == entries[generic]['drivers']:
            continue
        entries[key] = {'name': name, 'drivers': drivers}
    header = {'schema': 2, 'qualification': 'experimental',
              'cpu_levels': {'fedora': 1, 'alma9': 2, 'alma10': 3},
              'nvidia_versions': {'nvidia-580': old, 'nvidia-open': new}}
    lines = [f'  "{k}": {json.dumps(v)}' for k, v in header.items()]
    devices = [f'    "{k}": {json.dumps(v)}' for k, v in entries.items()]
    return '{' + '\n' + ',\n'.join(lines) + ',\n  "nvidia": {\n' + ',\n'.join(devices) + '\n  }\n}\n'


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--directory', type=Path, help='Directory of previously downloaded pinned RPMs')
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    content = render(args.directory)
    if args.check:
        if content != OUTPUT.read_text():
            raise SystemExit('Regenerate the GPU catalogue')
    else:
        OUTPUT.write_text(content)
