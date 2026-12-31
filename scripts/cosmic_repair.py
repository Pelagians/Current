"""Source RPM inputs shared by the native repair builder and bundle verifier."""


def patch_names(source):
    yield source['patch']
    if 'wayland_patch' in source:
        yield source['wayland_patch']


def patch_bytes(inputs, source):
    # One %autosetup patch and one receipt hash cover the entire ordered diff.
    return b''.join((inputs / 'patches' / name).read_bytes() for name in patch_names(source))


def repaired_version(source):
    return source['version'] + '.current' + str(source.get('repair', 1))
