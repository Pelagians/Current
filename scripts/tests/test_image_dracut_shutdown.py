"""Check build-time initrd lookup compatibility without touching host boot files."""
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]


class DracutShutdown(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def image(self, version='7.2.11.x86_64'):
        image = self.root / 'usr/lib/modules' / version / 'initramfs.img'
        image.parent.mkdir(parents=True)
        image.write_bytes(b'generated fixture')
        return image

    def run_link(self):
        return subprocess.run(['bash', str(ROOT / 'files/scripts/dracut-initrd-link.sh'), str(self.root)],
                              capture_output=True, text=True)

    def exitrd(self, mount, rc=0, final=''):
        # Source the packaged hook with a synthetic mount table and a command
        # stub. No kernel mount namespace or real umount command is used.
        path = ROOT / 'files/fedora/runtime/usr/lib/dracut/modules.d/91current-ostree-shutdown/current-etc.sh'
        fixture = self.root / 'mountinfo'
        fixture.write_text(mount + '\n')
        hook = self.root / 'current-etc.sh'
        hook.write_text(path.read_text().replace('/proc/self/mountinfo', '"$fixture"'))
        return subprocess.run(['/bin/sh', '-c', """
            PATH=/nonexistent
            info() { echo "info $*"; }
            warn() { echo "warn $*"; }
            timeout() { echo "call $*"; return "$rc"; }
            . "$hook"
        """], env=dict(hook=str(hook), fixture=str(fixture), rc=str(rc), final=final),
            capture_output=True, text=True)

    def test_fedora_shutdown_only_releases_parked_xfs_deployment_etc(self):
        mp = '/oldsys/run/shutdown/mounts/f3dc2ca3775cd36f'
        root = '/ostree/deploy/default/deploy/' + 'a' * 64 + '.0/etc'
        line = f'1 2 252:0 {root} {mp} ro,relatime - xfs /dev/mapper/root ro,seclabel'
        result = self.exitrd(line)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('call --signal=KILL 5s umount -- ' + mp, result.stdout)
        for original, wrong in [(root, '/etc'), (root, root + '/passwd'), ('a' * 64, '0' * 63),
                                ('.0/etc', '.x/etc'), ('/etc ', '/var '), ('/default/', '/another/'),
                                (' xfs ', ' ext4 '), ('ro,relatime', 'rw,relatime'), (mp, '/oldroot/etc'),
                                (mp, mp + '/child'), (mp, mp + '1'), (mp, mp[:-1] + 'X')]:
            with self.subTest(wrong=wrong):
                skipped = self.exitrd(line.replace(original, wrong))
                self.assertEqual((skipped.returncode, skipped.stdout), (0, ''))
        busy = self.exitrd(line, rc=32, final='final')
        self.assertEqual(busy.returncode, 1)
        self.assertIn('failed with status 32', busy.stdout)
        timed_out = self.exitrd(line, rc=137)
        self.assertEqual(timed_out.returncode, 0)
        self.assertIn('timed out', timed_out.stdout)

    def test_all_kernels_relative_links_and_regeneration(self):
        images = [self.image(), self.image('6.12.0.aarch64')]
        for _ in range(2):
            result = self.run_link()
            self.assertEqual(result.returncode, 0, result.stderr)
            for image in images:
                link = image.with_name('initrd')
                self.assertEqual(str(link.readlink()), 'initramfs.img')
                self.assertEqual(link.read_bytes(), image.read_bytes())
                image.write_bytes(b'regenerated fixture')

    def test_existing_vendor_initrd_is_preserved(self):
        image = self.image()
        initrd = image.with_name('initrd')
        initrd.write_bytes(b'vendor shutdown image')
        self.assertEqual(self.run_link().returncode, 0)
        self.assertFalse(initrd.is_symlink())
        self.assertEqual(initrd.read_bytes(), b'vendor shutdown image')

    def test_missing_or_empty_generated_image_fails(self):
        self.assertNotEqual(self.run_link().returncode, 0)
        image = self.image()
        image.write_bytes(b'')
        self.assertNotEqual(self.run_link().returncode, 0)
        self.assertFalse(image.with_name('initrd').exists())

    def test_broken_or_empty_vendor_initrd_is_not_replaced(self):
        image = self.image()
        initrd = image.with_name('initrd')
        initrd.symlink_to('missing-vendor-image')
        self.assertNotEqual(self.run_link().returncode, 0)
        self.assertEqual(str(initrd.readlink()), 'missing-vendor-image')
        initrd.unlink()
        initrd.touch()
        self.assertNotEqual(self.run_link().returncode, 0)
        self.assertFalse(initrd.is_symlink())


if __name__ == '__main__':
    unittest.main()
