"""Exercise the shared include walker using temporary recipe trees."""
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import image_matrix as matrix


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
            layer.write_text('modules: []\n')
            with patch.object(matrix, 'ROOT', root):
                self.assertEqual(matrix.recipe_graph(recipe), [recipe, layer, layer])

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
                    matrix.recipe_graph(recipe)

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
            graph = matrix.recipe_graph(matrix.ROOT / row['recipe'])
            selections = [line.strip()[2:] for path in graph for line in path.read_text().splitlines()
                          if line.strip().startswith('- ')]
            with self.subTest(image=row['image']):
                self.assertEqual([item for item in selections if item in monitors.values()],
                                 [monitors[row['environment']]])
                for tool in ('zip', 'unzip', 'tar', 'gzip', 'bzip2', 'xz', 'zstd', '7zip'):
                    self.assertIn(tool, selections)
                self.assertIn('org.gnome.DejaDup', selections)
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
            apps = [item for item in selections if item.startswith(('app.', 'com.', 'dev.', 'io.', 'it.', 'net.', 'org.'))]
            retired = {'com.usebottles.bottles', 'net.nokyan.Resources',
                       'io.github.flattool.Ignition', 'io.github.giantpinkrobots.flatsweep'}
            self.assertFalse(retired.intersection(apps), row['image'])
            self.assertEqual(len(apps), len(set(apps)), row['image'])
