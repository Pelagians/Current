"""Installed Current rebase backend with isolated hardware, registry and bootc."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
import subprocess
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'files/setup/usr/lib'))
from current_setup import rebase as rb

REVISION = 'c' * 40
DIGEST = 'sha256:' + 'b' * 64
REPO = 'ghcr.io/pelagians/fedora-kde'
PIN = REPO + '@' + DIGEST
ARGV = ['--image', 'fedora-kde', '--channel', 'br-codex_unified-installer', '--revision', REVISION]


class Rebase(unittest.TestCase):
    def setUp(self):
        tmp = self.enterContext(tempfile.TemporaryDirectory())
        self.store = rb.Store(Path(tmp))
        self.enterContext(patch.object(rb, 'Store', return_value=self.store))
        self.enterContext(patch.object(rb, 'MATRIX', ROOT / 'files/base/runtime/usr/share/current/image-matrix.tsv'))
        self.enterContext(patch.object(rb, 'COMPATIBILITY', ROOT / 'files/setup/usr/share/current/setup-compatibility.json'))
        self.enterContext(patch.dict(rb.os.environ, CURRENT_REGISTRY_NAMESPACE='ghcr.io/pelagians'))
        self.enterContext(patch.object(rb.os, 'geteuid', return_value=0))
        self.machine = json.loads((ROOT / 'scripts/tests/fixtures/setup/intel-uefi.json').read_text())
        self.enterContext(patch.object(rb.hardware, 'discover', return_value=self.machine))
        self.output = self.enterContext(redirect_stdout(io.StringIO()))
        self.errors = self.enterContext(redirect_stderr(io.StringIO()))
        self.current = {'booted': {'deployment': 'previous'}}
        self.switches = []
        self.checked = []
        self.supports_origin = True
        self.signature = 'containerPolicy'
        self.real_switch = rb.switch
        self.switch = self.enterContext(patch.object(rb, 'switch', side_effect=self.stage))

    def run_command(self, args, timeout=60):
        if args == ['bootc', 'status', '--json']:
            return json.dumps({'status': self.current})
        if args == ['bootc', 'switch', '--help']:
            return '  --target-imgref' if self.supports_origin else ''
        if args[:3] == ['skopeo', 'inspect', '--raw']:
            return json.dumps({'manifests': [
                {'platform': {'os': 'linux', 'architecture': 'amd64'}, 'digest': DIGEST}]})
        if args[:3] == ['skopeo', 'inspect', '--override-arch']:
            self.assertEqual(args[-1], 'docker://' + PIN)
            return json.dumps({'Architecture': 'amd64', 'Os': 'linux', 'Digest': DIGEST,
                               'Labels': {'containers.bootc': '1', 'io.current.setup-api': '2',
                                          'org.opencontainers.image.revision': REVISION}})
        self.assertEqual(args[:4], ['bootc', 'switch', '--enforce-container-sigpolicy', '--retain'])
        self.assertEqual(args[-1], PIN)
        self.switches.append(args)
        image = REPO + ':latest' if '--target-imgref' in args else PIN
        self.current['staged'] = {'image': {'image': {'image': image, 'signature': self.signature},
                                            'imageDigest': DIGEST}}
        return ''

    def stage(self, candidate, revision):
        self.real_switch(candidate, revision, self.run_command, self.checked.append)

    def test_qualification_pins_native_revision_and_leaves_setup_receipt_intact(self):
        self.store.save(self.store.load(), 'complete', source={}, candidate={}, target=PIN, digest=DIGEST,
                        accepted_by_user=True)
        before = self.store.path.read_bytes()
        with patch('builtins.input', side_effect=AssertionError('unexpected prompt')):
            self.assertEqual(rb.main(ARGV), 0, self.errors.getvalue())
        self.assertEqual(self.store.path.read_bytes(), before)
        self.assertEqual(self.checked, [PIN])
        self.assertEqual(self.switches[0][4:], [PIN])
        self.assertEqual(self.switch.call_args.args[0]['reference'], REPO + ':br-codex_unified-installer')
        receipt = self.output.getvalue().split('REBASE_STAGED=')[1].splitlines()[0]
        self.assertEqual(json.loads(receipt), dict(target=PIN, digest=DIGEST, revision=REVISION))

    def test_interactive_origin_and_pinned_fallback(self):
        with patch('builtins.input', return_value='y'):
            self.assertEqual(rb.main(['--selection', 'fedora-kde']), 0)
            self.assertEqual(self.switches[0][4:], ['--target-imgref', 'docker://' + REPO + ':latest', PIN])
            self.assertEqual(self.checked, [PIN, REPO + ':latest'])
            del self.current['staged']
            self.supports_origin = False
            self.assertEqual(rb.main(['--selection', 'fedora-kde']), 0)
            self.assertEqual(self.switches[1][4:], [PIN])
            self.assertIn('stays pinned', self.output.getvalue())

    def test_decline_or_concurrent_change_does_not_stage(self):
        with patch('builtins.input', return_value='N'):
            self.assertEqual(rb.main(['--selection', 'fedora-kde']), 0)
        def changed(prompt):
            self.current['booted']['deployment'] = 'other'
            return 'y'
        with patch('builtins.input', side_effect=changed):
            self.assertEqual(rb.main(['--selection', 'fedora-kde']), 1)
        self.assertIn('Deployment changed', self.errors.getvalue())
        self.assertFalse(self.switches)

    def test_pending_or_moved_channel_and_incomplete_setup_block_rebase(self):
        for pending in ({'rollbackQueued': True}, {'staged': {'existing': True}}):
            with patch.dict(self.current, pending):
                self.assertEqual(rb.main(ARGV), 1)
        self.assertEqual(rb.main([*ARGV[:-1], 'd' * 40]), 1)
        self.store.save(self.store.load(), 'image-selected', candidate={}, source={})
        self.assertEqual(rb.main(ARGV), 1)
        self.assertFalse(self.switches)

    def test_requires_enforced_signature_on_staged_slot(self):
        self.signature = 'insecure'
        self.assertEqual(rb.main(ARGV), 1)
        self.assertNotIn('REBASE_STAGED=', self.output.getvalue())

    def test_secure_boot_excludes_foreign_kernels_in_picker_and_pinned_mode(self):
        for state in ('enabled', 'unknown'):
            self.machine.update(secure_boot=state, efi_vendor='fedora')
            self.assertEqual(set(rb.choices(self.machine)), {'fedora-' + e for e in ('server', 'gnome', 'cosmic', 'kde')})
            for target in ('alma9-server', 'alma10-kde'):
                for args in (['--selection', target], ['--image', target, *ARGV[2:]]):
                    self.assertEqual(rb.main(args), 1)
                    self.assertIn('Secure Boot', self.errors.getvalue())
        self.switch.assert_not_called()

    def test_manual_or_incompatible_gpu_cannot_force_pinned_stage(self):
        self.machine['gpus'] = [{'vendor': '10de', 'device': 'ffff'}]
        self.assertEqual(rb.main(ARGV), 1)
        self.assertIn('interactive selection', self.errors.getvalue())
        self.machine['gpus'] = [{'vendor': '10de', 'device': '2684'}, {'vendor': '10de', 'device': '1b80'}]
        self.assertEqual(rb.main(['--image', 'fedora-kde-nvidia-open', *ARGV[2:]]), 1)
        self.assertEqual(rb.main(['--selection', 'fedora-kde-nvidia-open']), 1)
        self.assertEqual(rb.main(ARGV), 1)
        self.switch.assert_not_called()
        self.assertEqual({row['driver'] for row in rb.choices(self.machine).values()}, {'nvidia-580'})

    def test_rejects_partial_or_invalid_revision_requests(self):
        for args in (ARGV[:2], ARGV[:-2], [*ARGV[:-1], 'c' * 7],
                     [*ARGV[:3], 'latest@sha256:test', *ARGV[4:]], [*ARGV, '--selection', 'fedora-gnome']):
            with self.subTest(args=args), self.assertRaises(SystemExit):
                rb.main(args)
        self.switch.assert_not_called()

    def test_tag_policy_checks_repository_before_namespace_with_registry_port(self):
        policy = self.store.directory / 'policy.json'
        key = self.store.directory / 'key'
        key.write_text('Current')
        namespace = 'example.com:5000/pelagians'
        repo = namespace + '/fedora-kde'
        rule = {'type': 'sigstoreSigned', 'signedIdentity': {'type': 'matchRepository'}, 'keyPath': str(key)}
        for deny in (repo, repo + ':latest'):
            scopes = {namespace: [rule], deny: [{'type': 'reject'}]}
            policy.write_text(json.dumps({'transports': {'docker': scopes}}))
            with self.assertRaises(rb.SetupError):
                rb.check_policy(repo + ':latest', policy, key)

    def test_public_command_dispatches_verified_revision_with_real_argument_boundaries(self):
        root = self.store.directory
        def install(name, source):
            file = root / name
            file.write_text(source)
            file.chmod(0o755)
            return file

        # Use the actual command wrappers and argument parser. Replace only the
        # vendor locations, hardware reader, policy fixture and effective UID.
        vendor = ROOT / 'files/justfiles/usr'
        helper = (vendor / 'libexec/current-rebase').read_text()
        helper = helper.replace('"/usr/lib"', '"' + str(ROOT / 'files/setup/usr/lib') + '"')
        fixture = ROOT / 'scripts/tests/fixtures/setup/intel-uefi.json'
        helper = helper.replace('raise SystemExit(main())', f'''
from current_setup import rebase as rb
from pathlib import Path
import json
from current_setup.execution import Store
rb.os.geteuid = lambda: 0
rb.Store = lambda: Store(Path("{root}"))
rb.MATRIX = Path("{rb.MATRIX}")
rb.COMPATIBILITY = Path("{rb.COMPATIBILITY}")
rb.hardware.discover = lambda: json.loads(Path("{fixture}").read_text())
switch = rb.switch
rb.switch = lambda candidate, revision: switch(candidate, revision, policy=lambda target: None)
raise SystemExit(main())''')
        install('current-rebase', helper)
        shell = (vendor / 'local/bin/current').read_text().replace('/usr/libexec/current-rebase', str(root / 'current-rebase'))
        cli = install('current', shell)
        install('skopeo', f'''#!/bin/sh
case "$2" in
  --raw) echo '{{"manifests":[{{"platform":{{"os":"linux","architecture":"amd64"}},"digest":"{DIGEST}"}}]}}' ;;
  --override-arch) echo '{{"Architecture":"amd64","Os":"linux","Digest":"{DIGEST}","Labels":{{"containers.bootc":"1","io.current.setup-api":"2","org.opencontainers.image.revision":"{REVISION}"}}}}' ;;
  *) exit 1 ;;
esac
''')
        install('bootc', f'''#!/bin/sh
case "$*" in
  "status --json")
    if test -f staged; then
      echo '{{"status":{{"booted":{{"id":1}},"staged":{{"image":{{"image":{{"image":"{PIN}","signature":"containerPolicy"}},"imageDigest":"{DIGEST}"}}}}}}}}'
    else
      echo '{{"status":{{"booted":{{"id":1}}}}}}'
    fi ;;
  "switch --enforce-container-sigpolicy --retain {PIN}") echo "$*" > staged ;;
  *) exit 1 ;;
esac
''')
        result = subprocess.run([str(cli), 'rebase', *ARGV], cwd=root, env=dict(os.environ, PATH=str(root)),
                                stdin=subprocess.DEVNULL, text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('REBASE_STAGED=', result.stdout)
        self.assertIn(PIN, (root / 'staged').read_text())
