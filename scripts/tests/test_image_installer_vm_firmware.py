"""Machine and device invariants for the disposable installer guest."""
import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location('installer_vm_firmware',
                                              Path(__file__).resolve().parents[1] / 'installer_vm_firmware.py')
vm = importlib.util.module_from_spec(spec)
spec.loader.exec_module(vm)


class InstallerVMFirmware(unittest.TestCase):
    def args(self, arch, secure=False, accel='kvm', install=True):
        code, template = vm.firmware(arch, secure)
        args = vm.qemu_args(arch, secure, accel, code, Path('/guest'), '/guest/disk', '/media.iso', install)
        self.assertIn('if=pflash,format=raw,readonly=on,file=' + code, args)
        self.assertIn('if=pflash,format=raw,file=/guest/vars.fd', args)
        self.assertNotIn(template, ' '.join(args))
        self.assertNotIn('-kernel', args)
        tcg_arm = arch == 'aarch64' and accel == 'tcg'
        cpu = 'neoverse-n1' if tcg_arm else 'host' if accel == 'kvm' else 'max'
        self.assertEqual(args[args.index('-cpu') + 1], cpu)
        self.assertEqual(args[args.index('-smp') + 1], '1' if tcg_arm else '4')
        return args

    def test_enrolled_and_plain_variable_templates_are_distinct(self):
        for arch, base, size in [('x86_64', '/usr/share/OVMF/OVMF_', '_4M'),
                                 ('aarch64', '/usr/share/AAVMF/AAVMF_', '')]:
            for secure, suffix in [(True, '.ms.fd'), (False, '.fd')]:
                code = '.ms.fd' if secure else '.secboot.fd'
                expected = (base + 'CODE' + size + code, base + 'VARS' + size + suffix)
                self.assertEqual(vm.firmware(arch, secure), expected)

    def test_secure_x86_requires_smm_and_protected_flash(self):
        args = self.args('x86_64', secure=True)
        self.assertEqual(args[0], 'qemu-system-x86_64')
        self.assertIn('q35,smm=on,accel=kvm', args)
        self.assertIn('driver=cfi.pflash01,property=secure,value=on', args)
        self.assertIn('order=d', args)
        normal = self.args('x86_64', install=False)
        self.assertIn('q35,smm=on,accel=kvm', normal)
        self.assertIn('order=c', normal)
        self.assertNotIn('-cdrom', normal)

    def test_arm_uses_vda_and_a_separate_ejectable_scsi_cd(self):
        for accel in ('tcg', 'kvm'):
            for secure in (False, True):
                args = self.args('aarch64', secure, accel)
                self.assertEqual(args[0], 'qemu-system-aarch64')
                self.assertIn('virt,gic-version=3,accel=' + accel, args)
                self.assertIn('virtio-gpu-pci', args)
                self.assertIn('usb-kbd', args)
                self.assertIn('virtio-blk-pci,drive=osdisk', args)
                self.assertIn('if=none,id=media,media=cdrom,format=raw,readonly=on,file=/media.iso', args)
                self.assertIn('scsi-cd,bus=scsi0.0,drive=media,bootindex=1', args)
                self.assertNotIn('-cdrom', args)
                self.assertIn('-no-reboot', args)
                installed = self.args('aarch64', secure, accel, False)
                self.assertIn('virtio-scsi-pci,id=scsi0', installed)
                for option in ('-no-reboot', 'bootindex=', '/media.iso', 'scsi-cd'):
                    self.assertNotIn(option, ' '.join(installed))

    def test_no_architecture_or_secure_boot_fallback(self):
        with self.assertRaises(ValueError):
            vm.firmware('i386', False)
        with self.assertRaises(ValueError):
            vm.qemu_args('x86_64', True, 'kvm', vm.firmware('x86_64', False)[0],
                         Path('/guest'), '/guest/disk', '/media.iso', True)
