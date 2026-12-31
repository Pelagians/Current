"""Privileged staging and durable receipts. No terminal or questionnaire logic."""
import fcntl
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
from contextlib import contextmanager

from .hardware import kernel_restriction

DIGEST = re.compile(r'sha256:[0-9a-f]{64}')
BOOTSTRAP = Path('/usr/share/current/bootstrap')
PHASES = {'not-configured', 'image-selected', 'image-staged', 'destination-booted',
          'complete', 'recovery-required'}


class SetupError(RuntimeError):
    pass


def command(args, timeout=60):
    try:
        result = subprocess.run(args, text=True, capture_output=True, timeout=timeout,
                                env=dict(os.environ, LC_ALL='C'))
    except (OSError, subprocess.TimeoutExpired) as error:
        raise SetupError(f'{args[0]} failed: {error}') from error
    if result.returncode:
        raise SetupError(f'{args[0]} failed ({result.returncode}): {result.stderr.strip()}')
    return result.stdout


def status(run=command):
    value = json.loads(run(['bootc', 'status', '--json']))
    if (not isinstance(value, dict) or not isinstance(value.get('status'), dict)
            or not isinstance(value['status'].get('booted'), dict) or not value['status']['booted']
            or not isinstance(value.get('spec', {}), dict)):
        raise SetupError('No booted bootc deployment found; refusing to stage')
    if value['status'].get('readOnly'):
        raise SetupError('Read-only bootc host cannot be configured')
    if value['status']['booted'].get('incompatible'):
        raise SetupError('Booted deployment has incompatible local changes')
    return dict(value['status'], bootOrder=value.get('spec', {}).get('bootOrder', 'default'))


def available(run=command, source=None):
    """Check before resolving a destination and again just before switching."""
    current = status(run)
    rollback = current.get('rollbackQueued') or current.get('bootOrder') == 'rollback'
    if source is not None and (current.get('staged') or rollback or current['booted'] != source):
        raise SetupError('Deployment changed during validation; inspect bootc status before retry')
    if current.get('staged'):
        raise SetupError('An existing bootc deployment is staged; inspect bootc status before proceeding')
    if rollback:
        raise SetupError('A rollback is pending')
    return current['booted']


def image(slot):
    item = slot.get('image') if isinstance(slot, dict) else None
    if not isinstance(item, dict) or not isinstance(item.get('image'), dict):
        return None, None
    return item['image'].get('image'), item.get('imageDigest')


class Store:
    def __init__(self, directory=Path('/var/lib/current/setup')):
        self.directory = directory
        self.path = directory / 'state.json'

    @contextmanager
    def locked(self):
        self.directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        with (self.directory / 'lock').open('a') as handle:
            try:
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as error:
                raise SetupError('Setup is already running in another session') from error
            yield

    def load(self):
        if not self.path.exists():
            return {'schema': 1, 'phase': 'not-configured', 'history': []}
        try:
            state = json.loads(self.path.read_text())
            if state.get('schema') != 1 or state['phase'] not in PHASES or not isinstance(state['history'], list):
                raise ValueError('invalid state')
            if state['phase'] != 'not-configured':
                if not isinstance(state.get('candidate'), dict) or not isinstance(state.get('source'), dict):
                    raise ValueError('missing selection/source receipt')
            if state['phase'] in ('image-staged', 'destination-booted', 'complete'):
                if (not DIGEST.fullmatch(state.get('digest', '')) or not isinstance(state.get('target'), str)
                        or not state['target'].endswith('@' + state['digest'])):
                    raise ValueError('missing destination receipt')
            if state['phase'] == 'complete' and state.get('accepted_by_user') is not True:
                raise ValueError('missing completion receipt')
            return state
        except (ValueError, KeyError, TypeError) as error:
            raise SetupError('Setup state is damaged; preserve state.json and inspect recovery documentation') from error

    def save(self, state, phase, **values):
        state = dict(state, **values, phase=phase)
        state['history'] = state.get('history', []) + [phase]
        fd, name = tempfile.mkstemp(dir=self.directory, prefix='.state-')
        try:
            with os.fdopen(fd, 'w') as handle:
                json.dump(state, handle, indent=2)
                handle.write('\n')
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(name, self.path)
            directory_fd = os.open(self.directory, os.O_DIRECTORY)
            try:
                os.fsync(directory_fd)
            finally:
                os.close(directory_fd)
        finally:
            if os.path.exists(name):
                os.unlink(name)
        return state


def _same_image(slot, state):
    ref, digest = image(slot)
    return bool(state.get('target') and ref == state['target'] and isinstance(digest, str)
                and DIGEST.fullmatch(digest) and digest == state.get('digest'))


def matches(slot, state):
    return _same_image(slot, state) and slot['image']['image'].get('signature') == 'containerPolicy'


def restart_source(state, run=command):
    """Offer a new setup after completion only on the original bootstrap."""
    if state['phase'] != 'complete' or not BOOTSTRAP.is_file():
        return None
    ref, digest = image(state['source'])
    source = available(run)
    if isinstance(ref, str) and ref and isinstance(digest, str) and DIGEST.fullmatch(digest):
        if image(source) == (ref, digest):
            return source  # Local rollback to the original embedded deployment.
        # containers-storage reserializes the ISO payload. A signed registry
        # return must match the original immutable native pin, not that local
        # manifest. Never infer this equivalence for a tag or an unsigned slot.
        if (re.fullmatch(r'ghcr\.io/pelagians/current-bootstrap-(?:x86_64|aarch64)@sha256:[0-9a-f]{64}', ref)
                and matches(source, {'target': ref, 'digest': ref.split('@')[1]})):
            return source
    raise SetupError('Bootstrap does not match the original setup source. Inspect bootc status before recovery.')


def reconcile(store, run=command, boot_id=None):
    state = store.load()
    if state['phase'] in ('not-configured', 'complete'):
        return state
    current = status(run)
    for name, phase in (('booted', 'destination-booted'), ('staged', 'image-staged')):
        slot = current.get(name)
        if not _same_image(slot, state):
            continue
        error = None
        if not matches(slot, state):
            phase = 'recovery-required'
            error = f'The {name} destination lacks enforced containerPolicy. Inspect bootc status before proceeding.'
        if state['phase'] != phase or state.get('error') != error:
            state = store.save(state, phase, error=error)
        return state
    boot_id = boot_id or Path('/proc/sys/kernel/random/boot_id').read_text().strip()
    if state['phase'] in ('image-staged', 'destination-booted') or (
            state.get('stage_boot_id') and state['stage_boot_id'] != boot_id):
        state = store.save(state, 'recovery-required', error='Expected destination is neither booted nor staged; '
                           'rollback or interrupted staging requires review')
    return state


def resolve(candidate, run=command):
    reference = candidate['reference']
    arch = {'x86_64': 'amd64', 'aarch64': 'arm64'}[candidate['architecture']]
    # Registry access is the network preflight. Do not confuse "NM connected"
    # with reachability, and do not reject a working manually configured network.
    raw = json.loads(run(['skopeo', 'inspect', '--raw', 'docker://' + reference]))
    if not isinstance(raw, dict) or not isinstance(raw.get('manifests'), list):
        raise SetupError('Destination must be a published shared multi-architecture index')
    if any(not isinstance(entry, dict) or not isinstance(entry.get('platform'), dict) for entry in raw['manifests']):
        raise SetupError('Invalid destination index descriptors')
    children = [entry for entry in raw['manifests']
                if entry.get('platform', {}).get('architecture') == arch
                and entry.get('platform', {}).get('os') == 'linux'
                and entry.get('platform', {}).get('variant', '') in ('', 'v8')]
    if (len(children) != 1 or not isinstance(children[0].get('digest'), str)
            or not DIGEST.fullmatch(children[0]['digest'])):
        raise SetupError('Missing, duplicate or invalid native image metadata')
    digest = children[0]['digest']
    target = reference.rsplit(':', 1)[0] + '@' + digest
    metadata = json.loads(run(['skopeo', 'inspect', '--override-arch', arch, 'docker://' + target]))
    if not isinstance(metadata, dict) or not isinstance(metadata.get('Labels'), dict):
        raise SetupError('Invalid destination configuration metadata')
    labels = metadata['Labels']
    if (metadata.get('Architecture') != arch or metadata.get('Os') != 'linux'
            or metadata.get('Digest') != digest or labels.get('containers.bootc') != '1'
            or labels.get('io.current.setup-api') != '2'
            or not isinstance(labels.get('org.opencontainers.image.revision'), str)
            or not re.fullmatch(r'[0-9a-f]{40}', labels['org.opencontainers.image.revision'])):
        raise SetupError('Destination architecture, digest, bootc, setup-api or revision metadata is invalid; require Current setup API 2 with EFI rebase protection')
    return target, digest, labels['org.opencontainers.image.revision']


def check_policy(target, policy_path=Path('/etc/containers/policy.json'),
                 key_path=Path('/usr/share/current/cosign.pub')):
    policy = json.loads(policy_path.read_text())
    # A tag belongs to the final path component. Keep registry ports intact.
    parent, _, name = target.split('@', 1)[0].rpartition('/')
    repository = parent + '/' + name.split(':', 1)[0]
    scopes = policy.get('transports', {}).get('docker', {})
    # containers/image gives exact tagged/digested references precedence over
    # repository, namespace, registry, wildcard-domain and default scopes.
    parts = repository.split('/')
    domain = parts[0].split('.')
    order = [target] + ['/'.join(parts[:size]) for size in range(len(parts), 0, -1)]
    order += ['*.' + '.'.join(domain[start:]) for start in range(1, len(domain))] + ['']
    scope = next((key for key in order if key in scopes), None)
    rules = scopes[scope] if scope is not None else policy.get('default', [])
    # Require the repository key and identity binding; never trust permissive
    # fallback policy. More restrictive extra rules remain in force in bootc.
    for rule in rules:
        if (rule.get('type') == 'sigstoreSigned'
                and rule.get('signedIdentity', {}).get('type') == 'matchRepository'
                and rule.get('keyPath') and Path(rule['keyPath']).read_bytes() == key_path.read_bytes()):
            return
    raise SetupError('Effective container policy does not require the Current repository signing key')


def stage(store, candidate, hardware, run=command, policy_check=check_policy, boot_id=None, restart=False):
    """Caller supplies a candidate freshly recomputed from native hardware."""
    restriction = kernel_restriction(hardware, candidate['platform'])
    if restriction:
        raise SetupError(restriction)
    state = store.load()
    source = restart_source(state, run) if restart else None
    if source:
        # Preserve prior acceptance through cancellation and across retries. Only
        # replace the transaction when the user accepts the new staging review.
        state = {'schema': 1, 'history': state['history'],
                 'previous_completion': {'target': state['target'], 'digest': state['digest']}}
    elif state['phase'] in ('complete', 'destination-booted', 'image-staged'):
        raise SetupError('Reconcile/resume the existing transaction before staging another image')
    else:
        source = available(run)
        if _same_image(source, state) and not matches(source, state):
            raise SetupError('Booted destination lacks enforced containerPolicy. Return to the bootstrap for recovery.')
    state = store.save(state, 'image-selected', candidate=candidate, hardware=hardware,
                       target=None, digest=None, revision=None, stage_boot_id=None, error=None, source=source)
    try:
        target, digest, revision = resolve(candidate, run)
        policy_check(target)
        boot_id = boot_id or Path('/proc/sys/kernel/random/boot_id').read_text().strip()
        state = store.save(state, 'image-selected', target=target, digest=digest, revision=revision,
                           stage_boot_id=boot_id)
        available(run, source)
        run(['bootc', 'switch', '--enforce-container-sigpolicy', '--retain', target], timeout=7200)
        if not matches(status(run).get('staged'), state):
            raise SetupError('bootc returned success without the expected policy-verified staged deployment')
        return store.save(state, 'image-staged')
    except (SetupError, OSError, ValueError, KeyboardInterrupt) as error:
        store.save(state, 'recovery-required', error=str(error) or 'Interrupted; reconcile before retry')
        raise


def complete(store, run=command):
    state = reconcile(store, run)
    if state['phase'] == 'complete':
        return state
    if state['phase'] != 'destination-booted' or not matches(status(run).get('booted'), state):
        raise SetupError('Completion requires the exact destination to be booted')
    # Explicit user acceptance of networking/login is separate from digest observation.
    return store.save(state, 'complete', accepted_by_user=True)
