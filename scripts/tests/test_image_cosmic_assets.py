"""Alma COSMIC setup restricts ARM fingerprint packages and EL9 noarch assets."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]


class CosmicAssets(unittest.TestCase):
    def run_install(self, arch='aarch64', major='9', distro='almalinux', installed_arch='noarch',
                    fail='', version_ok=True, bad_payload=False, scriptlet=False):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            metadata = root / 'os-release-meta.env'
            metadata.write_text(f'DISTRO_ID={distro}\nEL_MAJOR={major}\n')
            for name, text in {
                'uname': 'echo "$TEST_ARCH"',
                'dnf': '''printf 'dnf %s\\n' "$*" >> "$CALL_LOG"
case "$*" in
  *"copr enable"*) [[ "$FAIL" == copr ]] && exit 70 ;;
  *" install fprintd-pam") [[ "$FAIL" == fprint ]] && exit 72 ;;
  *" install cosmic-icon-theme.noarch "*) [[ "$FAIL" == assets ]] && exit 71 ;;
  *repoquery*) if [[ "$VERSION_OK" == 1 ]]; then printf 'cosmic-icon-theme.noarch\\n'; fi ;;
  *) exit 1 ;;
esac
exit 0''',
                'rpm': '''printf 'rpm %s\\n' "$*" >> "$CALL_LOG"
case "$*" in
  "-q fprintd "*) [[ "$FAIL" == rpm ]] && exit 73 ;;
  *--queryformat*) printf '%s' "$INSTALLED_ARCH" ;;
  *--scripts*) [[ "$SCRIPTLET" == 1 ]] && printf scriptlet ;;
  *-ql*)
    if [[ "$BAD_PAYLOAD" == 1 ]]; then printf '/usr/bin/unexpected\\n'
    else printf '/usr/share/icons/Cosmic/index.theme\\n'; fi ;;
esac
exit 0''',
            }.items():
                path = root / name; path.write_text('#!/bin/bash\n' + text + '\n'); path.chmod(0o755)
            body = (ROOT / 'files/scripts/alma-cosmic.sh').read_text().replace('/usr/share/current/os-release-meta.env', str(metadata))
            result = subprocess.run(['/bin/bash'], input=body, text=True, capture_output=True,
                                    env=dict(os.environ, PATH=str(root) + ':' + os.environ['PATH'], TEST_ARCH=arch, VERSION_OK=str(int(version_ok)),
                                             INSTALLED_ARCH=installed_arch, FAIL=fail,
                                             BAD_PAYLOAD=str(int(bad_payload)), SCRIPTLET=str(int(scriptlet)), CALL_LOG=str(root / 'calls')))
            calls = (root / 'calls').read_text() if (root / 'calls').exists() else ''
            return result, calls

    def test_arm_fingerprint_packages_are_verified_before_copr(self):
        for major, repo, url, key, packages in (
            ('9', 'current-rocky-arm-fprint', 'https://dl.rockylinux.org/pub/rocky/9/devel/aarch64/os/',
             'https://dl.rockylinux.org/pub/rocky/RPM-GPG-KEY-Rocky-9', 'fprintd,fprintd-pam,libfprint'),
            ('10', 'current-alma-arm-devel', 'https://repo.almalinux.org/almalinux/10/devel/aarch64/os/',
             'file:///etc/pki/rpm-gpg/RPM-GPG-KEY-AlmaLinux-10', 'fprintd,fprintd-pam'),
        ):
            with self.subTest(major=major):
                result, calls = self.run_install(major=major)
                self.assertEqual(result.returncode, 0, result.stderr)
                install, verify, copr = calls.splitlines()[:3]
                self.assertEqual(install, f'dnf -y --setopt=install_weak_deps=False --repofrompath={repo},{url} '
                                 f'--setopt={repo}.includepkgs={packages} --setopt={repo}.gpgcheck=1 '
                                 f'--setopt={repo}.gpgkey={key} install fprintd-pam')
                self.assertEqual(verify, 'rpm -q ' + packages.replace(',', ' '))
                self.assertTrue(copr.startswith('dnf -y copr enable '))
                self.assertEqual(calls.count('install fprintd-pam'), 1)
                result, calls = self.run_install(major=major, arch='x86_64')
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertNotIn('fprint', calls)

    def test_arm_fingerprint_failure_stops_before_copr(self):
        for step, code in (('fprint', 72), ('rpm', 73)):
            with self.subTest(step=step):
                result, calls = self.run_install(fail=step)
                self.assertEqual(result.returncode, code)
                self.assertNotIn('copr enable', calls)

    def test_scoped_signed_noarch_source_on_both_cpus(self):
        for arch in ('aarch64', 'x86_64'):
            with self.subTest(arch=arch):
                result, calls = self.run_install(arch=arch)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(calls.count('copr enable'), 1)
                self.assertIn(f'dnf -y copr enable ligenix/enterprise-cosmic epel-9-{arch}', calls.splitlines())
                self.assertLess(calls.index('copr enable'), calls.index('--repofrompath=current-el9-cosmic-assets'))
                self.assertIn(f'/rhel+epel-10-{arch}/', calls)
                self.assertIn('--setopt=current-el9-cosmic-assets.includepkgs=cosmic-icon-theme,cosmic-wallpapers', calls)
                self.assertIn('--setopt=current-el9-cosmic-assets.gpgcheck=1', calls)
                self.assertIn('--setopt=current-el9-cosmic-assets.gpgkey=https://download.copr.fedorainfracloud.org/results/ligenix/enterprise-cosmic/pubkey.gpg', calls)
                self.assertIn('install cosmic-icon-theme.noarch cosmic-wallpapers.noarch', calls)
                self.assertIn("repoquery --installed --whatprovides cosmic-icon-theme >= 1.9.0", calls)

    def test_el10_skips_supplemental_assets(self):
        for arch in ('aarch64', 'x86_64'):
            with self.subTest(arch=arch):
                result, calls = self.run_install(major='10', arch=arch)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(calls.splitlines()[-1], f'dnf -y copr enable ligenix/enterprise-cosmic rhel+epel-10-{arch}')
                self.assertEqual(len(calls.splitlines()), 3 if arch == 'aarch64' else 1)

    def test_incorrect_lane_or_cpu_fails_before_transaction(self):
        for changes in ({'major': '11'}, {'distro': 'rocky'}, {'arch': 'riscv64'}):
            with self.subTest(changes=changes):
                result, calls = self.run_install(**changes)
                self.assertNotEqual(result.returncode, 0)
                self.assertFalse(calls)

    def test_failed_copr_enable_stops_setup(self):
        for major in ('9', '10'):
            with self.subTest(major=major):
                result, calls = self.run_install(major=major, arch='x86_64', fail='copr')
                self.assertEqual(result.returncode, 70)
                self.assertEqual(len(calls.splitlines()), 1)

    def test_signature_failure_stops_and_native_package_cannot_pass(self):
        result, calls = self.run_install(arch='x86_64', fail='assets')
        self.assertEqual(result.returncode, 71)
        self.assertIn('install cosmic-icon-theme.noarch cosmic-wallpapers.noarch', calls)
        self.assertNotIn('rpm ', calls)
        result, calls = self.run_install(installed_arch='aarch64')
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn('--whatprovides', calls)

    def test_old_installed_version_does_not_pass_validation(self):
        result, calls = self.run_install(version_ok=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('--whatprovides cosmic-icon-theme >= 1.9.0', calls)

    def test_future_executable_payload_or_scriptlets_fail_the_build(self):
        for changes in ({'bad_payload': True}, {'scriptlet': True}):
            with self.subTest(changes=changes):
                result, calls = self.run_install(**changes)
                self.assertNotEqual(result.returncode, 0)
                self.assertNotIn('--whatprovides', calls)
