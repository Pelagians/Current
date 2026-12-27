#!/usr/bin/env python3
"""Rebuild pinned native COSMIC RPMs in disposable containers, never on the host."""
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import urllib.request

from cosmic_repair import patch_bytes, patch_names, repaired_version

ROOT = Path(__file__).resolve().parents[1]
INPUTS = ROOT / 'packages/cosmic-repairs'


def run(*command):
    subprocess.run(command, check=True)


def file_hash(path):
    # EL9's native Python is 3.9, before hashlib.file_digest was introduced.
    digest = hashlib.sha256()
    with path.open('rb') as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def patch_spec(text, release, *, wayland=False):
    # Native autosetup already applies all declared patches with -p1. Keep the
    # vendor's build, install, test, dependency and license handling intact.
    text, count = re.subn(r'^Release:.*$', 'Release: ' + release, text, flags=re.M)
    if count != 1 or text.count('%autosetup ') != 1 or 'Patch900:' in text:
        raise ValueError('Unexpected native spec structure')
    text, count = re.subn(r'^(Source2:.*)$', r'\1\nPatch900: current-repair.patch', text, flags=re.M)
    if count != 1:
        raise ValueError('Missing native vendored source declaration')
    if wayland:
        # The patch pins both old and new hashes for the edited vendored
        # files. Leave Cargo verification enabled for the full dependency.
        prep = '%autosetup -n %{crate} -p1 -a1'
        if text.count(prep) != 1:
            raise ValueError('Unexpected native welcome vendor extraction')
        text = text.replace(prep, prep + '\nsed -i -f current-iced-checksums.sed vendor/iced_winit/.cargo-checksum.json')
    # SRPMs have no packaging Git history. Fedora 44 also no longer publishes
    # the old standalone rpmautospec macro package. Record this local rebuild
    # explicitly rather than requiring the source packager's Git automation.
    if text.count('%autochangelog') > 1:
        raise ValueError('Unexpected native changelog structure')
    text = text.replace('%autochangelog', '* Fri Oct 23 2026 Current Project\n'
                        '- Apply the pinned Current COSMIC repair.')
    return text


def build(distribution, package, output):
    if not Path('/run/.containerenv').exists() and not Path('/.dockerenv').exists():
        raise ValueError('Native RPM rebuild must run inside a disposable container')
    configuration = json.loads((INPUTS / 'sources.json').read_text())[distribution]
    source = configuration['packages'][package]
    native = subprocess.check_output(['rpm', '-q', '--qf', '%{VERSION}-%{RELEASE}', package], text=True)
    if native != source['version']:
        raise ValueError(f'Pinned source does not match installed {package}: {native}')
    output.mkdir(parents=True, exist_ok=True)
    # bootc /opt points into /var; installed-OS tmpfiles have not run in this
    # disposable build container. Native EL9 GCC toolsets install below /opt/rh.
    Path('/var/opt').mkdir(parents=True, exist_ok=True)
    Path('/var/roothome').mkdir(parents=True, exist_ok=True)
    dnf = shutil.which('dnf4') or shutil.which('dnf')
    run(dnf, '-y', 'install', 'dnf-plugins-core', 'rpm-build', 'rpmdevtools')
    with tempfile.TemporaryDirectory(prefix='cosmic-rpm-') as directory:
        top = Path(directory)
        archive = top / 'source.src.rpm'
        with urllib.request.urlopen(source['url'], timeout=120) as response, archive.open('wb') as handle:
            shutil.copyfileobj(response, handle)
        digest = file_hash(archive)
        if digest != source['sha256']:
            raise ValueError('Source RPM checksum mismatch')
        run('rpm', '-i', '--define', f'_topdir {top}', str(archive))
        spec = top / 'SPECS' / (package + '.spec')
        spec.write_text(patch_spec(spec.read_text(), repaired_version(source).split('-', 1)[1],
                                   wayland='wayland_patch' in source))
        patch = patch_bytes(INPUTS, source)
        (top / 'SOURCES/current-repair.patch').write_bytes(patch)
        run(dnf, '-y', 'builddep', str(spec))
        # The SRPM contains vendored Cargo inputs. Refuse registry/Git updates.
        os.environ['CARGO_NET_OFFLINE'] = 'true'
        os.environ['CARGO_BUILD_JOBS'] = '2'
        os.environ['CARGO_HOME'] = str(top / 'cargo-home')
        run('rpmbuild', '-ba', '--define', f'_topdir {top}',
            '--define', 'debug_package %{nil}', str(spec))
        rpms = list((top / 'RPMS').glob('*/' + package + '-[0-9]*.rpm'))
        if len(rpms) != 1:
            raise ValueError('Expected exactly one repaired native package')
        rpm = rpms[0]
        shutil.copyfile(rpm, output / rpm.name)
        source_rpms = list((top / 'SRPMS').glob('*.src.rpm'))
        if len(source_rpms) != 1:
            raise ValueError('Missing patched source RPM')
        shutil.copyfile(source_rpms[0], output / source_rpms[0].name)
        receipt = dict(distribution=distribution, package=package, native_version=native,
                       source=source, base=configuration['base'], base_revision=configuration['base_revision'],
                       builder_script_sha256=file_hash(Path(__file__)),
                       patch_sha256=hashlib.sha256(patch).hexdigest(),
                       rpm=rpm.name, rpm_sha256=file_hash(rpm))
        (output / (package + '.json')).write_text(json.dumps(receipt, indent=2) + '\n')


def matrix(seed_run):
    available = set()
    previous_config, previous_patches = {}, {}
    def previous_file(path):
        document = json.loads(subprocess.check_output([
            'gh', 'api', f'repos/{repository}/contents/{path}?ref={previous["head_sha"]}'], text=True))
        if document.get('encoding') != 'base64' or document.get('size', 0) > 256 * 1024:
            raise ValueError('Invalid seed source file')
        return base64.b64decode(document['content'].replace('\n', ''), validate=True)
    if seed_run:
        if not re.fullmatch(r'[0-9]+', seed_run):
            raise ValueError('Invalid seed run identity')
        repository = os.environ['GITHUB_REPOSITORY']
        endpoint = f'repos/{repository}/actions/runs/{seed_run}'
        previous = json.loads(subprocess.check_output(['gh', 'api', endpoint], text=True))
        if (previous.get('status') != 'completed' or previous.get('head_branch') != os.environ['GITHUB_REF_NAME']
                or previous.get('head_repository', {}).get('full_name') != repository
                or previous.get('path') != '.github/workflows/build.yml'
                or previous.get('event') != 'workflow_dispatch'
                or not re.fullmatch(r'[0-9a-f]{40}', previous.get('head_sha', ''))):
            raise ValueError('Seed must be a completed builder run from this repository and branch')
        artifacts = json.loads(subprocess.check_output(['gh', 'api', endpoint + '/artifacts?per_page=100'], text=True))
        if artifacts['total_count'] > 100:
            raise ValueError('Unexpected repair artifact count')
        available = {item['name'] for item in artifacts['artifacts'] if not item['expired']}
        previous_config = json.loads(previous_file('packages/cosmic-repairs/sources.json'))
    config = json.loads((INPUTS / 'sources.json').read_text())
    # The assembler validates every reused source/base/patch/binary hash before
    # building or signing a candidate. A seed never reuses assembled images.
    rows = []
    for distro, row in config.items():
        for package, source in row['packages'].items():
            old = previous_config.get(distro, {})
            reuse = ('cosmic-repair-' + distro + '-' + package in available
                     and old.get('base') == row['base'] and old.get('base_revision') == row['base_revision']
                     and old.get('packages', {}).get(package) == source)
            if reuse:
                for name in patch_names(source):
                    if name not in previous_patches:
                        previous_patches[name] = previous_file('packages/cosmic-repairs/patches/' + name)
                    if previous_patches[name] != (INPUTS / 'patches' / name).read_bytes():
                        reuse = False
                        break
            rows.append(dict(distribution=distro, package=package, base=row['base'],
                             seed_run=seed_run if reuse else ''))
    return {'include': rows}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=['matrix', 'build'])
    parser.add_argument('--distribution', choices=['fedora', 'alma9', 'alma10'])
    parser.add_argument('--package')
    parser.add_argument('--output', type=Path)
    parser.add_argument('--seed-run', default='')
    args = parser.parse_args()
    if args.mode == 'matrix':
        print(json.dumps(matrix(args.seed_run)))
    else:
        if not all((args.distribution, args.package, args.output)):
            parser.error('build requires distribution, package and output')
        build(args.distribution, args.package, args.output)
