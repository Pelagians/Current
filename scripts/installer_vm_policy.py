"""Check the installed Fedora Secure Boot policy inside a disposable guest."""
import json
import subprocess
import sys


def status():
    doc = json.loads(subprocess.check_output(['bootc', 'status', '--json']))
    assert not doc['status'].get('staged') and not doc['status'].get('rollbackQueued')
    assert doc['spec'].get('bootOrder') != 'rollback'
    return doc['status']['booted']['image']


def check(stage, arch):
    before = status()
    plan = json.loads(subprocess.check_output(['current', 'setup', 'plan']))
    assert plan['hardware']['secure_boot'] == 'enabled'
    assert plan['hardware']['efi_vendor'] == 'fedora'
    assert plan['hardware']['architecture'] == arch
    assert [row['image'] for row in plan['candidates']] == ['fedora-server']
    for distro in ('alma9', 'alma10'):
        plan = json.loads(subprocess.check_output(['current', 'setup', 'plan', '--distribution', distro]))
        assert not plan['candidates'] and plan['recommended'] is None
        assert any('Secure Boot' in reason for reason in plan['blocked'])
        print(distro, plan['blocked'])
        if stage == 'destination':
            # A non-existent revision also prevents staging if the gate regresses.
            result = subprocess.run(['current', 'rebase', '--image', distro + '-server', '--channel', 'latest',
                                     '--revision', '0' * 40], stdin=subprocess.DEVNULL, text=True, capture_output=True)
            print(result.returncode, result.stderr)
            assert result.returncode == 1 and 'Secure Boot' in result.stderr
            assert 'REBASE_RESOLVED=' not in result.stdout
    assert status() == before


if __name__ == '__main__':
    check(*sys.argv[1:])
