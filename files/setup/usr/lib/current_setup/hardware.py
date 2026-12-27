"""Read-only discovery and deterministic recommendations, independent of UI."""
import json
import platform
import re
from pathlib import Path

from .efi import installed_vendor
from .matrix import DESKTOPS, load_rows

V2 = set('cx16 lahf_lm popcnt pni ssse3 sse4_1 sse4_2'.split())
# Linux exposes usable AVX only when OSXSAVE is active; /proc omits osxsave itself.
V3 = V2 | set('avx avx2 bmi1 bmi2 f16c fma abm movbe xsave'.split())


def read(path):
    try:
        return path.read_text().strip().replace('\0', ' ')
    except (OSError, UnicodeError):
        return ''


def discover(root=Path('/'), architecture=None):
    arch = architecture or platform.machine()
    arch = {'amd64': 'x86_64', 'arm64': 'aarch64'}.get(arch, arch)
    cpu = read(root / 'proc/cpuinfo')
    flag_sets = [set(line.split(':', 1)[1].split()) for line in cpu.splitlines()
                 if line.startswith(('flags\t', 'flags ', 'Features\t', 'Features '))]
    flags = set.intersection(*flag_sets) if flag_sets else set()
    gpus = []
    for device in sorted((root / 'sys/bus/pci/devices').glob('*')):
        if not read(device / 'class').lower().startswith('0x03'):
            continue
        gpus.append({'slot': device.name, 'vendor': read(device / 'vendor').lower().removeprefix('0x'),
                     'device': read(device / 'device').lower().removeprefix('0x'),
                     'subsystem_vendor': read(device / 'subsystem_vendor').lower().removeprefix('0x'),
                     'subsystem_device': read(device / 'subsystem_device').lower().removeprefix('0x')})
    uefi = (root / 'sys/firmware/efi').is_dir()
    secure = 'unknown'
    try:
        # Only the UEFI global namespace defines this flag.
        data = (root / 'sys/firmware/efi/efivars/SecureBoot-8be4df61-93ca-11d2-aa0d-00e098032b8c').read_bytes()
        if len(data) == 5 and data[4] in (0, 1):
            secure = 'enabled' if data[4] else 'disabled'
    except OSError:
        pass
    owner = None
    if uefi and secure != 'disabled':
        try:
            owner = installed_vendor(root, arch)
        except (OSError, KeyError, TypeError, ValueError):
            pass
    model = ' '.join(filter(None, [read(root / 'sys/firmware/devicetree/base/compatible'),
                                   read(root / 'sys/firmware/devicetree/base/model'),
                                   read(root / 'sys/class/dmi/id/sys_vendor'),
                                   read(root / 'sys/class/dmi/id/product_name')]))
    return {'architecture': arch, 'cpu_flags': sorted(flags), 'gpus': gpus,
            'uefi': uefi, 'secure_boot': secure, 'efi_vendor': owner, 'platform': model,
            'cpu_level': (3 if V3 <= flags else 2 if V2 <= flags else 1) if arch == 'x86_64' and flag_sets else None}


def catalogue(matrix_path, compatibility_path):
    rows = load_rows(matrix_path)
    data = json.loads(compatibility_path.read_text())
    if (not isinstance(data, dict) or data.get('schema') != 2 or data.get('qualification') != 'experimental'
            or data.get('cpu_levels') != {'fedora': 1, 'alma9': 2, 'alma10': 3}
            or not isinstance(data.get('nvidia_versions'), dict)
            or set(data['nvidia_versions']) != {'nvidia-open', 'nvidia-580'}
            or not isinstance(data.get('nvidia'), dict) or not data['nvidia']):
        raise ValueError('Unsupported or missing compatibility metadata')
    for device, info in data['nvidia'].items():
        if (not re.fullmatch(r'[0-9a-f]{4}(?::[0-9a-f]{4}:[0-9a-f]{4})?', device)
                or not isinstance(info, dict) or not isinstance(info.get('name'), str) or not info['name']
                or info.get('drivers') not in (['nvidia-open'], ['nvidia-580'], ['nvidia-open', 'nvidia-580'])):
            raise ValueError('Invalid NVIDIA compatibility entry')
    return rows, data


def gpu_driver(hardware, compatibility, warnings):
    """Pick one native variant for the whole machine, or require manual fallback."""
    devices = hardware['gpus']
    if len(devices) > 1:
        warnings.append('Multiple GPUs detected. Hybrid graphics and display routing need hardware qualification.')
    reasons = []
    common = {'nvidia-open', 'nvidia-580'}
    nvidia = False
    unknown_nvidia = False
    manual = False
    for gpu in devices:
        vendor = gpu['vendor'].lower()
        if vendor != '10de':
            if vendor not in ('1002', '8086', '1af4', '1234'):
                manual = True
                warnings.append('Unknown graphics vendor. Display support is unqualified.')
            continue
        nvidia = True
        key = ':'.join(gpu.get(field, '').lower() for field in ('device', 'subsystem_vendor', 'subsystem_device'))
        table = compatibility['nvidia']
        record = table.get(key) or table.get(gpu['device'].lower())
        if record is None:
            warnings.append(f'No matching NVIDIA PCI record for 10de:{key.rstrip(":")}. '
                            'Only manual standard fallback is available.')
            common.clear()
            unknown_nvidia = True
            continue
        reasons.append(f"NVIDIA {record['name']} ({gpu['device']}) matches " + ', '.join(record['drivers']))
        common.intersection_update(record['drivers'])
    if not nvidia:
        reasons.append('No NVIDIA display controller detected. Use the standard image.')
        return 'standard', manual, reasons
    if not common and not unknown_nvidia:
        warnings.append('No NVIDIA driver supports all detected GPUs together. Only manual standard fallback is available.')
    if hardware['secure_boot'] != 'disabled':
        warnings.append('NVIDIA module signing and enrollment are unqualified with Secure Boot enabled or unknown. '
                        'Only manual standard fallback is available.')
        common.clear()
    if not common:
        return 'standard', True, reasons
    return ('nvidia-open' if 'nvidia-open' in common else 'nvidia-580'), manual, reasons


def kernel_restriction(hardware, platform):
    """A signed OCI image can still contain a kernel rejected by the installed shim."""
    if hardware.get('secure_boot') == 'disabled':
        return None
    owner = hardware.get('efi_vendor')
    if owner not in ('fedora', 'almalinux'):
        return ('Secure Boot may be active and the managed EFI vendor is unknown. '
                'Check sudo bootupctl status before selecting an image.')
    target = {'alma9': 'almalinux', 'alma10': 'almalinux', 'fedora': 'fedora'}
    if platform != 'auto' and target.get(platform) != owner:
        return (f'Secure Boot is enabled or unknown. The {owner} shim may reject the requested kernel. '
                f'Choose an image from the installed EFI vendor ({owner}).')
    return None


def recommend(hardware, rows, compatibility, distribution='auto', role='server', desktop='gnome'):
    if distribution not in ('auto', 'fedora', 'alma10', 'alma9'):
        raise ValueError('Unknown distribution')
    if role not in ('server', 'workstation') or desktop not in DESKTOPS:
        raise ValueError('Unknown role or desktop')
    arch = hardware['architecture']
    blocked = []
    warnings = ['No bootstrap-to-destination transition is boot-qualified yet.']
    if arch not in ('x86_64', 'aarch64'):
        blocked.append('Unsupported CPU architecture')
    if not hardware['uefi']:
        blocked.append('This installer requires UEFI; legacy BIOS and non-UEFI ARM are unqualified')
    if arch == 'aarch64':
        if any(word in hardware['platform'].lower() for word in ('apple', 'asahi')):
            blocked.append('Apple Silicon/Asahi is not supported by this generic ARM UEFI installer')
        warnings.append('Generic ARM64 UEFI candidate only; board firmware and boot support are unqualified.')
    if hardware['secure_boot'] == 'unknown':
        warnings.append('Secure Boot status could not be read.')
    restriction = kernel_restriction(hardware, distribution)
    if restriction:
        blocked.append(restriction)
    elif hardware['secure_boot'] != 'disabled':
        warnings.append(f"Secure Boot limits kernel selection to the managed EFI vendor ({hardware['efi_vendor']}).")
    driver, manual, gpu_reasons = gpu_driver(hardware, compatibility, warnings)
    environment = 'server' if role == 'server' else desktop
    lane = [r for r in rows if r['role'] == role and r['environment'] == environment
            and not kernel_restriction(hardware, r['platform'])
            and r['architecture'] == arch and (distribution == 'auto' or r['platform'] == distribution)]
    if driver != 'standard' and lane and not any(r['driver'] == driver for r in lane):
        warnings.append(f'No {driver} image for this distribution and architecture. '
                        'Change distribution or explicitly select standard without NVIDIA acceleration.')
        driver = 'standard'
        manual = True
    candidates = []
    rejected = []
    for row in rows:
        if row['role'] != role or row['environment'] != environment:
            continue
        reasons = list(blocked)
        if row['architecture'] != arch:
            reasons.append('Architecture mismatch')
        if distribution != 'auto' and row['platform'] != distribution:
            continue
        if distribution == 'auto' and not restriction:
            conflict = kernel_restriction(hardware, row['platform'])
            if conflict:
                reasons.append(conflict)
        if row['driver'] != driver:
            reasons.append(f'Filtered by GPU selection and Secure Boot policy ({driver})')
        if arch == 'x86_64' and compatibility['cpu_levels'][row['platform']] > 1:
            level = hardware['cpu_level']
            if level is None or level < compatibility['cpu_levels'][row['platform']]:
                reasons.append('Required x86-64 CPU feature level unavailable')
        if reasons:
            rejected.append({'image': row['image'], 'architecture': row['architecture'], 'reasons': reasons})
            continue
        notes = list(warnings)
        if row['platform'] != 'fedora':
            notes.append('Check bootloader, SELinux, network and retained /etc after the switch. '
                         'Service EFI updates from the original bootloader vendor.')
        if arch == 'aarch64' and row['platform'].startswith('alma'):
            notes.append('Alma ARM uses supplemental package sources; see arm-image-lanes.md.')
        if driver == 'standard' and any(g['vendor'].lower() == '10de' for g in hardware['gpus']):
            notes.append('Standard fallback does not promise NVIDIA acceleration or a working graphical login.')
        candidates.append(dict(row, reference=f"ghcr.io/pelagians/{row['image']}:latest",
                               compatibility='experimental', build_status='inventory-only', boot_qualified=False, driver_qualified=False,
                               warnings=notes, reasons=['Matches native architecture and requested role/desktop',
                               *(['Meets native CPU requirements'] if arch == 'x86_64' else []), *gpu_reasons]))
    candidates.sort(key=lambda row: ('fedora', 'alma10', 'alma9').index(row['platform']))
    return {'schema': 1, 'hardware': hardware, 'preferences': {'distribution': distribution,
            'role': role, 'desktop': desktop}, 'recommended': None if manual or not candidates else candidates[0],
            'candidates': candidates, 'rejected': rejected, 'warnings': warnings, 'blocked': blocked,
            'manual_selection_required': manual}
