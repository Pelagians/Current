"""Permit automatic EFI updates only for the installed bootupd vendor."""
import json
from pathlib import Path
import platform
import re
import sys


SUFFIX = {'x86_64': 'x64', 'aarch64': 'aa64'}


def vendor(paths, suffix):
    shim, grub = 'shim' + suffix + '.efi', 'grub' + suffix + '.efi'
    vendors = set()
    names = {path.lower() for path in paths}
    for path in names:
        directory, _, filename = path.partition('/')
        if filename in (shim, grub):
            vendors.add(directory)
    if len(vendors) != 1:
        raise ValueError('missing or ambiguous EFI owner')
    owner = vendors.pop()
    if (not re.fullmatch(r'[a-z0-9_.-]+', owner) or owner in ('.', '..', 'boot')
            or not all(owner + '/' + name in names for name in (shim, grub))):
        raise ValueError('incomplete EFI loader pair')
    return owner


def installed_vendor(root, arch):
    suffix = SUFFIX[arch]
    # Only bootupd's installed inventory identifies what its diff can remove.
    # Other vendors may legitimately have files on the same ESP.
    state = json.loads((root / 'boot/bootupd-state.json').read_text())
    children = state['installed']['EFI']['filetree']['children']
    if not isinstance(children, dict):
        raise ValueError('invalid bootupd EFI inventory')
    return vendor(children, suffix)


def check(root, arch):
    if not (root / 'sys/firmware/efi').is_dir():
        return
    installed = installed_vendor(root, arch)
    suffix = SUFFIX[arch]

    # Mirror bootupd's versioned component layout and older update directory.
    lib = root / 'usr/lib'
    dirs = [d for d in (lib / 'efi').glob('*/*/EFI') if d.is_dir()]
    if not dirs:
        dirs = [lib / 'bootupd/updates/EFI']
    offered = vendor((str(path.relative_to(d)) for d in dirs
                      for path in d.glob('*/*') if path.is_file()), suffix)
    if installed != offered:
        raise ValueError(f'installed EFI owner {installed}, image offers {offered}')


def main():
    try:
        check(Path('/'), platform.machine())
    except (OSError, KeyError, TypeError, ValueError) as error:
        print(f'Current deferred automatic bootloader update: {error}. '
              'Check bootupctl status and service EFI updates from the original vendor.',
              file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
