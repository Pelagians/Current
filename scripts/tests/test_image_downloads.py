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
    def test_just_cleans_up_downloads_even_on_checksum_failure(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            scratch = root / 'tmp'
            scratch.mkdir()
            sentinel = scratch / 'keep'
            sentinel.touch()
            release = root / '1.39.0'
            release.mkdir()
            archive = release / f'just-{release.name}-{os.uname().machine}-unknown-linux-musl.tar.gz'
            (root / 'just').write_text('#!/bin/sh\necho just fixture\n')
            subprocess.run(['tar', '-czf', archive, 'just'], cwd=root, check=True)
            body = (ROOT / 'files/scripts/just-el9.sh').read_text()
            body = body.replace('https://github.com/casey/just/releases/download', root.as_uri())
            body = body.replace('/usr/local/bin', str(root / 'bin'))
            for valid in (False, True):
                checksum = hashlib.sha256(archive.read_bytes()).hexdigest() if valid else '0' * 64
                (release / 'SHA256SUMS').write_text(f'{checksum}  {archive.name}\n')
                result = subprocess.run(['bash'], input=body, cwd=scratch, text=True, capture_output=True,
                                        env=dict(os.environ, TMPDIR=str(scratch)))
                self.assertEqual(result.returncode == 0, valid, result.stderr)
                self.assertEqual((root / 'bin/just').exists(), valid)
                self.assertEqual(list(scratch.iterdir()), [sentinel])

    def run_install(self, architecture, bad_checksum=False):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            tools = root / 'tools'; tools.mkdir()
            destination = root / 'installed'
            checksum = '0' * 64 if bad_checksum else hashlib.sha256(b'fixture').hexdigest()
            stubs = {
                'uname': 'echo "$TEST_ARCH"',
                'curl': '''printf '%s\\n' "$*" >> "$CALL_LOG"
url="$2"; output="$4"
case "$url" in
  *sha256sum-amd64.txt) printf '%s  k3s\\n' "$CHECKSUM" > "$output" ;;
  *sha256sum-arm64.txt) printf '%s  k3s-arm64\\n' "$CHECKSUM" > "$output" ;;
  *) printf fixture > "$output" ;;
esac''',
            }
            for tool, body in stubs.items():
                path = tools / tool
                path.write_text('#!/bin/bash\n' + body + '\n'); path.chmod(0o755)
            body = (ROOT / 'files/scripts/install-k3s.sh').read_text()
            body = body.replace('/tmp/', str(root) + '/').replace('cd /tmp ', 'cd ' + str(root) + ' ')
            body = body.replace('/usr/local/bin/k3s', str(destination))
            result = subprocess.run(['/bin/bash'], input=body, cwd=root, text=True, capture_output=True,
                                    env=dict(os.environ, PATH=str(tools) + ':' + os.environ['PATH'],
                                             TEST_ARCH=architecture, CHECKSUM=checksum, CALL_LOG=str(root / 'calls')))
            calls = (root / 'calls').read_text() if (root / 'calls').exists() else ''
            return result, calls, destination.exists()

    def test_k3s_assets_and_checksums_on_both_architectures(self):
        for arch, asset in (('x86_64', 'amd64'), ('aarch64', 'arm64')):
            with self.subTest(arch=arch):
                result, calls, installed = self.run_install(arch)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertTrue(installed)
                self.assertIn('v1.36.1+k3s1/', calls)
                self.assertIn(f'sha256sum-{asset}.txt', calls)

    def test_bad_checksums_and_unknown_architectures_never_install(self):
        result, _, installed = self.run_install('aarch64', bad_checksum=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(installed)
        result, calls, installed = self.run_install('riscv64')
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(installed)
        self.assertFalse(calls)

    def test_recipes_run_the_actual_build_scripts(self):
        bind = ('containerfile', 'snippets', 'RUN --mount=type=bind,from=stage-files,src=/files,dst=/tmp/files,ro '
                '/usr/bin/bash /tmp/files/scripts/')
        script = ('script', 'scripts', '')
        snippet = ('script', 'snippets', 'bash /tmp/files/scripts/')
        for layer, (kind, key, prefix), command in (
            ('shared/core-base', bind, 'install-k3s.sh'),
            ('alma/cosmic', script, 'alma-cosmic.sh'),
            ('alma9/nvidia-580', snippet, 'verify-nvidia-module.sh 580'),
            ('alma/nvidia-open', bind, 'verify-nvidia-module.sh open'),
            ('fedora/nvidia-580', snippet, 'fedora-nvidia-build.sh driver'),
            ('fedora/nvidia-open', snippet, 'fedora-nvidia-build.sh driver'),
            ('fedora/nvidia-workstation', snippet, 'fedora-nvidia-build.sh workstation')):
            with self.subTest(layer=layer):
                path = ROOT / 'recipes/layers' / (layer + '.yml')
                modules = yaml.safe_load(path.read_text())['modules']
                calls = [s for m in modules if m.get('type') == kind for s in m.get(key, [])]
                self.assertEqual(calls.count(prefix + command), 1)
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
