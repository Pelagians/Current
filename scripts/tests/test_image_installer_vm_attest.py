"""Guest firmware evidence must distinguish enrollment from enforcement."""
import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('installer_vm_attest',
                                              Path(__file__).resolve().parents[1] / 'installer_vm_attest.py')
attest = importlib.util.module_from_spec(spec)
spec.loader.exec_module(attest)


class FirmwareEvidence(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.efivars = self.root / 'sys/firmware/efi/efivars'
        self.efivars.mkdir(parents=True)
        self.secure = self.efivars / f'SecureBoot-{attest.EFI_GLOBAL}'
        self.secure.write_bytes(b'\x06\0\0\0\1')
        (self.efivars / f'SetupMode-{attest.EFI_GLOBAL}').write_bytes(b'\x06\0\0\0\0')
        for path, text in [('sys/kernel/security/lockdown', 'none [integrity] confidentiality'),
                           ('proc/sys/kernel/random/boot_id', '876abcd0-8e11-4037-b691-6f533012f111')]:
            dest = self.root / path
            dest.parent.mkdir(parents=True)
            dest.write_text(text + '\n')

    def collect(self, arch='aarch64'):
        with patch.object(attest.os, 'uname', machine=arch) as uname:
            uname.return_value.machine = arch
            uname.return_value.release = '5.14.0-test'
            return attest.collect(self.root)

    def test_secure_boot_on_both_architectures(self):
        for arch in ('x86_64', 'aarch64'):
            report = self.collect(arch)
            self.assertEqual(report['boot_id'], '876abcd08e114037b6916f533012f111')
            attest.validate(report, arch, True)
            attest.validate(dict(report, lockdown='none integrity [confidentiality]'), arch, True)

    def test_disabled_boot_can_still_have_enrolled_keys(self):
        self.secure.write_bytes(b'\x06\0\0\0\0')
        for setup in (False, True):
            report = dict(self.collect(), setup_mode=setup, lockdown='[none] integrity confidentiality')
            attest.validate(report, 'aarch64', False)
            with self.assertRaises(ValueError):
                attest.validate(report, 'aarch64', True)

    def test_shim_opt_out_is_not_secure(self):
        (self.efivars / f'MokSBStateRT-{attest.EFI_SHIM}').write_bytes(b'\x06\0\0\0\1')
        with self.assertRaisesRegex(ValueError, 'shim'):
            attest.validate(self.collect(), 'aarch64', True)

    def test_missing_malformed_and_wrong_namespace_flags_do_not_qualify(self):
        self.secure.rename(self.efivars / f'SecureBoot-{attest.EFI_SHIM}')
        with self.assertRaises(FileNotFoundError):
            self.collect()
        for data in (bytes(4), bytes(6), bytes(4) + b'\2'):
            self.secure.write_bytes(data)
            with self.assertRaises(ValueError):
                self.collect()

    def test_untrusted_or_incomplete_observations_rejected(self):
        report = self.collect()
        for change in (dict(architecture='x86_64'), dict(uefi=False), dict(boot_id='0'*32),
                       dict(secure_boot=1), dict(kernel=''), dict(setup_mode=True), dict(setup_mode=None),
                       dict(lockdown='[none] integrity confidentiality'), dict(lockdown='integrity'),
                       dict(lockdown='[none] [integrity]'), dict(lockdown=None)):
            with self.subTest(change=change), self.assertRaises(ValueError):
                attest.validate(dict(report, **change), 'aarch64', True)
        for key in report:
            with self.subTest(key=key), self.assertRaises(ValueError):
                attest.validate({k: v for k, v in report.items() if k != key}, 'aarch64', True)
