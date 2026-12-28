"""Execute build download scripts with local payloads and real checksum checks."""
import hashlib
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

import yaml

ROOT = Path(__file__).resolve().parents[2]


class Downloads(unittest.TestCase):
    def run_install(self, name, architecture, bad_checksum=False):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            tools = root / 'tools'; tools.mkdir()
            destination = root / 'installed'
            checksum = '0' * 64 if bad_checksum else hashlib.sha256(b'fixture').hexdigest()
            stubs = {
                'uname': 'echo "$TEST_ARCH"',
                'curl': '''printf '%s\\n' "$*" >> "$CALL_LOG"
url=''; output=''
while (($#)); do
  case "$1" in
    -o) output="$2"; shift ;;
    https:*) url="$1" ;;
  esac
  shift
done
[[ -n "$output" ]] || output="${url##*/}"
case "$url" in
  *sha256sum-amd64.txt) printf '%s  k3s\\n' "$CHECKSUM" > "$output" ;;
  *sha256sum-arm64.txt) printf '%s  k3s-arm64\\n' "$CHECKSUM" > "$output" ;;
  *.sha256sum) printf '%s  %s\\n' "$CHECKSUM" "${output%.sha256sum}" > "$output" ;;
  *) printf fixture > "$output" ;;
esac''',
                'tar': '''echo tar >> "$CALL_LOG"
case "$TEST_ARCH" in x86_64) arch=amd64 ;; aarch64) arch=arm64 ;; esac
mkdir -p "linux-$arch"
printf '#!/bin/sh\\nexit 0\\n' > "linux-$arch/helm"''',
                'helm': 'echo helm-version >> "$CALL_LOG"',
            }
            for tool, body in stubs.items():
                path = tools / tool
                path.write_text('#!/bin/bash\n' + body + '\n'); path.chmod(0o755)
            body = (ROOT / 'files/scripts' / ('install-' + name + '.sh')).read_text()
            body = body.replace('/tmp/', str(root) + '/').replace('cd /tmp ', 'cd ' + str(root) + ' ')
            body = body.replace('/usr/local/bin/k3s', str(destination)).replace('/usr/bin/helm', str(destination))
            result = subprocess.run(['/bin/bash'], input=body, cwd=root, text=True, capture_output=True,
                                    env=dict(os.environ, PATH=str(tools) + ':' + os.environ['PATH'],
                                             TEST_ARCH=architecture, CHECKSUM=checksum, CALL_LOG=str(root / 'calls')))
            calls = (root / 'calls').read_text() if (root / 'calls').exists() else ''
            return result, calls, destination.exists()

    def test_native_assets_and_checksums_on_both_architectures(self):
        for name in ('helm', 'k3s'):
            for arch, asset in (('x86_64', 'amd64'), ('aarch64', 'arm64')):
                with self.subTest(name=name, arch=arch):
                    result, calls, installed = self.run_install(name, arch)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertTrue(installed)
                    if name == 'k3s':
                        self.assertIn('v1.36.1+k3s1/', calls)
                        self.assertIn(f'sha256sum-{asset}.txt', calls)
                    else:
                        self.assertIn(f'helm-v4.2.0-linux-{asset}.tar.gz.sha256sum', calls)
                        self.assertIn('helm-version', calls)

    def test_bad_checksums_and_unknown_architectures_never_install(self):
        for name in ('helm', 'k3s'):
            with self.subTest(name=name):
                result, calls, installed = self.run_install(name, 'aarch64', bad_checksum=True)
                self.assertNotEqual(result.returncode, 0)
                self.assertFalse(installed)
                self.assertNotIn('helm-version', calls)
                result, calls, installed = self.run_install(name, 'riscv64')
                self.assertNotEqual(result.returncode, 0)
                self.assertFalse(installed)
                self.assertFalse(calls)

    def test_recipes_mount_the_actual_build_scripts(self):
        for layer, command in (
            ('shared/core-base', 'install-k3s.sh'), ('alma/core', 'install-helm.sh'),
            ('alma/cosmic', 'alma-cosmic.sh'),
            ('fedora/nvidia-580', 'fedora-nvidia-build.sh driver'),
            ('fedora/nvidia-open', 'fedora-nvidia-build.sh driver'),
            ('fedora/nvidia-workstation', 'fedora-nvidia-build.sh workstation')):
            with self.subTest(layer=layer):
                text = (ROOT / 'recipes/layers' / (layer + '.yml')).read_text()
                mount = ('RUN --mount=type=bind,from=stage-files,src=/files,dst=/tmp/files,ro '
                         '/usr/bin/bash /tmp/files/scripts/')
                self.assertEqual(text.count(mount + command), 1)
                self.assertTrue((ROOT / 'files/scripts' / command.split()[0]).is_file())

    def test_tailscale_and_branding_use_the_upstream_release(self):
        modules = yaml.safe_load((ROOT / 'recipes/layers/shared/core-base.yml').read_text())['modules']
        snippets = [s.removeprefix('RUN ') for m in modules for s in m.get('snippets', [])]
        tailscale, = (s for s in snippets if 'pkgs.tailscale.com' in s)
        branding, = (s for s in snippets if 'UPSTREAM_OS=' in s)
        for distro, name, version, channel in (
            ('almalinux', 'AlmaLinux', '9.9', 'rhel/9'),
            ('almalinux', 'AlmaLinux', '10.3', 'rhel/10'),
            ('fedora', 'Fedora Linux', '45', 'fedora'),
        ):
            with self.subTest(version=version), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                upstream = f'{name} {version} (Test)'
                release = root / 'os-release'
                release.write_text(f'ID={distro}\nNAME="{name}"\nVERSION_ID={version}\n'
                                   f'PRETTY_NAME="{upstream}"\nVENDOR_NAME="Upstream"\n')
                etc = root / 'etc-os-release'
                etc.symlink_to(release)
                repo = root / 'tailscale.repo'
                commands = f'''
curl() {{ echo "$2"; echo enabled=1 > "$4"; }}
dnf() {{ echo "$*"; }}
{tailscale}
{branding}
'''
                commands = commands.replace('/etc/os-release', str(etc)).replace('/usr/lib/os-release', str(release))
                commands = commands.replace('/etc/yum.repos.d/tailscale.repo', str(repo))
                result = subprocess.run(['bash', '-ec', commands], text=True, capture_output=True)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout.splitlines(), [
                    f'https://pkgs.tailscale.com/stable/{channel}/tailscale.repo',
                    '-y --enablerepo tailscale-stable install tailscale',
                ])
                self.assertEqual(repo.read_text(), 'enabled=0\n')
                for path in (etc, release):
                    self.assertEqual(path.read_text().splitlines()[:5], [
                        f'ID={distro}', f'NAME="Current {name} {version}"', f'VERSION_ID={version}',
                        f'PRETTY_NAME="Current {upstream}"', 'VENDOR_NAME="Pelagian Current"',
                    ])
                self.assertIn(f'UPSTREAM_OS="{upstream}"', etc.read_text().splitlines())
