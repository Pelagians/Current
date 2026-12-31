"""Hardware-filtered Current rebases using the first-boot staging contracts."""
import argparse
import csv
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys

from . import hardware
from .execution import SetupError, Store, available, check_policy, command, matches, resolve, status
from .matrix import ALLOWED_PLATFORMS, DESKTOPS, FIELDS, expected_image

MATRIX = Path('/usr/share/current/image-matrix.tsv')
COMPATIBILITY = Path('/usr/share/current/setup-compatibility.json')
STABLE = 'https://raw.githubusercontent.com/Pelagians/Current/stable/files/base/runtime/usr/share/current/image-matrix.tsv'
NAMESPACE = 'ghcr.io/pelagians'
HELPER = '/usr/libexec/current-rebase'


def published(text):
    """Downloaded inventory can narrow the vendor catalogue, never add a destination."""
    reader = csv.DictReader(io.StringIO(text), delimiter='\t')
    previous = [field for field in FIELDS if field != 'legacy-image']
    if reader.fieldnames not in (FIELDS, previous, [f for f in previous if f != 'architecture']):
        raise SetupError('Downloaded image matrix has an unsupported TSV header')
    entries = set()
    for row in reader:
        if None in row or not all(row.values()):
            raise SetupError('Malformed image matrix row')
        arch = row.get('architecture', 'x86_64')
        name = expected_image(row)
        alias = name + ('-arm64' if arch == 'aarch64' else '')
        if (arch not in ('x86_64', 'aarch64') or row.get('legacy-image', alias) != alias
                or row['image'] != (name if 'legacy-image' in row else alias)):
            raise SetupError('Invalid image matrix row: image name does not match architecture')
        entries.add((arch, name))
    return entries


def choices(machine, *, interactive=True):
    rows, compatibility = hardware.catalogue(MATRIX, COMPATIBILITY)
    result = {}
    for desktop in ('server', *DESKTOPS):
        prefs = {} if desktop == 'server' else dict(role='workstation', desktop=desktop)
        plan = hardware.recommend(machine, rows, compatibility, **prefs)
        if plan['blocked']:
            raise SetupError(' '.join(plan['blocked']))
        if plan['manual_selection_required'] and not interactive:
            raise SetupError('Unknown or unqualified hardware requires an interactive selection. Run current rebase')
        for row in plan['candidates']:
            result[row['image']] = row
    return result


def pick(machine):
    arch = machine['architecture']
    print('Detected architecture: ' + arch, flush=True)
    candidates = choices(machine)
    remote = published(command(['curl', '--fail', '--silent', '--show-error', '--location',
                                '--connect-timeout', '10', '--max-time', '30', '--max-filesize', '1048576',
                                '--', os.environ.get('CURRENT_IMAGE_MATRIX_URL', STABLE)]))
    lines = {}
    for name, row in candidates.items():
        if (arch, name) in remote:
            fields = [arch, row['role'].title(), row['environment'].upper(), row['platform'], row['driver'], name]
            lines[' | '.join(fields)] = name
    if not lines:
        raise SetupError('No published images match this hardware and the installed catalogue')
    # fzf runs before elevation. Only a complete displayed choice is accepted.
    selected = subprocess.run(['fzf', '--delimiter=\\|', '--with-nth=1,2,3,4,5',
                               '--header=Architecture | Role | Environment | Platform | Driver',
                               '--prompt=Select ' + arch + ' image: '],
                              input='\n'.join(lines) + '\n', text=True, stdout=subprocess.PIPE)
    line = selected.stdout.rstrip('\n')
    if selected.returncode or line not in lines:
        raise SetupError('No valid image selected')
    return lines[line]


def switch(candidate, revision=None, run=command, policy=check_policy):
    """Fetch by immutable digest, optionally keeping a separately checked update origin."""
    source = available(run)
    target, digest, actual = resolve(candidate, run)
    if revision and actual != revision:
        raise SetupError('Destination revision differs from the requested source')
    policy(target)
    args = ['bootc', 'switch', '--enforce-container-sigpolicy', '--retain']
    origin = target
    if not revision:
        if '--target-imgref' in run(['bootc', 'switch', '--help']):
            origin = candidate['reference']
            policy(origin)
            args += ['--target-imgref', 'docker://' + origin]
            print('Future updates will follow ' + origin)
        else:
            print('This bootc lacks --target-imgref. The image stays pinned. Run current rebase for future updates.')
    receipt = dict(target=target, digest=digest, revision=actual)
    print('REBASE_RESOLVED=' + json.dumps(receipt), flush=True)
    if not revision and input('Stage this image and keep the current deployment for rollback? [y/N] ').strip().lower() not in ('y', 'yes'):
        print('Rebase cancelled.')
        return
    available(run, source)
    run([*args, target], timeout=7200)
    if not matches(status(run).get('staged'), dict(target=origin, digest=digest)):
        raise SetupError('Unexpected staged deployment or signature policy. Inspect bootc status before rebooting')
    print('REBASE_STAGED=' + json.dumps(receipt), flush=True)
    print('Reboot when ready to activate the new image.')


def main(argv=None):
    parser = argparse.ArgumentParser(prog='current rebase', allow_abbrev=False)
    parser.add_argument('--image', help='Installed matrix image name for revision-pinned staging')
    parser.add_argument('--channel', help='Use with --image and --revision for noninteractive staging')
    parser.add_argument('--revision', help='Expected full source commit')
    parser.add_argument('--selection', help=argparse.SUPPRESS)
    parser.add_argument('--namespace', default=os.environ.get('CURRENT_REGISTRY_NAMESPACE', NAMESPACE).rstrip('/'),
                        help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if any(value is not None for value in (args.image, args.channel, args.revision)):
        if (args.selection is not None or not args.image or len(args.channel or '') > 128
                or not re.fullmatch(r'latest|pr-[0-9]+|br-[A-Za-z0-9_.-]+', args.channel or '')
                or not re.fullmatch('[0-9a-f]{40}', args.revision or '')):
            parser.error('Specify --image, --channel and a full --revision together')
    if not re.fullmatch(r'[a-z0-9.-]+(?::[0-9]+)?(?:/[a-z0-9][a-z0-9_.-]*)+', args.namespace):
        parser.error('Expected a registry namespace without a tag or digest')
    try:
        image = args.image or args.selection or pick(hardware.discover())
        if os.geteuid() != 0:
            options = (['--image', image, '--channel', args.channel, '--revision', args.revision]
                       if args.revision else ['--selection', image])
            return subprocess.run(['sudo', HELPER, *options, '--namespace', args.namespace]).returncode
        store = Store()
        with store.locked():
            if store.load()['phase'] not in ('not-configured', 'complete'):
                raise SetupError('Finish or recover first boot with sudo current setup before rebasing')
            # Never trust catalogue paths, a candidate object or hardware supplied by a caller.
            machine = hardware.discover()
            platform = image.partition('-')[0]
            if platform in ALLOWED_PLATFORMS:
                restriction = hardware.kernel_restriction(machine, platform)
                if restriction:
                    raise SetupError(restriction)
            candidate = choices(machine, interactive=not args.revision).get(image)
            if not candidate:
                raise SetupError('The requested image is unavailable for this hardware')
            candidate['reference'] = args.namespace + '/' + image + ':' + (args.channel or 'latest')
            print('Selected: ' + candidate['reference'])
            for reason in candidate['reasons']:
                print('  ' + reason)
            for warning in candidate['warnings']:
                print('  Warning: ' + warning)
            switch(candidate, args.revision)
    except (SetupError, ValueError, OSError, KeyError, TypeError, csv.Error) as error:
        print('Current rebase: ' + str(error), file=sys.stderr)
        return 1
    except (EOFError, KeyboardInterrupt):
        print('Rebase interrupted. Inspect bootc status before retrying.')
        return 130
    return 0
