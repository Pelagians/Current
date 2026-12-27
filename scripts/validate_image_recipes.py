#!/usr/bin/env python3
"""Validate recipe composition against the supported manifest."""
from __future__ import annotations

from collections import defaultdict
import re

from image_matrix import ALLOWED_PLATFORMS, ROOT, die, load_rows, recipe_graph

LAYERS = ROOT / 'recipes/layers'


def validate_recipe(row, platforms):
    image = row['image']
    platform = row['platform']
    desktop = row['environment']
    driver = row['driver']
    workstation = row['role'] == 'workstation'
    alma = platform.startswith('alma')
    recipe = ROOT / row['recipe']
    text = recipe.read_text(encoding='utf-8')
    if f"name: {image}\n" not in text:
        die(f"{recipe}: recipe name must match manifest image")
    if alma and f"image-version: {platform.removeprefix('alma')}" not in text.splitlines():
        die(f"{image}: pin the base image to the AlmaLinux major version")
    if set(re.findall(r'^  - (linux/\S+)$', text, re.M)) != platforms:
        die(f"{image} must explicitly select {platforms}")

    graph = recipe_graph(recipe)

    def check(layer, expected=True, *, before=None):
        path = LAYERS / f'{layer}.yml'
        count = graph.count(path)
        if count != int(expected):
            die(f"{image}: expected {int(expected)} occurrences of {layer}.yml, found {count}")
        if expected and before:
            target = LAYERS / f'{before}.yml'
            if target not in graph or graph.index(path) >= graph.index(target):
                die(f"{image}: {layer}.yml must precede {before}.yml")

    # Alma needs its extra repositories before the shared operator tools.
    for distro in ALLOWED_PLATFORMS:
        check(f'{distro}/core', platform == distro)
        check(f'{distro}/workstation', workstation and platform == distro)
    check('shared/core-base', before='alma/core' if alma else 'shared/core')
    check('shared/services')
    check('shared/system-policy')
    check('alma/core', alma, before='shared/core')
    check('shared/core', before=f'{platform}/workstation' if workstation else 'shared/server')
    check('shared/server', not workstation)

    # A server must never pull in a desktop, its portals or the workstation defaults.
    kde_variant = 'alma9/kde' if platform == 'alma9' else 'shared/workstation-kde-modern'
    first_desktop = kde_variant if desktop == 'kde' else f'shared/workstation-{desktop}'
    check('shared/flatpak-base', workstation, before='shared/workstation-common')
    check('shared/workstation-common', workstation, before=first_desktop)
    check('shared/workstation-modern', workstation and platform != 'alma9')
    for environment in ('gnome', 'cosmic', 'kde'):
        check(f'shared/workstation-{environment}', desktop == environment)

    check('shared/workstation-gnome-modern', desktop == 'gnome' and platform != 'alma9')
    check('alma9/gnome', desktop == 'gnome' and platform == 'alma9')
    for family in ('alma', 'fedora'):
        check(f'{family}/cosmic', desktop == 'cosmic' and platform.startswith(family),
              before='shared/workstation-cosmic')
    check('alma9/cosmic-assets', platform == 'alma9' and desktop == 'cosmic', before='alma/cosmic')
    for variant in ('alma9/kde', 'shared/workstation-kde-modern'):
        check(variant, desktop == 'kde' and variant == kde_variant, before='shared/workstation-kde')

    # Supplemental packages precede the transaction that needs them. The same
    # recipe runs on both CPUs, with an architecture guard inside each module.
    arm = 'linux/arm64' in platforms
    check('alma9/arm-core', arm and platform == 'alma9', before='shared/core-base')
    check('alma10/arm-gnome', arm and platform == 'alma10' and desktop == 'gnome',
          before='shared/workstation-gnome-modern')
    for distro in ('alma9', 'alma10'):
        check(f'{distro}/arm-cosmic', arm and platform == distro and desktop == 'cosmic',
              before='alma/cosmic')

    nvidia = driver != 'standard'
    # ROCm at the end of the platform core must select the OpenCL loader first.
    if nvidia and platform in ('fedora', 'alma10'):
        check(f'{platform}/core', before='shared/nvidia-base')
    check('shared/nvidia-base', nvidia)
    check('shared/nvidia-open-common', driver == 'nvidia-open')
    check('alma/nvidia-common', alma and nvidia)
    check('alma/nvidia-open', alma and driver == 'nvidia-open')
    check('alma9/nvidia-open', platform == 'alma9' and driver == 'nvidia-open')
    check('alma9/nvidia-580', platform == 'alma9' and driver == 'nvidia-580')
    check('fedora/nvidia-580', platform == 'fedora' and driver == 'nvidia-580')
    check('fedora/nvidia-open', platform == 'fedora' and driver == 'nvidia-open')
    check('fedora/nvidia-akmod', platform == 'fedora' and nvidia)
    for family in ('alma', 'alma9', 'fedora'):
        check(f'{family}/nvidia-workstation', workstation and nvidia and platform.startswith(family))

    return graph


def validate_layers(used):
    unused = set(LAYERS.rglob('*.yml')) - used
    if unused:
        die('Unreferenced recipe layers: ' + ', '.join(str(path.relative_to(LAYERS)) for path in sorted(unused)))

    for layer in (LAYERS / 'shared').glob('*.yml'):
        source = layer.read_text()
        for token in ('epel-release', 'config-manager --set-enabled crb', 'subscription-manager'):
            if token in source:
                die(f'{layer}: move Alma-only setup ({token}) to layers/alma/core.yml')

    for name in ('shared/workstation-kde', 'shared/workstation-kde-modern', 'alma9/kde'):
        layer = LAYERS / f'{name}.yml'
        source = layer.read_text()
        transactions = source.count('- type: dnf')
        if not transactions or source.count('install-weak-deps: false') != transactions:
            die(f"{layer}: disable weak dependencies for each KDE transaction")
        if re.search(r'^\s*(?:groups:|-\s*["\']?@)|\bgroupinstall\b|\bgroup install\b', source, re.M):
            die(f"{layer}: select individual KDE RPMs without groups")

    # Check ownership of individual packages and payloads within combined layers.
    owners = defaultdict(list)
    for path in used:
        text = path.read_text()
        if 'cockpit-pcp' in text:
            die(f'cockpit-pcp must not be layered into Current recipes: {path}')
        for item in re.findall(r'^\s*-\s+(.+)$', text, re.M):
            owners[item.strip()].append(path)

    for name, items in {
        'shared/core': ['cockpit', 'source: ceph-host/shared'],
        'shared/services': ['source: k3s/shared', 'pcp', 'pmcd.service', 'pmlogger.service', 'tailscaled.service'],
        'shared/nvidia-base': ['pcp-pmda-nvidia-gpu', 'current-pcp-nvidia-pmda-apply.service'],
        'shared/flatpak-base': ['source: flatpak/cleanup', 'source: flatpak/base'],
        'shared/workstation-common': ['source: workstation/shared', 'current-workstation-dm-apply.service'],
        'shared/workstation-gnome': ['source: gnome/shared'],
        'alma9/gnome': ['source: gnome/alma9'],
        'shared/workstation-kde': ['xdg-desktop-portal-kde'],
    }.items():
        layer = LAYERS / f'{name}.yml'
        for item in items:
            if owners[item] != [layer]:
                die(f'{item} must appear exactly once in {layer}, found in {owners[item]}')

    core_text = (LAYERS / 'shared/core.yml').read_text()
    if not core_text.index('- distrobox\n') < core_text.index('- distrobox-helper-links.sh'):
        die('Distrobox helper links must follow distrobox installation')


rows = load_rows()
fedora_580 = [row for row in rows if row['platform'] == 'fedora' and row['driver'] == 'nvidia-580']
if len(fedora_580) != 8 or {row['environment'] for row in fedora_580} != {'server', 'gnome', 'cosmic', 'kde'}:
    die('Expected Fedora NVIDIA 580 on both architectures for server, GNOME, COSMIC and KDE')

images = defaultdict(list)
for row in rows:
    images[row['image']].append(row)

used = set()
for builds in images.values():
    platforms = {'linux/arm64' if row['architecture'] == 'aarch64' else 'linux/amd64' for row in builds}
    used.update(validate_recipe(builds[0], platforms))
validate_layers(used)
