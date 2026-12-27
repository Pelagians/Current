"""Exercise bootstrap recovery and trust using disposable receipts and fake bootc slots."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'files/setup/usr/lib'))
from current_setup import cli, execution as ex


def slot(name, digit):
    digest = 'sha256:' + digit * 64
    image = {'image': f'ghcr.io/pelagians/{name}@{digest}', 'signature': 'containerPolicy'}
    return {'image': {'image': image, 'imageDigest': digest}}


class SetupRecovery(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.store = ex.Store(Path(directory.name))
        self.marker = self.store.directory / 'bootstrap'
        self.enterContext(patch.object(ex, 'BOOTSTRAP', self.marker))
        self.source = slot('current-bootstrap-x86_64', 'a')
        self.destination = slot('fedora-kde', 'b')
        self.current = {'booted': self.source}
        self.target, self.digest = ex.image(self.destination)
        self.candidate = {'image': 'fedora-kde', 'role': 'workstation', 'environment': 'kde', 'platform': 'fedora'}
        self.enterContext(patch.object(ex, 'resolve', return_value=(self.target, self.digest, 'd' * 40)))
        self.output = self.enterContext(redirect_stdout(io.StringIO()))

    def bootc(self, args, timeout=60):
        if args == ['bootc', 'status', '--json']:
            return json.dumps({'status': self.current})
        self.assertEqual(args, ['bootc', 'switch', '--enforce-container-sigpolicy', '--retain', self.target])
        self.current['staged'] = self.destination
        return ''

    def stage(self, restart=False):
        return ex.stage(self.store, self.candidate, {'secure_boot': 'disabled'}, self.bootc, policy_check=lambda _: None, restart=restart)

    def completed(self):
        self.stage()
        self.current['booted'] = self.current.pop('staged')
        return ex.complete(self.store, self.bootc)

    def test_exact_digest_without_policy_rejected_at_stage_and_resume(self):
        self.destination['image']['image'].pop('signature')
        with self.assertRaisesRegex(ex.SetupError, 'policy-verified'):
            self.stage()
        state = self.store.load()
        self.assertEqual(state['phase'], 'recovery-required')
        for name in ('staged', 'booted'):
            self.current[name] = self.destination
            for signature in (None, 'insecure', 'ostreeRemote'):
                self.destination['image']['image']['signature'] = signature
                for phase in ('image-selected', 'image-staged', 'destination-booted', 'recovery-required'):
                    with self.subTest(slot=name, signature=signature, phase=phase):
                        self.store.save(state, phase)
                        result = ex.reconcile(self.store, self.bootc)
                        self.assertEqual(result['phase'], 'recovery-required')
                        self.assertIn('containerPolicy', result['error'])
                        with self.assertRaises(ex.SetupError):
                            ex.complete(self.store, self.bootc)
            self.current.pop(name)

    def test_completed_destination_and_later_rebases_stay_inert(self):
        receipt = self.completed()
        self.current['booted'] = slot('alma10-gnome', 'c')
        with patch.object(ex, 'available') as status, patch('builtins.input') as answer:
            cli.wizard(None, self.store)
            answer.assert_not_called()
            status.assert_not_called()
        self.assertEqual(self.store.load(), receipt)
        with self.assertRaises(ex.SetupError):
            self.stage(restart=True)

    def test_only_original_bootstrap_allows_explicit_restart_without_pending_work(self):
        receipt = self.completed()
        self.marker.touch()
        for status in ({'booted': slot('current-bootstrap-x86_64', 'c')},
                       {'booted': slot('other', 'a')},
                       {'booted': self.source, 'rollbackQueued': True},
                       {'booted': self.source, 'staged': self.destination}):
            with self.subTest(status=status):
                self.current = status
                with self.assertRaises(ex.SetupError):
                    self.stage(restart=True)
                self.assertEqual(self.store.load(), receipt)
        self.current = {'booted': self.source}
        with self.assertRaises(ex.SetupError):
            self.stage()
        state = self.stage(restart=True)
        self.assertEqual(state['phase'], 'image-staged')
        self.assertEqual(state['previous_completion'], {'target': self.target, 'digest': self.digest})
        self.assertNotIn('accepted_by_user', state)
        self.assertIn('complete', state['history'])

    def test_signed_return_to_original_registry_pin_after_iso_reserialization(self):
        self.source['image']['imageDigest'] = 'sha256:' + 'f' * 64
        self.source['image']['image'].pop('signature')
        receipt = self.completed()
        self.marker.touch()
        original = slot('current-bootstrap-x86_64', 'a')
        self.current = {'booted': original}
        self.assertEqual(ex.restart_source(receipt, self.bootc), original)
        for change in ('unsigned', 'wrong-digest', 'wrong-reference', 'tag', 'pending'):
            with self.subTest(change=change):
                candidate = slot('current-bootstrap-x86_64', 'a')
                state = json.loads(json.dumps(receipt))
                self.current = {'booted': candidate}
                if change == 'unsigned':
                    candidate['image']['image'].pop('signature')
                elif change == 'wrong-digest':
                    candidate['image']['imageDigest'] = 'sha256:' + 'b' * 64
                elif change == 'wrong-reference':
                    candidate['image']['image']['image'] = ex.image(slot('other', 'a'))[0]
                elif change == 'tag':
                    for item in (state['source'], candidate):
                        item['image']['image']['image'] = 'ghcr.io/pelagians/current-bootstrap-x86_64:latest'
                else:
                    self.current['rollbackQueued'] = True
                with self.assertRaises(ex.SetupError):
                    ex.restart_source(state, self.bootc)
        self.current = {'booted': self.source}
        self.assertEqual(ex.restart_source(receipt, self.bootc), self.source)

    def test_restart_prompt_decline_and_cancel_preserve_receipt(self):
        receipt = self.completed()
        self.marker.touch()
        self.current['booted'] = self.source
        with patch.object(ex, 'available', return_value=self.source):
            with patch('builtins.input', return_value='n') as answer:
                cli.wizard(None, self.store)
                self.assertIn('Start setup again on this bootstrap?', answer.call_args.args[0])
            with patch('builtins.input', side_effect=['y', 'q']), self.assertRaises(EOFError):
                cli.wizard(None, self.store)
        self.assertIn('Choose a distribution', self.output.getvalue())
        self.assertEqual(self.store.load(), receipt)

    def test_kde_single_choice_confirms_and_rechecks_manual_selection(self):
        result = {'hardware': {}, 'blocked': [], 'candidates': [self.candidate], 'recommended': self.candidate,
                  'manual_selection_required': False}
        with patch.object(cli, 'stage') as stage, patch.object(cli, 'review'):
            for change in ({'manual_selection_required': True}, {'hardware': {'gpus': []}}, {'candidates': []}):
                with self.subTest(change=change), patch('builtins.input', side_effect=['2', '2', '3', 'y']) as answer, \
                        patch.object(cli, 'plan', side_effect=[result, dict(result, **change)]) as plan:
                    with self.assertRaisesRegex(ex.SetupError, 'Restart setup'):
                        cli.wizard(SimpleNamespace(dry_run=False), self.store)
                    self.assertIn('stage this image?', answer.call_args.args[0])
                    self.assertEqual(plan.call_args.args[1]['desktop'], 'kde')
            stage.assert_not_called()
