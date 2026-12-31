"""Record guest-observed firmware state for disposable installer VM tests."""
import argparse
import json
import os
from pathlib import Path
import uuid

EFI_GLOBAL = '8be4df61-93ca-11d2-aa0d-00e098032b8c'
EFI_SHIM = '605dab50-e046-4300-abb6-3dd810dd8b23'


def collect(root=Path('/')):
    efi = root / 'sys/firmware/efi'

    def flag(name, guid=EFI_GLOBAL):
        data = (efi / 'efivars' / f'{name}-{guid}').read_bytes()
        # efivarfs prepends four bytes of variable attributes.
        if len(data) != 5 or data[4] not in (0, 1):
            raise ValueError(f'Invalid EFI {name} flag')
        return bool(data[4])

    try:
        shim_disabled = flag('MokSBStateRT', EFI_SHIM)
    except FileNotFoundError:
        shim_disabled = None  # shim normally omits this opt-out variable
    lockdown = (root / 'sys/kernel/security/lockdown').read_text().strip()
    boot_id = (root / 'proc/sys/kernel/random/boot_id').read_text().strip()
    kernel = os.uname()
    return dict(architecture=kernel.machine, kernel=kernel.release, boot_id=uuid.UUID(boot_id).hex,
                uefi=efi.is_dir(), secure_boot=flag('SecureBoot'), setup_mode=flag('SetupMode'),
                shim_disabled=shim_disabled, lockdown=lockdown)


def validate(report, arch, secure_boot):
    if (not isinstance(report, dict) or report.get('uefi') is not True
            or arch not in ('aarch64', 'x86_64') or report.get('architecture') != arch):
        raise ValueError('Wrong guest architecture or missing UEFI')
    boot_id = report.get('boot_id')
    if (not isinstance(boot_id, str) or boot_id == '0' * 32 or uuid.UUID(boot_id).hex != boot_id
            or not isinstance(report.get('kernel'), str) or not report['kernel'].strip()):
        raise ValueError('Invalid guest boot identity')
    if (type(secure_boot) is not bool or report.get('secure_boot') is not secure_boot
            or type(report.get('setup_mode')) is not bool or 'shim_disabled' not in report
            or (report['shim_disabled'] is not None and type(report['shim_disabled']) is not bool)):
        raise ValueError('Missing or unexpected Secure Boot state')
    # Only the bracketed mode is active. Other names are available modes.
    state = report.get('lockdown')
    active = [s for s in state.split() if '[' in s or ']' in s] if isinstance(state, str) else []
    if len(active) != 1 or active[0] not in ('[none]', '[integrity]', '[confidentiality]'):
        raise ValueError('Invalid kernel lockdown mode')
    if secure_boot and (report['setup_mode'] or report['shim_disabled'] or active[0] == '[none]'):
        raise ValueError('Secure Boot requires user mode, shim validation and kernel lockdown')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('arch', choices=('x86_64', 'aarch64'))
    parser.add_argument('secure_boot', choices=('on', 'off'))
    args = parser.parse_args()
    evidence = collect()
    print(json.dumps(evidence), flush=True)
    validate(evidence, args.arch, args.secure_boot == 'on')
