"""Exercise the shipped inventory and offline NVIDIA catalogue together."""
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'files/setup/usr/lib'))
from current_setup import hardware, matrix

MATRIX = ROOT / 'files/base/runtime/usr/share/current/image-matrix.tsv'
COMPAT = ROOT / 'files/setup/usr/share/current/setup-compatibility.json'
SPEC = importlib.util.spec_from_file_location('renderer', ROOT / 'scripts/render-setup-gpus.py')
renderer = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(renderer)


class GPUSelection(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows, cls.data = hardware.catalogue(MATRIX, COMPAT)

    def selection(self, *nvidia, arch='x86_64', desktop='kde', distribution='auto'):
        host = json.loads((ROOT / 'scripts/tests/fixtures/setup/intel-uefi.json').read_text())
        host['architecture'] = arch
        for record in nvidia:
            gpu = dict(zip(('device', 'subsystem_vendor', 'subsystem_device'), record.split(':')))
            host['gpus'].append(dict(gpu, vendor='10de'))
        return hardware.recommend(host, self.rows, self.data, role='workstation', desktop=desktop,
                                  distribution=distribution)

    def test_filter_before_display_across_architectures_and_desktops(self):
        for arch in matrix.ALLOWED_ARCHITECTURES:
            for desktop in matrix.DESKTOPS:
                for ids, driver in [((), 'standard'), (('1db4',), 'nvidia-580'),
                                    (('2684',), 'nvidia-open'), (('2B85',), 'nvidia-open'),
                                    (('13c2', '2684'), 'nvidia-580')]:
                    with self.subTest(arch=arch, desktop=desktop, ids=ids):
                        result = self.selection(*ids, arch=arch, desktop=desktop)
                        self.assertEqual(result['recommended']['driver'], driver)
                        expected = ['fedora', 'alma10', 'alma9']
                        if driver == 'nvidia-580':
                            expected = ['fedora', 'alma9'] if arch == 'x86_64' else ['fedora']
                        self.assertEqual([r['platform'] for r in result['candidates']], expected)
                        self.assertTrue(all(r['driver'] == driver and r['environment'] == desktop
                                            and r['architecture'] == arch and not r['driver_qualified']
                                            for r in result['candidates']))

    def test_conflicting_mixed_generation_and_unknown_are_never_recommended(self):
        for ids in [('2b85', '1b80'), ('1b80', '2b85'), ('2684', 'ffff'), ('1180',),
                    ('2330',), ('2330:10de:ffff',)]:
            result = self.selection(*ids)
            self.assertIsNone(result['recommended'])
            self.assertTrue(result['manual_selection_required'])
            self.assertEqual({r['driver'] for r in result['candidates']}, {'standard'})

    def test_unknown_secondary_display_does_not_hide_nvidia_conflict(self):
        host = {'gpus': [{'vendor': '10de', 'device': '1b80'}, {'vendor': '10de', 'device': '2b85'},
                         {'vendor': '1a03', 'device': '2000'}], 'secure_boot': 'disabled'}
        warnings = []
        driver, manual, _ = hardware.gpu_driver(host, self.data, warnings)
        self.assertEqual(driver, 'standard')
        self.assertTrue(manual)
        self.assertIn('No NVIDIA driver supports all', ' '.join(warnings))

    def test_exact_subsystem_and_explanation(self):
        result = self.selection('2330:10de:16c0')
        self.assertEqual(result['recommended']['driver'], 'nvidia-open')
        self.assertIn('H100', ' '.join(result['recommended']['reasons']))

    def test_subsystem_can_identify_different_model_with_same_driver(self):
        for device, model in [('1e30', 'Quadro RTX 6000'), ('1e30:1028:129e', 'Quadro RTX 8000')]:
            result = self.selection(device)['recommended']
            self.assertEqual(result['driver'], 'nvidia-open')
            self.assertIn(model, ' '.join(result['reasons']))

    def test_explicit_missing_lane_requires_manual_fallback(self):
        result = self.selection('1b80', arch='aarch64', distribution='alma9')
        self.assertIsNone(result['recommended'])
        self.assertEqual([r['image'] for r in result['candidates']], ['alma9-kde'])
        self.assertIn('No nvidia-580', ' '.join(result['warnings']))

    def test_invalid_catalogue_never_silently_selects(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'compat.json'
            for invalid in ({}, {'2684': None}, {'2684:abcd': self.data['nvidia']['2684']},
                            {'1234': {'name': 'bad', 'drivers': ['standard']}}):
                path.write_text(json.dumps(dict(self.data, nvidia=invalid)))
                with self.assertRaises(ValueError):
                    hardware.catalogue(MATRIX, path)

    def test_generator_keeps_open_only_and_legacy_out_of_proprietary_lane(self):
        record = {'devid': '0x2B85', 'features': ['kernelopen'], 'name': 'NVIDIA Example'}
        legacy = dict(record, devid='0x1180', legacybranch='470.xx', features=[])
        chips = [legacy, record, dict(record, devid='0x1B80', features=[])]
        self.assertEqual(renderer.records(chips, 'nvidia-open'), {'2b85': 'Example'})
        self.assertEqual(renderer.records(chips, 'nvidia-580'), {'1b80': 'Example'})
        with self.assertRaises(ValueError):
            renderer.records([record, dict(record)], 'nvidia-open')
