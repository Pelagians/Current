"""Exercise the shared include walker using temporary recipe trees."""
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import image_matrix as matrix
import validate_image_recipes as validator


class RecipeGraph(unittest.TestCase):
    def test_bootupd_backport_is_scoped_to_native_legacy_readers(self):
        recipes = matrix.ROOT / 'recipes'
        for recipe in [recipes / 'bootstrap.yml', *sorted((recipes / 'images').rglob('*.yml'))]:
            graph = matrix.recipe_graph(recipe)
            lane = next((name for name in ('alma9', 'alma10') if name in recipe.parts), None)
            if recipe.name == 'bootstrap.yml':
                lane = 'fedora'
            stages = [path for path in graph if path.name == 'bootupd-builder.yml']
            self.assertEqual(stages, [recipes / 'layers' / lane / 'bootupd-builder.yml'] if lane else [], recipe)
            self.assertEqual(graph.count(recipes / 'layers/shared/bootupd-reader.yml'), int(bool(lane)), recipe)
            if lane:
                if lane != 'fedora':
                    self.assertIn(f'from: quay.io/almalinuxorg/almalinux-bootc:{lane[4:]}@',
                                  stages[0].read_text())
                self.assertRegex(stages[0].read_text(), r'@sha256:[a-f0-9]{64}\n')
                self.assertIn('stages:\n  - from-file: layers/' + lane + '/bootupd-builder.yml\nmodules:', recipe.read_text())

    def test_el9_policy_directory_relabel_is_nonrecursive_and_destination_owned(self):
        conf = matrix.ROOT / 'files/alma9/runtime/usr/lib/tmpfiles.d/current-selinux-targeted.conf'
        entries = [line for line in conf.read_text().splitlines() if line and not line.startswith('#')]
        self.assertEqual(entries, ['z /etc/selinux/targeted - - - -'])
        layer = matrix.ROOT / 'recipes/layers/alma9/core.yml'
        self.assertIn('source: alma9/runtime', layer.read_text())
        for recipe in (matrix.ROOT / 'recipes/images').rglob('*.yml'):
            self.assertEqual(layer in matrix.recipe_graph(recipe), 'alma9' in recipe.parts, recipe)

    def test_kde_theme_is_a_vendor_default_with_a_checked_native_wallpaper(self):
        defaults = matrix.ROOT / 'files/kde/shared/usr/lib/sddm/sddm.conf.d/zz-current-theme.conf'
        self.assertIn('[Theme]\nCurrent=breeze\n', defaults.read_text())
        layer = (matrix.ROOT / 'recipes/layers/shared/workstation-kde.yml').read_text()
        self.assertIn('/usr/share/sddm/themes/breeze/Main.qml', layer)
        self.assertIn('/usr/share/sddm/themes/breeze/theme.conf', layer)

    def test_nested_includes_preserve_order_and_duplicates(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'recipes/layers').mkdir(parents=True)
            recipe = root / 'recipes/image.yml'
            layer = root / 'recipes/layers/shared.yml'
            recipe.write_text('modules:\n  - from-file: layers/shared.yml\n  - from-file: "recipes/layers/shared.yml" # repeat\n')
            layer.write_text('modules: [{type: files}, {from-file: layers/inner.yml}, {type: script}]')
            inner = layer.with_name('inner.yml')
            inner.write_text('modules: [{type: dnf}]')
            with patch.object(matrix, 'ROOT', root):
                steps = [(path, m['type']) for path, m in matrix.recipe_modules(recipe)]
                self.assertEqual(steps, [(layer, 'files'), (inner, 'dnf'), (layer, 'script')] * 2)

    def test_builder_includes_are_tracked_outside_the_installed_modules(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'recipes/layers').mkdir(parents=True)
            recipe = root / 'recipes/image.yml'
            stage = root / 'recipes/layers/build.yml'
            recipe.write_text('stages: [{from-file: layers/build.yml}]\nmodules: [{type: signing}]')
            with patch.object(matrix, 'ROOT', root):
                with self.assertRaisesRegex(SystemExit, 'missing'):
                    matrix.recipe_graph(recipe)
                stage.write_text('name: build\nmodules: [{type: dnf}]')
                paths = []
                self.assertEqual(list(matrix.recipe_modules(recipe, files=paths)), [(recipe, {'type': 'signing'})])
                self.assertEqual(paths, [recipe, stage])
                stage.write_text('name: build\nmodules: [{from-file: recipes/image.yml}]')
                with self.assertRaisesRegex(SystemExit, 'recursive'):
                    matrix.recipe_graph(recipe)

    def test_cycles_missing_files_and_unsupported_paths_fail(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'recipes').mkdir()
            recipe = root / 'recipes/image.yml'
            for ref, message in [('recipes/image.yml', 'recursive'),
                                 ('layers/absent.yml', 'missing'),
                                 ('unknown.yml', 'unsupported')]:
                recipe.write_text(f'modules:\n  - from-file: {ref}\n')
                with self.subTest(ref=ref), patch.object(matrix, 'ROOT', root), self.assertRaisesRegex(SystemExit, message):
                    list(matrix.recipe_modules(recipe))

    def test_nested_setup_must_run_before_its_consumers(self):
        row = next(row for row in matrix.load_rows() if row['image'] == 'alma9-cosmic')
        for name, child, message in (
            ('alma/core', 'core-base', 'alma/core.yml must precede'),
            ('alma/cosmic', 'workstation-cosmic', 'alma/cosmic.yml must precede'),
            ('shared/workstation-common', 'flatpak-base', 'install flatpak'),
        ):
            with self.subTest(layer=name), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                shutil.copytree(matrix.ROOT / 'recipes', root / 'recipes')
                layers = root / 'recipes/layers'
                path = layers / (name + '.yml')
                data = matrix.read_recipe(path)
                steps = data['modules']
                include = {'from-file': f'layers/shared/{child}.yml'}
                steps.remove(include)
                steps.insert(0, include)
                path.write_text(yaml.safe_dump(data))
                with patch.object(matrix, 'ROOT', root), patch.object(validator, 'ROOT', root), \
                        patch.object(validator, 'LAYERS', layers), self.assertRaisesRegex(SystemExit, message):
                    validator.validate_recipe(row, {'linux/amd64', 'linux/arm64'})

    def test_dnf_transactions_use_bluebuild_cache(self):
        recipes = {row['recipe']: row['platform'] for row in matrix.load_rows()}
        for recipe, platform in recipes.items():
            with self.subTest(recipe=recipe):
                alma = platform.startswith('alma')
                linked = False
                for path, module in matrix.recipe_modules(matrix.ROOT / recipe):
                    if module['type'] == 'dnf' and alma:
                        self.assertTrue(linked, path)
                    for command in module.get('snippets', []):
                        if 'ln -sT libdnf5 /var/cache/dnf' in command:
                            self.assertEqual(module['type'], 'script', path)
                            linked = True
                        if {'dnf', 'dnf4', 'dnf5'}.intersection(command.split()):
                            self.assertNotIn('dnf clean', command, path)
                            if path.name == 'bootupd-reader.yml':
                                self.assertTrue(linked)
                                self.assertIn('--mount=type=tmpfs,dst=/var/cache/libdnf5', command)
                                self.assertIn("dnf -y --disablerepo='*' install", command)
                                continue
                            self.assertEqual(module['type'], 'script', path)
                            if alma and not linked:
                                self.assertIn('--setopt=cachedir=/var/cache/libdnf5', command, path)
                self.assertEqual(linked, alma)

    def test_alma_open_installs_the_cuda_driver_without_the_sdk(self):
        layer = matrix.ROOT / 'recipes/layers/alma/nvidia-open.yml'
        packages = [pkg for _, m in matrix.recipe_modules(layer) for pkg in matrix.rpm_packages(m)]
        self.assertIn('nvidia-driver-cuda', packages)
        self.assertFalse(any(p.startswith('cuda-toolkit') for p in packages))

    def test_r580_checks_follow_the_prebuilt_stream_install(self):
        layer = matrix.ROOT / 'recipes/layers/alma9/nvidia-580.yml'
        commands = [s for _, module in matrix.recipe_modules(layer) for s in module.get('snippets', [])]
        stream, = (s for s in commands if 'module enable nvidia-driver:580' in s)
        install, = (s for s in commands if 'dnf -y install' in s and 'nvidia-driver-cuda' in s)
        self.assertNotIn('cuda-toolkit', install)
        verify, = (s for s in commands if 'verify-nvidia-module.sh 580' in s)
        self.assertLess(commands.index(stream), commands.index(install))
        self.assertLess(commands.index(install), commands.index(verify))

    def test_workstation_apps_cover_shared_roles_once(self):
        # Check direct selections across the actual recipe graph, including
        # Alma 9's Flatpak replacements and the common system app list.
        roles = {
            'backups': {'org.gnome.DejaDup', 'deja-dup', 'org.gnome.World.PikaBackup', 'kbackup', 'kup-backup'},
            'usb writer': {'gnome-disk-utility', 'cosmic-ext-storage', 'org.kde.isoimagewriter',
                           'isoimagewriter', 'mediawriter', 'org.fedoraproject.MediaWriter'},
            'fonts': {'gnome-font-viewer', 'org.gnome.font-viewer', 'plasma-workspace', 'font-manager'},
            'startup': {'gnome-tweaks', 'cosmic-settings', 'plasma-systemsettings'},
            'documents': {'org.gnome.Papers', 'org.kde.okular', 'okular', 'evince', 'papers'},
            'disks': {'gnome-disk-utility', 'cosmic-ext-storage', 'kde-partitionmanager'},
            'disk usage': {'baobab', 'filelight'},
            'appimages': {'it.mijorus.gearlever'},
            'files': {'nautilus', 'cosmic-files', 'dolphin'},
            'terminal': {'ptyxis', 'app.devsuite.Ptyxis', 'cosmic-term', 'konsole', 'konsole5'},
            'scanner': {'simple-scan', 'skanpage'},
            'logs': {'org.gnome.Logs', 'gnome-logs'},
            'firmware': {'org.gnome.Firmware'},
            'editor': {'gnome-text-editor', 'org.gnome.TextEditor', 'cosmic-edit', 'kwrite', 'kate'},
            'calculator': {'gnome-calculator', 'dev.edfloreshz.Calculator', 'kcalc'},
            'viewer': {'loupe', 'org.gnome.Loupe', 'cosmic-viewer', 'org.kde.gwenview', 'gwenview'},
            'video': {'org.gnome.Showtime', 'cosmic-player', 'org.kde.haruna'},
            'camera': {'org.gnome.Snapshot', 'io.github.cosmic_utils.camera', 'org.kde.kamoso'},
            'store': {'gnome-software', 'cosmic-store', 'plasma-discover'},
            'archives': {'org.gnome.FileRoller', 'file-roller', 'ark'},
        }
        monitors = {'gnome': 'gnome-system-monitor', 'cosmic': 'cosmic-monitor',
                    'kde': 'plasma-systemmonitor'}
        for row in matrix.load_rows():
            if row['role'] != 'workstation':
                continue
            modules = [m for _, m in matrix.recipe_modules(matrix.ROOT / row['recipe'])]
            packages = [pkg for m in modules for pkg in matrix.rpm_packages(m)]
            apps = [app for m in modules for app in matrix.managed_flatpaks(m)]
            selections = packages + apps
            with self.subTest(image=row['image']):
                self.assertEqual([item for item in selections if item in monitors.values()],
                                 [monitors[row['environment']]])
                for tool in ('zip', 'unzip', 'tar', 'gzip', 'bzip2', 'xz', 'zstd', '7zip'):
                    self.assertIn(tool, selections)
                self.assertIn('org.gnome.DejaDup', selections)
                self.assertIn('com.github.tchx84.Flatseal', apps)
                self.assertFalse({'flatseal', 'bpftool', 'vulkan-validation-layers'}.intersection(packages))
                if row['platform'] != 'alma9':
                    self.assertIn('glx-utils', packages)
                    self.assertIn('libglvnd-opengl', packages)
                    self.assertFalse({'qt6-qtbase', 'qt6-qtbase-gui', 'qt6-qtdeclarative'}.intersection(packages))
                self.assertIn('NetworkManager-openconnect', packages)
                self.assertNotIn('openconnect-gui', packages)
                self.assertEqual('NetworkManager-openconnect-gnome' in packages, row['environment'] != 'kde')
                if row['environment'] == 'cosmic':
                    self.assertIn('nm-connection-editor', packages)
                if row['environment'] == 'kde':
                    self.assertIn('org.kde.isoimagewriter', selections)
                    printer = 'kde-print-manager' if row['platform'] == 'alma9' else 'plasma-print-manager'
                    self.assertIn(printer, selections)
            if row["environment"] == "gnome" and row["platform"] != "alma9":
                screenshots = {"gnome-shell"}
            else:
                screenshots = {"gnome-screenshot", "cosmic-screenshot", "spectacle"}
            for role, options in (roles | {'screenshots': screenshots}).items():
                with self.subTest(image=row['image'], role=role):
                    matches = [item for item in selections if item in options]
                    self.assertEqual(len(matches), 1, matches)
            retired = {'com.usebottles.bottles', 'net.nokyan.Resources',
                       'io.github.flattool.Ignition', 'io.github.giantpinkrobots.flatsweep'}
            self.assertFalse(retired.intersection(apps), row['image'])
            self.assertEqual(len(apps), len(set(apps)), row['image'])
