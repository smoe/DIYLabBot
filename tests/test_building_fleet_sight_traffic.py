"""Live sight driving on shared ground with separate physical lift admission."""
import gzip
import json
import math
from pathlib import Path
from types import SimpleNamespace
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import building_fleet_model as model
from building_fleet_control import Controller
from building_fleet_motion import Path as Route
from building_fleet_patrol import PatrolWorldRunner
from building_fleet_runner import ResourceGate, WorldRunner
from building_fleet_services import ResourceServices
from building_fleet_sim import SensorWorld
from run_building_fleet_patrol import load_profile
import tr01_floor_motion as floor
from test_building_fleet_active_count import prepared_map


class SightTrafficTests(unittest.TestCase):
    def test_two_visible_vehicles_move_without_booking_the_shared_region(self):
        source = model.load()
        resources = ResourceServices({'shared': 'room'})
        engine = SimpleNamespace(sight_driving=True, resources=resources)
        scanner = SensorWorld(model.resolved_sensor(source), {'EG': []})
        cars, gates = {}, {}
        for vehicle, y in [('A', 0), ('B', 10000)]:
            route = Route([[0, y], [6000, y]])
            cars[vehicle] = Controller(route, source)
            # Even prepared routes from the static catalogue share the same
            # region from start to finish. This is no live occupancy claim.
            gates[vehicle] = ResourceGate(engine, vehicle, cars[vehicle], 'EG',
                prepared_spans=[{'resource': 'shared', 'start_progress_mm': 0,
                                 'end_progress_mm': route.length}])
        last = {}
        for tick in range(20):
            now = tick * .05
            truth = {vehicle: {'level': 'EG', 'z_mm': 0., 'aboard': False, 'pose_mm': driver.pose(),
                               'radius_mm': math.hypot(256., 206.), 'footprint_mm': [512., 412.]}
                     for vehicle, driver in cars.items()}
            if tick % 2 == 0:
                next_scans = {vehicle: scanner.scan(vehicle, truth, now, {'doors_open': False})
                              for vehicle in cars}
                self.assertTrue(all(scan['returns_local_mm'] for scan in next_scans.values()))
            else:
                last = next_scans
            for vehicle, driver in cars.items():
                driver.decide(now, last.get(vehicle), grant_permits=gates[vehicle].permit(now))
                driver.advance(now, round(now + .05, 3))
        self.assertTrue(all(car.y > 0 and car.v > 0 for car in cars.values()))
        self.assertEqual((resources.holds, resources.requests, resources.events), ({}, {}, []))

    def test_home_departures_need_no_shared_grant_but_still_need_own_camera(self):
        world = PatrolWorldRunner.__new__(PatrolWorldRunner)
        world.sight_driving = True
        world.profile = {'patrol': {'startup': 'own_received_camera_frame'}}
        world._startup_seen_frames = {'A'}
        world._camera_frames = {}
        world.planner = SimpleNamespace(states={key: {'queue': [{'mission_id': key}], 'completed': set()}
                                                for key in ('A', 'B')})
        world.vehicles = {key: {'driver': None, 'aboard': False, 'mission_pending': False}
                          for key in ('A', 'B')}
        with patch.object(WorldRunner, 'idle_action', autospec=True) as dispatch:
            world.idle_action('A')
            world.idle_action('B')
            dispatch.assert_called_once_with(world, 'A')
            self.assertEqual(world.vehicles['B']['hold_condition'], 'first_actual_own_perception_delivery')
            world._startup_seen_frames.add('B')
            world.idle_action('B')
            dispatch.assert_called_with(world, 'B')

    def test_free_ground_does_not_open_an_ungranted_or_closed_lift_port(self):
        world = PatrolWorldRunner.__new__(PatrolWorldRunner)
        world.sight_driving = True
        grant = {}
        world.lift = SimpleNamespace(own_grant=lambda vehicle: grant)
        port = {'id': 'port', 'level_id': 'EG', 'active': True,
                'door_object_ids': ['cabin_door', 'landing_door'], 'z_mm': 0.}
        doors = [{'id': door, 'states': {'open': 100.}} for door in port['door_object_ids']]
        mesh = SimpleNamespace(manifest={'elevator': {'object_id': 'cabin', 'ports': [port]}, 'objects': doors})
        world.nav = SimpleNamespace(mesh=mesh)
        values = {'cabin': 0., 'cabin_door': 100., 'landing_door': 99.}
        world.lift_values = lambda: values
        driver = SimpleNamespace()
        gate = ResourceGate(world, 'A', driver, 'EG')
        row = {'gate': gate, 'aboard': False, 'action': {'port_id': 'port', 'lift_phase': {'kind': 'boarding'}}}
        world.vehicles = {'A': row}
        self.assertFalse(world.movement_permitted('A', 0.))
        grant['boarding_ready'] = True
        with self.assertRaisesRegex(ValueError, 'fully open'):
            world.movement_permitted('A', 0.)
        values['landing_door'] = 100.
        self.assertTrue(world.movement_permitted('A', 0.))
        row.update(aboard=True, action={'port_id': 'port', 'lift_phase': {'kind': 'alighting'}})
        self.assertFalse(world.movement_permitted('A', 0.))
        grant['exit_ready'] = True
        values['cabin'] = 4000.
        with self.assertRaisesRegex(ValueError, 'port level'):
            world.movement_permitted('A', 0.)

    def test_competing_floor_trips_share_ground_but_the_destination_bay_stays_fenced(self):
        world = PatrolWorldRunner.__new__(PatrolWorldRunner)
        world.sight_driving = True
        bays = {level: [[0., 0., 0.]] for level in ('EG', 'OG1', 'OG2')}
        world.resources = ResourceServices({}, bays)
        world.lift = SimpleNamespace(own_grant=lambda vehicle: {'status': 'none'})
        bay_polygon = [[-300., -250.], [300., -250.], [300., 250.], [-300., 250.]]
        world.nav = SimpleNamespace(waiting_bay_polygons={'OG2': [bay_polygon]}, reserve=85.,
                                    level_z={'OG2': 8000.}, radius=330.,
                                    envelope={'length_mm': 512., 'width_mm': 412.})
        world.planner = SimpleNamespace(on_event=lambda *args: None)
        world.now = 0.
        first = world.resources.book_mission('A', 'first', 'EG', 'OG2', world.now)
        self.assertIsNotNone(first)
        self.assertIsNone(world.resources.book_mission('B', 'second', 'OG1', 'OG2', world.now))
        self.assertEqual(world.resources.own_waiting_grants('B')['start'], {'status': 'none'})
        ground_gate = ResourceGate(world, 'B', SimpleNamespace(), 'OG1')
        self.assertTrue(ground_gate.permit(world.now))
        # On observed arrival the same exclusive bay becomes A's current bay.
        # An elapsed time or a progress marker alone cannot release it.
        with self.assertRaisesRegex(ValueError, 'observed cabin parking'):
            world.resources.release_waiting_place('A', .5)
        world.resources.mark_mission_boarded('A', 'first', 1.)
        world.resources.release_waiting_place('A', 1.)
        world.resources.promote_destination_waiting_place('A', 'OG2', 2.)
        row = {'driver': SimpleNamespace(y=1000.), 'level': 'OG2', 'z_mm': 8000.,
               'aboard': False, 'leg_id': 'leave-bay', 'pose_mm_rad': [640., 0., 0.]}
        world.vehicles = {'A': row}
        marker = {'event': 'waiting_place_released', 'progress_mm': 1000.,
                  'details': {'level': 'OG2', 'slot': 0}}
        world.now = 3.
        row['markers'] = [marker]
        with self.assertRaisesRegex(RuntimeError, 'footprint has not cleared'):
            world.process_markers('A')
        self.assertFalse(world.resources.can_book_mission('B', 'OG1', 'OG2'))
        self.assertTrue(ground_gate.permit(world.now))
        row['pose_mm_rad'][0] += 1.  # 85 mm between A's rear face and the bay.
        row['markers'] = [marker]
        world.process_markers('A')
        self.assertEqual(row['waiting_bay_release']['grant']['booking_id'], first['booking_id'])
        self.assertIsNotNone(world.resources.book_mission('B', 'second', 'OG1', 'OG2', world.now))
        self.assertEqual(world.resources.holds, {})

    def test_sight_rejects_exclusive_depot_optimization_and_archived_program_claim(self):
        world = PatrolWorldRunner.__new__(PatrolWorldRunner)
        world.sight_driving = True
        world.depot_maps = {}
        world.resources = ResourceServices({'shared': 'room'})
        world.check_depot_invariant()
        world.resources.request('A', 'shared', 0.)
        with self.assertRaisesRegex(RuntimeError, 'exclusive passage grants'):
            world.check_depot_invariant()
        with self.assertRaisesRegex(ValueError, 'exclusive passage evidence'):
            world.program(complete=False)
        with self.assertRaisesRegex(ValueError, 'departure tickets'):
            world.enable_private_departures()

    def test_raw_sight_prefixes_match_actual_motion_through_a_sensor_dropout(self):
        source = model.load()
        prepared = prepared_map(source)
        prepared['nav'].portals = {'EG': []}
        profile = load_profile()
        del profile['ground_depot_approaches']  # This straight scan fixture has no depot door.
        output = tempfile.TemporaryDirectory(dir=model.ROOT)
        self.addCleanup(output.cleanup)
        world = PatrolWorldRunner(source, prepared['nav'], prepared['graph'], prepared['catalog'],
            prepared['planner'], profile, geometry_checker=prepared['geometry_checks'],
            output_dir=output.name, scan_geometry=({'EG': []}, {(): [], ('inward',): []},
            {('EG', ()): [], ('EG', ('inward',)): []}), zone_regions={'EG': []})
        self.addCleanup(world.evidence.close)
        # Exercise one outward route on the scan fixture. All actual scans,
        # radio delays, control decisions, interval audits and raw clocks run.
        world.idle_action = lambda vehicle: None
        identity = max(world.vehicles, key=lambda vehicle: world.vehicles[vehicle]['pose_mm_rad'][0])
        row = world.vehicles[identity]
        row['mission_pending'] = True
        x, y, _ = row['pose_mm_rad']
        world.start_drive(identity, {'level': 'EG', 'points_mm': [[x, y], [x+2400, y]],
            'corner_trim_mm': 50, 'zone_segments': [], 'reverse': False, 'markers': [],
            'terminal': {'kind': 'home'}, 'prefetch_level': 'EG'})
        driver = row['driver']
        actual = {}
        for tick in range(45):
            if tick == 20:
                self.assertGreater(driver.v, 0.)
                world.capture_scans = lambda *args: None
            world.step()
            state = next(state for state in world._states() if state['id'] == identity)
            actual[world.now] = (driver.y, driver.v, driver.a, state.get('executed_step_stop'))
        self.assertEqual((driver.mode, driver.v, driver.a), ('waiting', 0., 0.))
        self.assertEqual(driver.reason, 'scan_missing_or_stale')
        self.assertFalse(world.resources.holds)
        self.assertGreater(world.now-row['last_camera_capture_s'], 1.)
        # The dashboard keeps the original frame. Missing localization on
        # a genuinely new capture still fails the evidence integrity check.
        world.latest_scans[identity] = {'captured_s': world.now-.001, 'returns_local_mm': []}
        with self.assertRaisesRegex(RuntimeError, 'Original own capture localization missing'):
            WorldRunner.observe(world, 0, capture_due=False, perception_due=True)

        proof = world.evidence.close()
        self.assertEqual(proof['format'], 'solidcraftbot.building-fleet-sight-own-input-evidence/1')
        with gzip.open(world.evidence.path, 'rt') as stream:
            records = list(map(json.loads, stream))
        clocks = {r['id']: floor.motion.Curve(r['points']) for r in records if r['kind'] == 'stop_clock'}
        scans = {r['captured_s'] for r in records if r['kind'] == 'scan' and r['vehicle_id'] == identity}
        proved = [r for r in records if r['kind'] == 'decision' and r['continuation_stop_clock']]
        self.assertTrue(any(r['mode'] == 'braking' for r in proved))
        self.assertTrue(any(r['mode'] == 'driving' for r in proved))
        for decision in proved:
            end = decision['step_end_s']
            position, velocity, acceleration, witness = actual[end]
            self.assertIn(witness['captured_s'], scans)
            self.assertLessEqual(witness['captured_s'], decision['time_s'])
            self.assertEqual(decision['own_conditional_home_map_grant'], {'status': 'none'})
            clock = clocks[decision['continuation_stop_clock']]
            jet = clock.evaluate(min(end-decision['time_s'], clock.times[-1]))
            self.assertAlmostEqual(position, decision['progress_mm']+jet[floor.F[0]][0])
            self.assertAlmostEqual(velocity, jet[floor.F[1]][0])
            self.assertAlmostEqual(acceleration, jet[floor.F[2]][0])
            self.assertAlmostEqual(witness['stop_progress_mm'],
                                   decision['progress_mm']+clock.points[-1][floor.F[0]][0])


if __name__ == '__main__':
    unittest.main()
