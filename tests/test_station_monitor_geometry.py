"""Model and geometry checks for the source-bound station monitor."""
import copy
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import building_stack as stack
from station_monitor_geometry import _cycle_clearance, compile_monitors, registry


def bounds(lower, upper):
    return {'min': lower, 'max': upper}


def group(id_, lower, upper):
    return {'id': id_, 'bounds_mm': bounds(lower, upper)}


class StationMonitorGeometryTests(unittest.TestCase):
    def setUp(self):
        stack_source = json.loads(stack.SOURCE.read_bytes())
        floorplan = stack_source['sources']['floorplan']
        x0, y0, z0 = 13288.378378378378, 7461.351351351352, 12750.
        self.payload = {'scene_sources': {'building': {'source': 'model/building-stack.shared.json'}},
                        'source_files_sha256': {floorplan['source']: floorplan['source_sha256']},
                        'laboratories': [{
                            'id': 'Lab3003', 'level_id': 'OG3', 'area': 'R3_003',
                            'transform': [[-1, 0, 0, x0], [0, -1, 0, y0], [0, 0, 1, z0], [0, 0, 0, 1]],
                            'evaluated_parameters_mm': {'room_height': 2800},
                            'interior_polygon_mm': [[6868, 1600], [x0, 300], [x0, y0], [6868, y0]],
                            'device_instances': [
                                {'id': name, 'world_pose': [[1, 0, 0, x0-470], [0, 1, 0, y0-5210],
                                                            [0, 0, 1, z0+900], [0, 0, 0, 1]]}
                                for name in ('CF01', 'ArmC')
                            ],
                        }],
                        'scenes': {'building': {'groups': [
                            group('OG3__Wall_W070', [x0, 178, z0], [x0+180, 7551, z0+4000]),
                            group('Lab3003_LeftUpperStorage', [x0-320, 1871, z0+1550], [x0, 4661, z0+2150]),
                        ]}}}

    def test_device_local_anchor_and_static_room_evidence(self):
        mounted, = compile_monitors(self.payload)
        self.assertEqual((mounted['station_id'], mounted['level_id'], mounted['wall_body_id']),
                         ('CF01', 'OG3', 'OG3__Wall_W070'))
        self.assertEqual(mounted['devices'], ['CF01', 'ArmC'])
        self.assertEqual(mounted['wall_face_mm'][2], 14970)
        monitor, = mounted['monitors']
        self.assertEqual(monitor['screen_frame']['normal'], [-1, 0, 0])
        self.assertEqual(monitor['screen_frame']['width_mm'], 508)
        self.assertEqual(mounted['placement']['screen_front_depth_from_wall_mm'], 54)
        self.assertFalse(mounted['placement']['cf01_cycle_bound'])
        self.assertFalse(mounted['placement']['hardware_qualified'])

    def test_missing_pins_or_blocked_placement_is_rejected(self):
        changed = copy.deepcopy(self.payload)
        changed['source_files_sha256'].clear()
        with self.assertRaisesRegex(ValueError, 'exact scene floorplan'):
            compile_monitors(changed)
        group_rows = self.payload['scenes']['building']['groups']
        group_rows.append(group('Occluder', [12000, 2200, 14420], [12100, 2300, 14900]))
        with self.assertRaisesRegex(ValueError, 'viewpoint is obstructed'):
            compile_monitors(self.payload)
        group_rows[-1] = group('NearbyFixture', [13235, 2230, 15000], [13240, 2270, 15100])
        with self.assertRaisesRegex(ValueError, 'overlaps exported body'):
            compile_monitors(self.payload)

    def test_all_rotation_bound_rejects_high_reach(self):
        joints = [{'origin_mm': [0, 0, 3*i], 'body_ids': [str(i)]} for i in range(6)]
        groups = {str(i): bounds([0, 0, 3*i], [0, 0, 3*i+2]) for i in range(6)}
        groups['Tool'] = bounds([0, 0, 15], [0, 0, 18])
        groups['Lid'] = bounds([0, 0, 0], [3, 5, 0])
        arm = {'joints': joints, 'tool': {'reference_gap_mm': 4, 'bodies': [{'id': 'Tool', 'gap_axis': [0, .5, 0]}]},
               'samples': [{'jaw_points': [
                   {'time_s': 0, 'positions_mm': [4], 'velocities_mm_s': [0], 'accelerations_mm_s2': [0]},
                   {'time_s': 1, 'positions_mm': [5], 'velocities_mm_s': [0], 'accelerations_mm_s2': [0]}]}],
               'program_sha256': 'x', 'native_report_sha256': 'y'}
        cycle = {'arm_motion_checked': True, 'arm_motion': arm,
                 'joints': {'lid': {'axis': [0, 1, 0], 'origin_mm': [0, 0, 0], 'body_ids': ['Lid']}}}
        proof = _cycle_clearance(cycle, groups, 40)
        self.assertEqual(proof['lid_all_angle_upper_z_mm'], 3)
        self.assertGreater(proof['arm_all_joint_upper_z_mm'], 18)
        self.assertGreater(proof['minimum_vertical_clearance_mm'], 0)
        with self.assertRaisesRegex(ValueError, 'conservative CF01 lid or ArmC reach'):
            _cycle_clearance(cycle, groups, 19)

    def test_planned_pipetting_stations_have_separate_roles_and_no_display_yet(self):
        data = registry()
        self.assertEqual([row['id'] for row in data['mountings']], ['CF01'])
        pending = {row['id']: row for row in data['pending']}
        self.assertEqual(pending['DNAAnalytics']['devices'], ['NanoDrop01', 'Qubit01'])
        self.assertEqual(pending['TapeStation']['devices'], ['TS01'])
        self.assertIsNone(pending['PS01']['laboratory_id'])
        self.assertEqual({row['id']: row['execution_mode'] for row in pending.values()
                          if row.get('routine_kind') == 'pipetting'}, {'PS01': 'robot', 'PipettingManual01': 'manual'})
        self.assertEqual(pending['PipettingManual01']['laboratory_id'], 'Lab3003')
        self.assertEqual(pending['PipettingManual01']['handover_candidate_id'], 'RackManual')
        self.assertTrue(all(entry['placement'] == 'pending' for entry in pending.values()))


if __name__ == '__main__':
    unittest.main()
