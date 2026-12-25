"""Checks for portable split undergrip placement and static support geometry."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))

from lt01_asymmetric_rack import SOURCE, compile_concept


class SplitUndergripTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = compile_concept()

    def test_support_projections_cover_full_one_sided_and_corner_loads(self):
        support = self.report['support']
        self.assertEqual(self.report['rack']['slot_ids'], [f'Slot{i:02d}' for i in range(1, 13)])
        self.assertEqual(support['pad_centres_x_mm'], [-36, 36])
        self.assertEqual(support['pad_length_mm'], 20)
        self.assertEqual(len(support['closed_contact_rectangles_xy_mm']), 4)
        self.assertEqual(support['legacy_support_hull_xy_mm'], {'min': [-20, -47], 'max': [20, 47]})
        self.assertEqual(support['split_support_hull_xy_mm'], {'min': [-46, -47], 'max': [46, 47]})
        cases = support['occupancy_cases']
        self.assertGreater(cases['column_2']['legacy_slot_margin_mm'], 0)
        for key in ('full', 'perimeter', 'row_1', 'row_3', 'column_1', 'column_4', 'Slot01_corner',
                    'Slot04_corner', 'Slot09_corner', 'Slot12_corner'):
            with self.subTest(case=key):
                self.assertEqual(cases[key]['legacy_slot_margin_mm'], -16)
                self.assertEqual(cases[key]['split_slot_margin_mm'], 10)
        self.assertIsNone(support['empty_assembly_com_xy_mm'])
        self.assertFalse(support['physical_static_load_verified'])

    def test_checked_seated_sweep_retains_existing_nest_pins_and_clearances(self):
        clearance = self.report['clearance']
        self.assertTrue(clearance['parked_jaw_sweep_passed'])
        self.assertEqual(clearance['known_open_lip_clearance_per_side_mm'], 7)
        self.assertEqual(clearance['known_lip_to_dock_plane_clearance_mm'], 3)
        self.assertEqual(clearance['known_support_overlap_per_side_mm'], 5)
        self.assertEqual(clearance['vehicle_cassette_interface'], 'TR01-C140x104-v1')
        self.assertTrue(clearance['cover_must_be_removed'])
        self.assertIn('Foot0', clearance['carrier_and_sample_checked_bodies'])
        self.assertIn('Slot12.TubeEnvelope', clearance['carrier_and_sample_checked_bodies'])
        for body in ('LT01ReceiverBase', 'LT01Locator3', 'B1_Key0', 'B1_Key1', 'B2_Tube24'):
            self.assertIn(body, clearance['uncovered_vehicle_checked_bodies'])

    def test_geometry_exports_split_jaw_and_retains_open_requirements(self):
        geometry = self.report['geometry']
        for configuration in ('gripper_open_parts', 'gripper_closed_parts'):
            parts = {part['id']: part for part in geometry[configuration]}
            self.assertEqual(set(parts), {'Mount', 'ActuatorEnvelope', 'LeftSplitJaw', 'RightSplitJaw'})
            for part in (parts['LeftSplitJaw'], parts['RightSplitJaw']):
                self.assertEqual(part['shape']['kind'], 'box')
                self.assertEqual(len(part['additions']), 4)
                self.assertTrue(all(addition['kind'] == 'box' for addition in part['additions']))
        self.assertTrue({'positive_upper_capture', 'positive_longitudinal_capture', 'rack_to_carrier_lock',
                         'tube_retention'} <= set(self.report['requirements_open']))
        qualification = self.report['qualification']
        self.assertIsNone(qualification['load_capacity_kg'])
        for field in ('masses_measured', 'contact_forces_verified', 'retention_verified',
                      'motion_verified', 'hardware_verified'):
            self.assertFalse(qualification[field])

    def test_source_pins_reject_rebinding(self):
        profile = json.loads(SOURCE.read_bytes())
        profile['sources']['handling']['source_sha256'] = '0'*64
        with tempfile.TemporaryDirectory() as directory:
            altered = Path(directory) / 'profile.json'
            altered.write_text(json.dumps(profile), encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'Pinned assembly source'):
                compile_concept(altered)


if __name__ == '__main__':
    unittest.main()
