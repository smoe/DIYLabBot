"""Bounded live service checks without rebuilding CAD or running the full seed."""
import copy
import importlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
live = importlib.import_module('run_building_fleet_patrol')


class PatrolServiceTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.source = {'missions': {'targets': [
            {'level': 'EG', 'area': 'A'}, {'level': 'OG3', 'area': 'B'}]}}
        self.app = live.Application(self.source, {}, Path(self.directory.name), lambda progress: None)
        self.addCleanup(self.app.journal.close)
        self.job = {'request_id': 'process-1', 'pickup': {'level': 'EG', 'area': 'A'},
                    'delivery': {'level': 'OG3', 'area': 'B'}}

    def test_profile_pins_current_fleet_and_keeps_qualification_open(self):
        value = live.load_profile()
        self.assertFalse(value['qualification']['loads_implemented'])
        self.assertFalse(value['qualification']['native_full_program_verified'])
        self.assertEqual(value['patrol']['termination'], 'explicit_stop')
        self.assertEqual(value['patrol']['corner_timing'], 'variable_progress')
        self.assertEqual(value['ground_depot_passing_opening'], 'D0_013')
        self.assertEqual(value['booked_landing_observers'], ['BF02'])
        self.assertEqual(value['patrol']['traffic_policy'], 'local_sight')
        legacy = copy.deepcopy(value)
        del legacy['ground_depot_passing_opening']
        del legacy['ground_depot_approaches']
        del legacy['booked_landing_observers']
        del legacy['bay_departure_lane']
        del legacy['ground_room_circulation']
        del legacy['patrol']['traffic_policy']
        del legacy['patrol']['corner_timing']
        with patch.object(live.model, 'read_json', return_value=legacy):
            self.assertEqual(live.load_profile(), legacy)

    def test_profile_rejects_stale_pin_or_unsupported_policy(self):
        value = live.load_profile()
        for mutation in ('source', 'policy', 'corner_timing', 'traffic_policy', 'ground_depot_passing_opening'):
            changed = copy.deepcopy(value)
            if mutation == 'source':
                changed['sources']['fleet']['sha256'] = '0' * 64
            elif mutation == 'ground_depot_passing_opening':
                changed[mutation] = '*'
            elif mutation == 'policy':
                changed['recruitment']['diversion'] = 'teleport'
            else:
                changed['patrol'][mutation] = 'unknown'
            with patch.object(live.model, 'read_json', return_value=changed):
                with self.assertRaises(ValueError):
                    live.load_profile()

    def test_booked_landing_observation_requires_explicit_active_vehicle_ids(self):
        profile = live.load_profile()
        for invalid in ('all', ['BF07'], ['BF00'], ['BF02', 'BF02'], [None]):
            with self.subTest(invalid=invalid), patch.object(live.model, 'read_json',
                    return_value={**profile, 'booked_landing_observers': invalid}):
                with self.assertRaises(ValueError):
                    live.load_profile()

    def test_departure_approach_binds_only_a_source_slot_at_the_selected_door(self):
        from building_fleet_sight_roads import depot_approach_policy
        profile = live.load_profile()
        depot = live.model.load()['depot']
        selected = profile['ground_depot_approaches']
        self.assertEqual(depot_approach_policy(profile, depot),
                         {'opening': 'D0_013', 'depot_area': 'R0_013', 'inner_approach_slot': 6,
                          'outer_circulation_area': 'C0_South'})
        for invalid in (None, {}, {'depot_area': 'R0_013'}, {**selected, 'depot_area': 'R0_001'}, {**selected, 'opening': 'D0_999'},
                        {**selected, 'outer_approach_slot': 17},
                        *({**selected, 'outer_circulation_area': val} for val in (None, True, 'R0_013', 'C1_East', '*')),
                        *({**selected, 'inner_approach_slot': slot} for slot in (True, -1, 6., depot['slots']))):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                depot_approach_policy({**profile, 'ground_depot_approaches': invalid}, depot)
        with self.assertRaises(ValueError):
            depot_approach_policy({**profile, 'vehicle_count': 20}, depot)
        del profile['ground_depot_passing_opening']
        with self.assertRaises(ValueError):
            depot_approach_policy(profile, depot)
        profile['ground_depot_passing_opening'] = 'D0_013'
        del profile['patrol']['traffic_policy']
        with self.assertRaises(ValueError):
            depot_approach_policy(profile, depot)

    def test_duplicate_request_does_not_enqueue_twice(self):
        first = self.app.request(self.job)
        self.assertEqual(first, self.app.request(self.job))
        self.assertEqual(self.app.commands.qsize(), 1)
        changed = copy.deepcopy(self.job)
        changed['delivery'] = changed['pickup']
        with self.assertRaises(ValueError):
            self.app.request(changed)

    def test_unknown_or_excluded_destination_never_enters_engine(self):
        for bad in ({'level': 'KG', 'area': 'K0_013'}, {'level': 'OG3', 'area': 'R3_028'}):
            with self.assertRaises(ValueError):
                self.app.request({**self.job, 'pickup': bad})
        self.assertTrue(self.app.commands.empty())

    def test_pause_is_immediate_even_while_engine_is_preparing(self):
        self.app.control('pause')
        self.assertTrue(self.app.snapshot()['paused'])
        self.app.control('resume')
        self.assertFalse(self.app.snapshot()['paused'])

    def test_snapshot_is_detached_from_engine_state(self):
        self.app.state['states'] = [{'id': 'BF01'}]
        returned = self.app.snapshot()
        returned['states'][0]['id'] = 'different'
        self.assertEqual(self.app.snapshot()['states'][0]['id'], 'BF01')

    def test_route_preparation_keeps_last_executed_scene_available(self):
        self.app.state = {'format': 'solidcraftbot.building-fleet-live-snapshot/1',
                          'status': 'ready', 'states': [{'id': 'BF01'}], 'model_time_s': .15}
        self.app.progress({'phase': 'own_drive_prepare', 'model_time_s': .15})
        snapshot = self.app.snapshot()
        self.assertEqual(snapshot['status'], 'ready')
        self.assertEqual(snapshot['states'], [{'id': 'BF01'}])
        self.assertEqual(snapshot['model_time_s'], .15)

    def test_fault_stops_worker_and_remains_visible(self):
        def fail(progress):
            raise ValueError('floor support failed')
        self.app.factory = fail
        self.app.run()
        self.assertEqual(self.app.snapshot()['status'], 'error')
        self.assertIn('floor support failed', self.app.snapshot()['error'])
        with self.assertRaises(ValueError):
            self.app.request(self.job)
        rows = [json.loads(line) for line in (Path(self.directory.name) / 'commands.jsonl').read_text().splitlines()]
        self.assertEqual(rows[-1]['event'], 'engine_error')


if __name__ == '__main__':
    unittest.main()
