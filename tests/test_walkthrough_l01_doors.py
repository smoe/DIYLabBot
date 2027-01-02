"""Door windows for the L01 protocol, with no local renderer or CAD required."""
import copy
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import robot_spec as robot
from walkthrough_l01_doors import door_intervals


class FleetDoorTests(unittest.TestCase):
    def setUp(self):
        self.name = 'Lab3003.IslandLeft.Door1'
        self.payload = {
            'tr01_lap': {'minimum_clearance_mm': 15, 'fixture_states': {self.name: 'closed'}},
            'objects': [{
                'id': self.name, 'reference_state': 'closed', 'states': {'closed': 0, 'open': 90},
                'moving_body_ids': ['leaf', 'handle'],
                'joint': {'type': 'revolute', 'id': 'Door1', 'origin_mm': [1000, 0, 0],
                          'axis': [0, 0, 1], 'limits_deg': [0, 90]},
            }],
            'scenes': {'building': {'groups': [
                {'id': 'leaf', 'bounds_mm': {'min': [1000, 0, 0], 'max': [1010, 10, 100]}},
                {'id': 'handle', 'bounds_mm': {'min': [1000, 100, 50], 'max': [1005, 105, 70]}},
            ]}},
        }
        near = {'min': [870, -20, 0], 'max': [880, 20, 120]}
        far = {'min': [-30, -30, 0], 'max': [30, 30, 100]}
        points = [[i, [0, 0, 0], [0, 0, 0], [0, 0, 0]] for i in range(7)]
        self.program = {
            'duration_s': 6, 'clearance_summary': {'required_mm': 15},
            'traffic': {'radius_mm': 30, 'duration_s': 6, 'person_full_envelope': far,
                        'trajectories': [{'points': points}]},
            'jobs': [{'station': 'QC', 'direction': 'load', 'start_s': 1, 'end_s': 2, 'box': near}],
            'workspace_jobs': {'QC:load': {'box': near, 'arm': far, 'vehicle': far}},
        }
        self.room = robot.identity()
        self.island = robot.identity()

    def windows(self):
        return door_intervals(self.payload, self.program, self.room, self.island)[self.name]

    def test_handle_and_workcell_must_be_compared_in_the_same_world_frame(self):
        before = copy.deepcopy(self.payload)
        self.assertEqual(self.windows(), [[1, 2]])
        self.island[0][3] = 100
        self.assertEqual(self.windows(), [])
        self.room[0][3] = 100
        self.assertEqual(self.windows(), [[1, 2]])
        self.assertEqual(self.payload, before)

    def test_pva_excursion_between_equal_knots_and_merging_across_all_cars_and_jobs(self):
        vehicles = self.program['traffic']['trajectories']
        vehicles.extend(copy.deepcopy(vehicles[0]) for _ in range(2))
        vehicles[1]['points'][3][3][0] = 50000
        self.assertEqual(self.windows(), [[1, 4]])
        vehicles[2]['points'][6][3][0] = 50000
        self.assertEqual(self.windows(), [[1, 4], [5, 6]])
        vehicles[2]['points'].pop()
        with self.assertRaisesRegex(ValueError, 'parked times'):
            self.windows()

    def test_person_or_parked_arm_can_block_even_outside_the_job(self):
        near = self.program['jobs'][0]['box']
        self.program['workspace_jobs']['QC:load']['arm'] = near
        self.assertEqual(self.windows(), [[0, 6]])
        self.program['workspace_jobs']['QC:load']['arm'] = self.program['traffic']['person_full_envelope']
        self.program['traffic']['person_full_envelope'] = near
        self.assertEqual(self.windows(), [[0, 6]])

    def test_only_the_island_moves_with_the_extra_translation(self):
        self.island[0][3] = 100
        self.assertEqual(self.windows(), [])
        for name, extra in [('OG3.D3_003A.Door', {'mechanism': 'room_door'}),
                            ('Lab3003.Freezer01.OuterDoor', {'asset': 'freezer_minus20'})]:
            self.name = name
            self.payload['objects'][0].update(id=name, **extra)
            self.payload['objects'][0]['joint'].pop('id', None)
            self.payload['tr01_lap']['fixture_states'] = {name: 'closed'}
            self.assertEqual(self.windows(), [[1, 2]])
