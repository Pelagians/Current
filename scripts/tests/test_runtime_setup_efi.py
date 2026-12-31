"""Simulate installed and candidate EFI trees without opening host firmware."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'files/setup/usr/lib'))
from current_setup import efi


class EFIUpdates(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        (self.root / 'sys/firmware/efi').mkdir(parents=True)
        self.state = self.root / 'boot/bootupd-state.json'
        self.state.parent.mkdir()
        self.installed('fedora')

    def installed(self, vendor, suffix='x64'):
        files = {f'{vendor}/{name}{suffix}.efi': {} for name in ('shim', 'grub')}
        files['BOOT/BOOTX64.EFI'] = {}
        self.state.write_text(json.dumps({'installed': {'EFI': {'filetree': {'children': files}}}}))

    def offer(self, vendor, suffix='x64', versioned=False):
        for name in ('shim', 'grub'):
            layout = f'efi/{name}/1.0/EFI' if versioned else 'bootupd/updates/EFI'
            path = self.root / 'usr/lib' / layout / vendor / (name + suffix + '.efi')
            path.parent.mkdir(parents=True, exist_ok=True)
            path.touch()

    def test_same_owner_both_layouts_and_architectures(self):
        self.offer('Fedora')
        efi.check(self.root, 'x86_64')
        self.installed('almalinux', 'aa64')
        self.offer('almalinux', 'aa64', versioned=True)
        efi.check(self.root, 'aarch64')

    def test_defer_foreign_update_even_with_another_vendor_on_esp(self):
        self.offer('almalinux')
        esp = self.root / 'boot/efi/EFI/almalinux'
        esp.mkdir(parents=True)
        (esp / 'shimx64.efi').touch()
        with self.assertRaisesRegex(ValueError, 'installed EFI owner fedora'):
            efi.check(self.root, 'x86_64')
        self.installed('almalinux')
        self.offer('fedora', versioned=True)
        with self.assertRaisesRegex(ValueError, 'installed EFI owner almalinux'):
            efi.check(self.root, 'x86_64')

    def test_ambiguous_or_missing_ownership_cannot_authorize_an_efi_update(self):
        self.offer('fedora')
        self.offer('almalinux')
        with self.assertRaises(ValueError):
            efi.check(self.root, 'x86_64')
        for value in ['{}', 'not JSON', '{"installed":{"EFI":{"filetree":null}}}']:
            self.state.write_text(value)
            with self.assertRaises((KeyError, ValueError, TypeError)):
                efi.check(self.root, 'x86_64')
        self.state.unlink()
        with self.assertRaises(OSError):
            efi.check(self.root, 'x86_64')
        (self.root / 'sys/firmware/efi').rmdir()
        efi.check(self.root, 'x86_64')

    def test_missing_grub_and_wrong_architecture_are_rejected(self):
        for bad in [['fedora/shimx64.efi'], ['fedora/shimx64.efi', 'almalinux/grubx64.efi'],
                    ['fedora/shimaa64.efi', 'fedora/grubaa64.efi']]:
            with self.assertRaises(ValueError):
                efi.vendor(bad, 'x64')
