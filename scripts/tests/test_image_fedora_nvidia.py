#!/usr/bin/env python3
"""Exercise NVIDIA header selection and installed module checks with isolated stubs."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
BUILD = ROOT / 'files/scripts/fedora-nvidia-build.sh'
BODY = BUILD.read_text()


class FedoraNvidia(unittest.TestCase):
    def run_phase(self, variant, arch, phase, fail_install=False):
        with tempfile.TemporaryDirectory() as directory:
            tmp = Path(directory)
            repos = tmp / 'repos'
            repos.mkdir()
            (repos / 'cuda.repo').write_text('existing NVIDIA repo')
            (repos / 'administrator.repo').write_text('administrator repo')
            for name, script in {
                'uname': 'echo "$TEST_ARCH"',
                'curl': '''printf 'curl %s\\n' "$*" >> "$TEST_DIR/calls"
while (($#)); do
  if [[ "$1" == -o ]]; then printf 'temporary repo' > "$2"; fi
  shift
done''',
                'dnf': '''printf 'dnf %s\\n' "$*" >> "$TEST_DIR/calls"
[[ "$TEST_FAIL_INSTALL" == 0 ]]''',
                'rpm': 'echo "rpm $*" >> "$TEST_DIR/calls"',
                'ldconfig': 'echo ldconfig >> "$TEST_DIR/calls"',
            }.items():
                path = tmp / name
                path.write_text('#!/bin/bash\n' + script + '\n')
                path.chmod(0o755)
            env = dict(os.environ, PATH=str(tmp) + ':' + os.environ['PATH'], TEST_DIR=str(tmp),
                       CURRENT_NVIDIA_VARIANT=variant, TEST_ARCH=arch,
                       TEST_FAIL_INSTALL=str(int(fail_install)))
            body = BODY.replace('/etc/yum.repos.d', str(repos))
            (tmp / BUILD.name).write_text(body)
            (tmp / 'verify-nvidia-module.sh').write_text('echo "verify $1" >> "$TEST_DIR/calls"')
            command = 'source "$1"; build_akmod() { echo "akmod $repo $expected_license" >> "$TEST_DIR/calls"; }; main "$2"'
            result = subprocess.run(['bash', '-euc', command, 'test', tmp / BUILD.name, phase],
                                    env=env, capture_output=True, text=True)
            calls = (tmp / 'calls').read_text() if (tmp / 'calls').exists() else ''
            remaining = {p.name: p.read_text() for p in repos.iterdir()}
            return result, calls, remaining

    def test_driver_and_workstation_use_matching_sources(self):
        for variant, arch, repo, license in (
                ('580', 'x86_64', 'fedora-nvidia-580', 'NVIDIA'),
                ('580', 'aarch64', 'fedora-nvidia-580', 'NVIDIA'),
                ('open', 'x86_64', 'cuda-fedora44-x86_64', None),
                ('open', 'aarch64', 'fedora-nvidia', 'Dual MIT/GPL')):
            with self.subTest(variant=variant, arch=arch):
                result, calls, remaining = self.run_phase(variant, arch, 'driver')
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn('rpm -q gcc kernel-headers', calls)
                self.assertNotIn('libva-nvidia-driver', calls)
                self.assertNotIn('nvidia-settings', calls)
                if license:
                    self.assertIn(f'akmod {repo} {license}', calls)
                    self.assertIn(f'verify {variant}-akmod', calls)
                    self.assertIn(f'https://negativo17.org/repos/{repo}.repo', calls)
                    self.assertNotIn(repo + '.repo', remaining)
                else:
                    self.assertIn('/fedora44/x86_64/cuda-fedora44.repo', calls)
                    self.assertIn(f'dnf config-manager setopt {repo}.enabled=0', calls)
                    self.assertIn(f'--enablerepo={repo} install kmod-nvidia-open-dkms nvidia-open '
                                  'nvidia-driver nvidia-driver-cuda\n', calls)
                    self.assertNotIn('akmod', calls)
                    self.assertIn('cuda.repo', remaining)
                    self.assertIn('verify open-dkms', calls)

                result, calls, remaining = self.run_phase(variant, arch, 'workstation')
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn(f'dnf -y --setopt=install_weak_deps=False --enablerepo={repo} '
                              'install libnvidia-cfg libnvidia-fbc nvidia-libXNVCtrl nvidia-settings libva-nvidia-driver\n', calls)
                self.assertNotIn('akmod', calls)
                self.assertNotIn('verify ', calls)
                self.assertEqual('curl ' in calls, repo != 'cuda-fedora44-x86_64')
                if repo != 'cuda-fedora44-x86_64':
                    self.assertIn(f'https://negativo17.org/repos/{repo}.repo', calls)
                    self.assertIn('-fLsS --retry 5', calls)
                self.assertTrue(calls.endswith('ldconfig\n'))
                self.assertEqual(remaining, {'cuda.repo': 'existing NVIDIA repo',
                                             'administrator.repo': 'administrator repo'})

    def test_invalid_source_or_phase_fails_before_changes(self):
        for variant, arch, phase in (('unknown', 'x86_64', 'driver'), ('open', 'riscv64', 'driver'),
                                     ('580', 'riscv64', 'workstation'), ('open', 'x86_64', 'unknown')):
            with self.subTest(variant=variant, arch=arch, phase=phase):
                result, calls, remaining = self.run_phase(variant, arch, phase)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn('Unsupported NVIDIA', result.stderr)
                self.assertFalse(calls)
                self.assertEqual(set(remaining), {'cuda.repo', 'administrator.repo'})

    def test_workstation_failed_install_stops_transaction(self):
        result, calls, _ = self.run_phase('open', 'aarch64', 'workstation', fail_install=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn('ldconfig\n', calls)

    def headers(self, arch='aarch64', available=False, signer='dbfcf71c6d9f90a6',
                bad_payload=False, bad_signature=False):
        with tempfile.TemporaryDirectory() as directory:
            tmp = Path(directory)
            scripts = {
                'rpm': '''#!/bin/bash
case "$*" in
  *-qp*)
    package=kernel-devel
    [[ "$2" == *kernel-devel-matched* ]] && package=kernel-devel-matched
    if [[ "$TEST_BAD_PAYLOAD" == 1 ]]; then printf 'kernel-core wrong';
    else printf '%s 7.2.7-200.fc44.%s' "$package" "$TEST_ARCH"; fi ;;
  *RSAHEADER*) printf 'RSA/SHA256, Key ID %s' "$TEST_SIGNER" ;;
  *'%{VERSION}-%{RELEASE}.%{ARCH}'*) printf '7.2.7-200.fc44.%s' "$TEST_ARCH" ;;
  *'%{VERSION}'*) printf 7.2.7 ;;
  *'%{RELEASE}'*) printf 200.fc44 ;;
  *'%{ARCH}'*) printf '%s' "$TEST_ARCH" ;;
  *) exit 2 ;;
esac
''',
                'dnf': '''#!/bin/bash
printf 'dnf %s\n' "$*" >> "$TEST_DIR/calls"
if [[ "$*" == *repoquery* ]]; then
  [[ "$TEST_AVAILABLE" == 1 ]] && printf 'kernel-devel-matched\n'
  exit 0
fi
if [[ "$*" == *localpkg_gpgcheck=True* && "$TEST_BAD_SIGNATURE" == 1 ]]; then
  printf 'Invalid package signature\n' >&2; exit 1
fi
mkdir -p "$TEST_DIR/kernels/7.2.7-200.fc44.$TEST_ARCH"
''',
                'curl': '''#!/bin/bash
printf 'curl %s\n' "$*" >> "$TEST_DIR/calls"
while (($#)); do
  if [[ "$1" == -o ]]; then touch "$2"; fi
  shift
done
''',
            }
            for name, content in scripts.items():
                file = tmp / name; file.write_text(content); file.chmod(0o755)
            body = BODY.replace('/usr/src/kernels/', str(tmp / 'kernels') + '/')
            body = body.replace('/tmp/${package}-', str(tmp) + '/${package}-')
            env = dict(os.environ, PATH=str(tmp) + ':' + os.environ['PATH'],
                       TEST_DIR=str(tmp), TEST_ARCH=arch, TEST_SIGNER=signer,
                       TEST_AVAILABLE=str(int(available)), TEST_BAD_PAYLOAD=str(int(bad_payload)),
                       TEST_BAD_SIGNATURE=str(int(bad_signature)))
            result = subprocess.run(['bash', '-euxo', 'pipefail', '-c', body + '\ninstall_kernel_headers'],
                                    env=env, capture_output=True, text=True)
            calls = (tmp / 'calls').read_text()
            return result, calls

    def test_available_exact_header_pair_uses_repositories(self):
        result, calls = self.headers(available=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('kernel-devel-7.2.7-200.fc44.aarch64 kernel-devel-matched-7.2.7-200.fc44.aarch64', calls)
        self.assertNotIn('curl ', calls)
        self.assertIn('--exclude=kernel,kernel-core,kernel-modules*,kernel-devel,kernel-devel-matched install akmods', calls)

    def test_missing_headers_fetches_signed_matching_pair_on_both_cpus(self):
        for arch in ('x86_64', 'aarch64'):
            with self.subTest(arch=arch):
                result, calls = self.headers(arch=arch)
                self.assertEqual(result.returncode, 0, result.stderr)
                for package in ('kernel-devel', 'kernel-devel-matched'):
                    self.assertIn(f'/kernel/7.2.7/200.fc44/data/signed/6d9f90a6/{arch}/{package}-7.2.7-200.fc44.{arch}.rpm', calls)
                self.assertIn('--setopt=localpkg_gpgcheck=True install', calls)
                self.assertIn('Matching kernel-devel absent', result.stderr)

    def test_invalid_signer_prevents_download_or_install(self):
        result, calls = self.headers(signer='unsigned')
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn('curl ', calls)
        self.assertNotIn(' install ', calls)

    def test_unsupported_kernel_architecture_fails_before_download(self):
        result, calls = self.headers(arch='riscv64')
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn('curl ', calls)

    def test_wrong_downloaded_package_fails_before_install(self):
        result, calls = self.headers(bad_payload=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn(' install ', calls)

    def test_signature_failure_stops_before_akmods(self):
        result, calls = self.headers(bad_signature=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('Invalid package signature', result.stderr)
        self.assertNotIn('install akmods', calls)

    def modules(self, missing=False, wrong_kernel=False, core_license='NVIDIA'):
        with tempfile.TemporaryDirectory() as directory:
            tmp = Path(directory)
            for module in ('nvidia', 'nvidia-drm', 'nvidia-modeset', 'nvidia-peermem', 'nvidia-uvm'):
                if missing and module == 'nvidia-uvm': continue
                (tmp / (module + '.ko.zst')).touch()
            modinfo = tmp / 'modinfo'
            modinfo.write_text('''#!/bin/bash
if [[ "$2" == license ]]; then
  if [[ "${3##*/}" == nvidia.ko.zst ]]; then printf '%s' "$TEST_LICENSE";
  else printf 'MIT'; fi
else printf '%s SMP preempt mod_unload aarch64' "$TEST_KERNEL"; fi
''')
            modinfo.chmod(0o755)
            body = BODY.replace('/usr/lib/modules/${kernel_version}/extra/nvidia', str(tmp))
            env = dict(os.environ, PATH=str(tmp) + ':' + os.environ['PATH'],
                       TEST_LICENSE=core_license, TEST_KERNEL='wrong' if wrong_kernel else '7.2.7-200.fc44.aarch64')
            return subprocess.run(['bash', '-euo', 'pipefail', '-c',
                                   'kernel_version=7.2.7-200.fc44.aarch64; expected_license="' + core_license + '"; ' + body + '\nverify_modules'],
                                  env=env, capture_output=True, text=True)

    def test_compressed_modules_and_mixed_submodule_licenses_are_valid(self):
        for license in ('NVIDIA', 'Dual MIT/GPL'):
            result = self.modules(core_license=license)
            self.assertEqual(result.returncode, 0, result.stderr)

    def test_missing_module_or_wrong_kernel_fails(self):
        self.assertNotEqual(self.modules(missing=True).returncode, 0)
        self.assertNotEqual(self.modules(wrong_kernel=True).returncode, 0)

    def test_arm_akmod_keeps_the_driver_and_headers_without_the_sdk(self):
        stubs = """
CURRENT_NVIDIA_VARIANT=open
repo=fedora-nvidia
install_kernel_headers() { kernel_version=kernel-test; kernel_guard=kernel; }
dnf() { echo "dnf $*"; }
rpm() { echo kernel-test; }
akmods() { :; }
depmod() { :; }
verify_modules() { test -f /var/cache/akmods/nvidia/kmod-nvidia-kernel-test-580.rpm; echo verified; }
build_akmod
"""
        with tempfile.TemporaryDirectory() as directory:
            builder = Path(directory) / 'akmodsbuild'
            builder.touch()
            cache = Path(directory) / 'nvidia'
            cache.mkdir()
            keep = {'kmod-nvidia-other-580.rpm', 'kmod-nvidia-kernel-test-580.log', 'other.rpm'}
            for filename in keep | {'kmod-nvidia-kernel-test-580.rpm'}:
                (cache / filename).touch()
            body = BODY.replace('/usr/sbin/akmodsbuild', str(builder)).replace('/var/tmp', directory + '/tmp')
            body = (body + stubs).replace('/var/cache/akmods/nvidia', str(cache))
            result = subprocess.run(['bash', '-c', body], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual({p.name for p in cache.iterdir()}, keep)
        self.assertIn('install nvidia-driver nvidia-persistenced nvidia-driver-cuda\n', result.stdout)
        self.assertFalse({'cuda', 'cuda-devel', 'cuda-toolkit'}.intersection(result.stdout.split()))
        self.assertEqual(result.stdout.splitlines()[-2:], ['dnf -y remove akmod-nvidia akmods kernel-devel', 'verified'])


class InstalledModule(unittest.TestCase):
    def check_module(self, variant, **changes):
        legacy = variant.startswith('580')
        kernel = {'580': '5.14.0-741.27.1.el9_9.x86_64', 'open': '6.12.0-test.el10.aarch64',
                  'open-dkms': '7.3.11-300.fc45.x86_64'}.get(variant, '7.3.11-300.fc45.aarch64')
        driver = '580.196.11' if legacy else '620.70.10'
        env = dict(os.environ, KERNEL=kernel, DRIVER=driver, VERSION=driver,
                   LICENSE='NVIDIA' if legacy else 'Dual MIT/GPL',
                   indexed=kernel if variant.endswith('-akmod') else '',
                   RUNTIME='present',
                   PACKAGES='kmod-nvidia-580.196.11-5.14.0-741.27.1',
                   MAGIC=kernel + ' SMP', VARIANT=variant)
        env.update(changes)
        stubs = '''
rpm() {
  case "$1 $2" in
    '-q kernel-core') echo "$KERNEL" ;;
    '-q nvidia-driver') echo "$DRIVER" ;;
    '-qa --queryformat') echo "$PACKAGES" ;;
    '-q --whatprovides')
      [[ "$RUNTIME" == present && "$*" == *nvidia-smi* && "$*" == *nvidia-ctk* &&
         "$*" == *nvidia.icd* && "$*" == *libcuda.so.1* && "$*" == *libnvidia-ml.so.1* &&
         "$*" == *libnvidia-opencl.so.1* && "$*" == *libOpenCL.so.1* ]] ;;
    *) return 1 ;;
  esac
}
dkms() { [[ "$*" == "autoinstall -k $KERNEL" ]] && built=yes; }
depmod() {
  [[ "$1" == "$KERNEL" && ( "$VARIANT" != open-dkms || "${built:-}" == yes ) ]] || exit 1
  indexed=$1
}
modinfo() {
  [[ "$1 $2 $3 $5" == "-k $indexed -F nvidia" ]] || return 1
  case "$4" in
    version) echo "$VERSION" ;;
    license) echo "$LICENSE" ;;
    vermagic) echo "$MAGIC" ;;
    *) return 1 ;;
  esac
}
'''
        check = (BUILD.parent / 'verify-nvidia-module.sh').read_text()
        return subprocess.run(['bash', '-c', stubs + check, 'verify', variant], env=env,
                              text=True, capture_output=True)

    def test_module_must_match_driver_and_license(self):
        for variant in ('580', 'open', 'open-dkms', 'open-akmod', '580-akmod'):
            with self.subTest(variant=variant):
                result = self.check_module(variant)
                self.assertEqual(result.returncode, 0, result.stderr)
                for change in ({'VERSION': ''}, {'VERSION': '570.01'}, {'LICENSE': 'incorrect'}, {'RUNTIME': 'missing'}):
                    self.assertNotEqual(self.check_module(variant, **change).returncode, 0)
        for variant in ('580', 'open-dkms', 'open-akmod', '580-akmod'):
            self.assertNotEqual(self.check_module(variant, MAGIC='other-kernel SMP').returncode, 0)

    def test_r580_requires_prebuilt_without_dkms(self):
        for packages in ('nvidia-driver', 'kmod-nvidia-open', 'kmod-nvidia-570.10.1-5.14.0',
                         'kmod-nvidia-580.196.11-5.14.0-741.27.1\ndkms'):
            with self.subTest(packages=packages):
                self.assertNotEqual(self.check_module('580', PACKAGES=packages).returncode, 0)


if __name__ == '__main__':
    unittest.main()
