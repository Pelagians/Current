"""Exercise the actual image snippets against an offline systemd root."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

import yaml

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / 'files/scripts/configure-units.sh'


class UnitPolicy(unittest.TestCase):
    def test_offline_unit_states(self):
        enabled = ['pmcd.service', 'pmlogger.service', 'tailscaled.service',
                   'current-pcp-nvidia-pmda-apply.service', 'current-workstation-dm-apply.service',
                   'cosmic-ext-storage-daemon.service']
        disabled = ['k3s.service', 'k3s-agent.service']
        masked = ['rpm-ostree-countme.service', 'rpm-ostree-countme.timer',
                  'akmods-keygen@akmods-keygen.service', 'bootc-fetch-apply-updates.service',
                  'bootc-fetch-apply-updates.timer']
        recipes = [ROOT / f'recipes/layers/shared/{name}.yml' for name in
                   ('core-base', 'nvidia-base', 'workstation-common', 'workstation-cosmic')]
        self.check_unit_states(recipes, enabled, disabled, masked)

    def test_bootstrap_network_and_manual_updates(self):
        self.check_unit_states([ROOT / 'recipes/bootstrap.yml'], ['NetworkManager.service', 'sshd.service'],
                               [], ['bootc-fetch-apply-updates.service', 'bootc-fetch-apply-updates.timer'])

    def check_unit_states(self, recipes, enabled, disabled, masked):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            units = root / 'usr/lib/systemd/system'
            units.mkdir(parents=True)
            (root / 'etc/systemd/system').mkdir(parents=True)
            for name in enabled + disabled:
                shipped = list((ROOT / 'files').rglob(name))
                if shipped:
                    shutil.copyfile(shipped[0], units / name)
                else:
                    (units / name).write_text('[Service]\nExecStart=/bin/true\n[Install]\nWantedBy=multi-user.target\n')
            systemctl = ['systemctl', '--root=' + directory]
            if disabled:
                subprocess.run([*systemctl, 'enable', *disabled], check=True, capture_output=True)
            # Redirect the production script to a disposable root, never the host.
            (root / SCRIPT.name).write_text(SCRIPT.read_text().replace('--root=/', '--root=' + directory))
            for recipe in recipes:
                data = yaml.safe_load(recipe.read_text())
                command, = (s for m in data['modules'] for s in m.get('snippets', []) if SCRIPT.name in s)
                self.assertTrue(command.startswith('RUN --mount='))
                body = command.split(' ', 2)[2].replace('/tmp/files/scripts', directory)
                result = subprocess.run(['bash', '-ec', body], capture_output=True, text=True)
                self.assertEqual(result.returncode, 0, result.stderr)
            for target, names in [('enabled', enabled), ('disabled', disabled), ('masked', masked)]:
                for name in names:
                    state = subprocess.run([*systemctl, 'is-enabled', name], text=True, capture_output=True)
                    self.assertEqual(state.stdout.strip(), target, name)

    def test_false_success_on_one_unit_fails_the_build(self):
        with tempfile.TemporaryDirectory() as directory:
            tool = Path(directory) / 'systemctl'
            tool.write_text('''#!/bin/bash
[[ "$1" == --root=/ ]] || exit 2
if [[ "$2" == is-enabled ]]; then
  if [[ "$3" == missing.service ]]; then echo disabled; exit 1; fi
  echo enabled
fi
''')
            tool.chmod(0o755)
            result = subprocess.run(['bash', SCRIPT, 'enable', 'ok.service', 'missing.service'],
                                    env=dict(os.environ, PATH=directory + ':' + os.environ['PATH']),
                                    capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('missing.service: expected enabled', result.stderr)
