#!/usr/bin/env python3
"""Validate recipe composition against the supported manifest."""
from __future__ import annotations

from collections import defaultdict
import re

from image_matrix import (ALLOWED_PLATFORMS, ROOT, die, load_rows, managed_flatpaks,
                          read_recipe, recipe_graph, recipe_modules, rpm_packages)

LAYERS = ROOT / 'recipes/layers'


def validate_recipe(row, platforms):
    image = row['image']
    platform = row['platform']
    desktop = row['environment']
    driver = row['driver']
    workstation = row['role'] == 'workstation'
    alma = platform.startswith('alma')
    recipe = ROOT / row['recipe']
    data = read_recipe(recipe)
    if data.get('name') != image:
        die(f"{recipe}: recipe name must match manifest image")
    if alma and str(data.get('image-version')) != platform.removeprefix('alma'):
        die(f"{image}: pin the base image to the AlmaLinux major version")
    if set(data.get('platforms', [])) != platforms:
        die(f"{image} must explicitly select {platforms}")

    files = []
    positions = defaultdict(list)
    packages = {}
    for index, (owner, module) in enumerate(recipe_modules(recipe, files=files)):
        positions[owner].append(index)
        for package in rpm_packages(module):
            packages.setdefault(package, index)
        if module['type'] == 'default-flatpaks' and 'flatpak' not in packages:
            die(f'{image}: install flatpak before configuring Flatpak remotes')
        if 'distrobox-helper-links.sh' in module.get('scripts', []) and 'distrobox' not in packages:
            die(f'{image}: Distrobox helper links must follow distrobox installation')

    def check(layer, expected=True, *, before=None):
        path = LAYERS / f'{layer}.yml'
        count = files.count(path)
        if count != int(expected):
            die(f"{image}: expected {int(expected)} occurrences of {layer}.yml, found {count}")
        if expected and before:
            target = LAYERS / f'{before}.yml'
            if not positions[path] or not positions[target] or positions[path][-1] >= positions[target][0]:
                die(f"{image}: {layer}.yml must precede {before}.yml")

    # Alma needs its extra repositories before the shared operator tools.
    for distro in ALLOWED_PLATFORMS:
        check(f'{distro}/core', platform == distro)
    check('alma/core', alma, before='shared/core-base')
    check('shared/bootupd-reader', alma, before='shared/core-base')
    check('shared/setup', before='shared/initramfs')
    check('shared/initramfs', before='shared/signing')
    check('shared/signing')
    workstation_layer = 'alma9/workstation' if platform == 'alma9' else 'shared/workstation-modern'
    check('shared/core-base', before='shared/workstation-common' if workstation else 'shared/server')
    check('shared/server', not workstation)

    # A server must never pull in a desktop, its portals or the workstation defaults.
    for layer in ('alma9/workstation', 'shared/workstation-modern'):
        check(layer, workstation and layer == workstation_layer)
    check('shared/workstation-common', workstation, before=workstation_layer)
    if workstation:
        policy = positions[LAYERS / 'shared/flatpak-base.yml']
        if not policy or 'flatpak' not in packages or packages['flatpak'] >= policy[0]:
            die(f'{image}: install flatpak before applying the Flatpak layer')
    check('shared/flatpak-base', workstation)
    for environment, variants in {
        'gnome': {'alma9/gnome': platform == 'alma9', 'shared/workstation-gnome-modern': platform != 'alma9'},
        'kde': {'alma9/kde': platform == 'alma9', 'shared/workstation-kde-modern': platform != 'alma9'},
        'cosmic': {'alma/cosmic': alma, 'fedora/cosmic': not alma},
    }.items():
        shared = f'shared/workstation-{environment}'
        check(shared, desktop == environment)
        for variant, applicable in variants.items():
            selected = desktop == environment and applicable
            # GNOME adds overrides after the common desktop. KDE and COSMIC
            # prepare packages or repositories before the shared install.
            check(variant, selected)
            if selected:
                first, second = (shared, variant) if environment == 'gnome' else (variant, shared)
                check('shared/flatpak-base', before=first)
                check(first, before=second)

    nvidia = driver != 'standard'
    # ROCm at the end of the platform core must select the OpenCL loader first.
    if nvidia and platform in ('fedora', 'alma10'):
        check(f'{platform}/core', before='shared/nvidia-base')
    check('shared/nvidia-base', nvidia)
    check('shared/nvidia-open-common', driver == 'nvidia-open')
    check('alma/nvidia-common', alma and nvidia)
    family = 'alma' if alma else 'fedora'
    extras = f'{family}/nvidia-workstation' if workstation else None
    check('alma/nvidia-open', alma and driver == 'nvidia-open', before=extras)
    check('alma9/nvidia-580', platform == 'alma9' and driver == 'nvidia-580', before=extras)
    check('fedora/nvidia-580', platform == 'fedora' and driver == 'nvidia-580', before=extras)
    check('fedora/nvidia-open', platform == 'fedora' and driver == 'nvidia-open', before=extras)
    check('alma/nvidia-workstation', workstation and nvidia and alma)
    check('fedora/nvidia-workstation', workstation and nvidia and platform == 'fedora')

    return files


def validate_layers(used):
    unused = set(LAYERS.rglob('*.yml')) - used
    if unused:
        die('Unreferenced recipe layers: ' + ', '.join(str(path.relative_to(LAYERS)) for path in sorted(unused)))

    owners = defaultdict(list)
    for path in used:
        modules = read_recipe(path)['modules']
        if path.parent == LAYERS / 'shared':
            for token in ('epel-release', 'config-manager --set-enabled crb'):
                if token in path.read_text():
                    die(f'{path}: move Alma-only setup ({token}) to layers/alma/core.yml')
        if path.stem in ('workstation-kde', 'workstation-kde-modern', 'kde'):
            installs = [m['install'] for m in modules if m.get('type') == 'dnf']
            if not installs or any(i.get('install-weak-deps') is not False for i in installs):
                die(f"{path}: disable weak dependencies for each KDE transaction")
            if (any('groups' in install for install in installs)
                    or any(pkg.startswith('@') for m in modules for pkg in rpm_packages(m))
                    or re.search(r'\bgroupinstall\b|\bgroup install\b', path.read_text())):
                die(f"{path}: select individual KDE RPMs without groups")

        for module in modules:
            if module.get('type') == 'systemd':
                die(f'{path}: use offline systemctl with state verification')
            for item in (*rpm_packages(module), *managed_flatpaks(module)):
                if item == 'cockpit-pcp':
                    die(f'cockpit-pcp must not be layered into Current recipes: {path}')
                owners[item].append(path)
            for payload in module.get('files', []):
                owners['source: ' + payload['source']].append(path)
            for script in module.get('scripts', []):
                owners[script].append(path)

    for name, items in {
        'shared/core-base': ['source: base/runtime', 'source: k3s/shared', 'pcp', 'cockpit', 'helm',
                             '/usr/bin/locate', 'distrobox', 'distrobox-helper-links.sh'],
        'alma/core': ['dnf-plugins-core', 'epel-release'],
        'fedora/core': ['dnf5-plugins'],
        'shared/nvidia-base': ['pcp-pmda-nvidia-gpu'],
        'shared/flatpak-base': ['source: flatpak/base'],
        'shared/workstation-common': [
            'source: workstation/shared', 'systemd-oomd-defaults', 'NetworkManager-openconnect',
            'ModemManager', 'libva', 'libvdpau', 'mesa-dri-drivers', 'tcpdump',
            'flatpak', 'flatpak-selinux', 'xdg-desktop-portal', 'xdg-desktop-portal-gtk',
        ],
        'shared/workstation-gnome': ['source: gnome/shared', 'org.gnome.Loupe'],
        'alma9/gnome': ['source: gnome/alma9'],
        'alma9/workstation': ['libva-utils'],
        'shared/workstation-kde': ['xdg-desktop-portal-kde'],
    }.items():
        layer = LAYERS / f'{name}.yml'
        for item in items:
            if owners[item] != [layer]:
                die(f'{item} must appear exactly once in {layer}, found in {owners[item]}')


def main():
    rows = load_rows()
    fedora_580 = [row for row in rows if row['platform'] == 'fedora' and row['driver'] == 'nvidia-580']
    if len(fedora_580) != 8 or {row['environment'] for row in fedora_580} != {'server', 'gnome', 'cosmic', 'kde'}:
        die('Expected Fedora NVIDIA 580 on both architectures for server, GNOME, COSMIC and KDE')

    images = defaultdict(list)
    for row in rows:
        images[row['image']].append(row)

    # The bootstrap uses shared layers but is outside the published inventory.
    used = set(recipe_graph(ROOT / 'recipes/bootstrap.yml'))
    for builds in images.values():
        platforms = {'linux/arm64' if row['architecture'] == 'aarch64' else 'linux/amd64' for row in builds}
        used.update(validate_recipe(builds[0], platforms))
    validate_layers(used)


if __name__ == '__main__':
    main()
