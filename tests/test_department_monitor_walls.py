"""Source-bound placement checks for the department display overlay."""
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

from department_monitor_walls import SOURCE, compile_walls


class DepartmentMonitorWallTests(unittest.TestCase):
    def setUp(self):
        self.profile = json.loads(SOURCE.read_bytes())
        self.definition = json.loads((ROOT / 'model/work-order-pilot.json').read_bytes())

    def compile_profile(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / 'profile.json'
            source.write_text(json.dumps(self.profile), encoding='utf-8')
            return compile_walls(self.definition, source=source)

    def test_iegt_display_faces_lab_frontage_from_solid_corridor_wall(self):
        wall, = compile_walls(self.definition)
        self.assertEqual((wall['department_id'], wall['level_id'], wall['area_id'], wall['wall_id']),
                         ('IEGT', 'OG3', 'C3_019', 'W057'))
        self.assertEqual(wall['wall_body_id'], 'OG3__Wall_W057')
        placement = wall['placement']
        self.assertEqual((placement['opposite_room_id'], placement['opposite_wall_id']),
                         ('R3_003', 'W036'))
        self.assertEqual(placement['opposite_door_ids'], ['D3_003A', 'D3_003B'])
        self.assertAlmostEqual(placement['wall_length_mm'], 3091.891892, places=5)
        self.assertGreater(placement['wall_end_margin_mm'], 150)
        self.assertGreater(placement['opposing_door_clearance_mm'], 650)
        self.assertEqual(placement['monitor_protrusion_mm'], 54)
        self.assertEqual([m['role'] for m in wall['monitors']], ['orders', 'new_order', 'routines'])
        self.assertEqual(len({m['screen_body_id'] for m in wall['monitors']}), 3)
        for monitor in wall['monitors']:
            self.assertEqual(len(monitor['case_vertices_mm']), 8)
            frame = monitor['screen_frame']
            self.assertEqual(frame['normal'], [0, -1, 0])
            self.assertEqual((frame['width_mm'], frame['height_mm']), (508, 298))
            self.assertLess(frame['origin_mm'][1], monitor['case_bounds_mm']['min'][1])
            self.assertLess(monitor['case_bounds_mm']['max'][1], wall['wall_face_mm'][1])
        self.assertLess(wall['viewpoint']['eye_mm'][1], wall['viewpoint']['target_mm'][1])

    def test_reject_open_atrium_edge_and_wall_with_doors(self):
        for anchor in ('W048', 'W068', 'W036'):
            with self.subTest(anchor=anchor):
                self.profile['mountings'][0]['wall_id'] = anchor
                with self.assertRaisesRegex(ValueError, 'solid unbroken'):
                    self.compile_profile()

    def test_reject_unassigned_or_duplicate_mounting(self):
        mount = self.profile['mountings'][0]
        self.profile['mountings'].append({**mount, 'department_id': 'Other'})
        with self.assertRaisesRegex(ValueError, 'assigned department'):
            self.compile_profile()
        self.profile['mountings'][-1] = copy.deepcopy(mount)
        with self.assertRaisesRegex(ValueError, 'only one mounting'):
            self.compile_profile()

    def test_reject_array_that_overruns_wall_end_or_faces_wrong_room(self):
        mount = self.profile['mountings'][0]
        mount['fraction'] = .1
        with self.assertRaisesRegex(ValueError, 'wall-end margin'):
            self.compile_profile()
        mount['fraction'] = .33
        mount['opposite_room_id'] = 'R3_002'
        with self.assertRaisesRegex(ValueError, 'opposite room frontage'):
            self.compile_profile()

    def test_composition_adds_a_second_department_on_a_distinct_source_wall(self):
        other = next(row for row in self.definition['departments'] if row['id'] == 'Other')
        other.update(status='confirmed', location={'site_id': 'BMFZ', 'area': '2. OG'})
        self.profile['mountings'].append({**self.profile['mountings'][0],
                                          'department_id': 'Other', 'level_id': 'OG2',
                                          'opposite_room_id': None})
        result = self.compile_profile()
        self.assertEqual([wall['department_id'] for wall in result], ['IEGT', 'Other'])
        self.assertEqual([wall['wall_body_id'] for wall in result], ['OG3__Wall_W057', 'OG2__Wall_W057'])
        self.assertEqual(len({monitor['id'] for wall in result for monitor in wall['monitors']}), 6)


if __name__ == '__main__':
    unittest.main()
