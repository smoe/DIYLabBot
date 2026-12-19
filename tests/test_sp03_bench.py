"""Dry SP03 metrology. Every measurement in this module is a synthetic test input."""
import copy
import hashlib
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from xml.etree import ElementTree

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import sp03_bench as bench


def readings(variant='insulin_syringe'):
    data = bench.template(variant, 2)
    data['setup'].update(
        evidence='synthetic', run_id='Test', recorded_at='2026-01-03T08:30:00+01:00',
        fixture_id='Sim', operator='Tester', index_reference='Index',
        left_channel='L', right_channel='R', force_channel='F', calibration_reference='Fixture',
        probe_spacing_mm=50, left_zero_mm=5, right_zero_mm=-2,
        position_resolution_mm=.001, force_resolution_n=.01)
    for row in data['readings']:
        nominal = row['index_turn'] * data['plan']['nominal_mm_per_input_turn']
        left = nominal + .001*row['cycle']
        right = left + .010
        returning = row['approach'] == '-Y'
        row.update(left_mm=5 + left + (.004 if returning else 0),
                   right_mm=-2 + right + (.008 if returning else 0),
                   axial_load_n=-1.25 if returning else -1)
    return data


def encode(data):
    return json.dumps(data).encode()


class SP03BenchTests(unittest.TestCase):
    def test_both_plans_are_blank_and_bound_to_the_actual_screw_and_jaw_geometry(self):
        for variant in sorted(bench.model.VARIANTS):
            data = bench.template(variant, 3)
            plan = data['plan']
            case = bench.model.case_spec(bench.model.load(), variant)
            p = bench.model.parameters(case)
            self.assertEqual(plan['travel_limits_mm'], [0, p['workStroke']])
            self.assertEqual(plan['screw_axes_xz_mm'], [[-24, 32], [24, 32]])
            self.assertEqual(plan['targets_at_rest_mm'], [[-32, 67, 40.5], [32, 67, 40.5]])
            self.assertEqual(plan['slider_origin_mm'], [0, 62, 32])
            self.assertEqual(plan['index_turns'][-1], math.floor(p['workStroke'] / p['screwLead']))
            self.assertEqual(len(data['readings']), 25)
            self.assertTrue(all(v is None for v in data['setup'].values()))
            self.assertTrue(all(row[k] is None for row in data['readings'] for k in bench.READINGS))
            with self.assertRaises(ValueError):
                bench.analyze(encode(data))

    def test_bad_assembly_cannot_generate_a_plan(self):
        with patch.object(bench.model, 'assembly_checks', return_value={'passed': False}):
            with self.assertRaisesRegex(ValueError, 'assembly checks'):
                bench.template('insulin_syringe', 3)

    def test_paired_reversal_skew_repeatability_and_force_are_separate(self):
        for variant in bench.model.VARIANTS:
            raw = encode(readings(variant))
            result = bench.analyze(raw)
            self.assertEqual(result['raw_sha256'], hashlib.sha256(raw).hexdigest())
            self.assertEqual(result['setup']['evidence'], 'synthetic')
            self.assertFalse(result['mechanically_qualified'])
            self.assertFalse(result['hardware_control'])
            self.assertIsNone(result['acceptance_limits'])
            self.assertAlmostEqual(result['peak_abs_skew_um'], 14)
            self.assertAlmostEqual(result['peak_abs_center_reversal_um'], 6)
            self.assertAlmostEqual(result['observations'][1]['center_error_um'], 6)
            self.assertAlmostEqual(result['observations'][1]['slope_mrad'], 1000*math.atan2(.010, 50))
            self.assertEqual(len(result['reversal_minus_plus']), 6)
            for pair in result['reversal_minus_plus']:
                self.assertAlmostEqual(pair['load_difference_n'], -.25)
                self.assertAlmostEqual(pair['left_um'], 4)
                self.assertAlmostEqual(pair['right_um'], 8)
                self.assertAlmostEqual(pair['skew_um'], 4)
            self.assertEqual(len(result['repeatability']), 8)
            for group in result['repeatability']:
                self.assertAlmostEqual(group['center_error_um']['sample_sd'], math.sqrt(.5))
                self.assertAlmostEqual(group['center_error_um']['range'], 1)
                self.assertEqual(group['cycles'], 2)

    def test_equal_and_opposite_errors_cannot_cancel_out_in_skew(self):
        data = readings()
        for row in data['readings']:
            row['axial_load_n'] = 0
            nominal = row['index_turn'] * data['plan']['nominal_mm_per_input_turn']
            row.update(left_mm=5 + nominal + .03, right_mm=-2 + nominal - .03)
        result = bench.analyze(encode(data))
        self.assertAlmostEqual(result['observations'][2]['center_error_um'], 0)
        self.assertAlmostEqual(result['observations'][2]['skew_um'], -60)
        self.assertAlmostEqual(result['peak_abs_skew_um'], 60)
        self.assertFalse(result['nonzero_load_recorded'])

    def test_incomplete_ambiguous_stale_or_reordered_data_is_rejected(self):
        original = readings()
        for path, value in (
            (('setup', 'right_channel'), 'L'), (('setup', 'operator'), ''),
            (('setup', 'recorded_at'), '2026-01-03'), (('setup', 'probe_spacing_mm'), 0),
            (('setup', 'evidence'), 'verified'), (('setup', 'position_resolution_mm'), -1),
            (('plan', 'source_files_sha256', 'model/iints-pipette.shared.json'), '0'*64),
            (('plan', 'nominal_mm_per_input_turn'), .75), (('plan', 'variant'), 'iints_reservoir'),
            (('readings', 1, 'axial_load_n'), None), (('readings', 0, 'index_turn'), False),
            (('readings', 2, 'left_mm'), True), (('readings', 1, 'right_mm'), float('nan')),
            (('readings', 3, 'approach'), '-Y'), (('readings', 4, 'cycle'), 2),
            (('readings',), original['readings'][:-1]),
        ):
            with self.subTest(path=path):
                data = copy.deepcopy(original)
                target = data
                for field in path[:-1]:
                    target = target[field]
                target[path[-1]] = value
                with self.assertRaises(ValueError):
                    bench.analyze(encode(data))
        with self.assertRaises(ValueError):
            bench.template('insulin_syringe', 1)
        with self.assertRaisesRegex(ValueError, 'Duplicate'):
            bench.analyze(b'{"cycles":2,"cycles":3}')

    def test_cli_writes_new_files_only_preserving_input_bytes_and_rejecting_blanks(self):
        def run(*args, expected=0):
            proc = subprocess.run([sys.executable, '-B', bench.__file__, *args],
                                  cwd=ROOT, text=True, capture_output=True)
            self.assertEqual(proc.returncode, expected, proc.stderr)

        (ROOT / 'exports').mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=ROOT / 'exports') as tmp:
            file = Path(tmp) / 'sample.json'
            report = Path(tmp) / 'report.json'
            run('template', 'iints_reservoir', file, '--cycles', '2')
            picture = ElementTree.parse(file.with_suffix('.svg'))
            self.assertIn('iints_reservoir', ''.join(picture.getroot().itertext()))
            run('analyze', file, '--out', report, expected=2)
            self.assertFalse(report.exists())
            raw = encode(readings('iints_reservoir')) + b'\n'
            file.write_bytes(raw)
            run('analyze', file, '--out', report)
            self.assertEqual(json.loads(report.read_bytes()), bench.analyze(raw))
            run('analyze', file, '--out', file, expected=2)
            run('template', 'iints_reservoir', file, expected=2)
            self.assertEqual(file.read_bytes(), raw)
            with self.assertRaises(ValueError):
                bench.export_path(ROOT / 'model/report.json')


if __name__ == '__main__':
    unittest.main()
