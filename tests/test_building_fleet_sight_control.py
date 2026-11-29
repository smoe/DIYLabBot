"""Synthetic two-vehicle sight driving, delayed returns and continuous body clearance."""
import math
from collections import deque
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import building_fleet_control as control
import building_fleet_model as model
import building_fleet_motion as motion
import building_fleet_sim as sim
import tr01_floor_motion as floor
from building_fleet_routes import vehicle_envelope
from building_fleet_runner import world_velocity_bound


class SightControlTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = model.load()
        cls.envelope = vehicle_envelope()
        cls.settings = model.resolved_sensor(cls.source)

    def stationary_observer(self):
        # Only the scan-to-gap calculation is under test in the small fixtures.
        car = control.Controller.__new__(control.Controller)
        car.path = motion.Path([[0, 0], [12000, 0]])
        car.goal, car.y = car.path.length, 0.
        car.radius = self.envelope['radius_mm']
        car.half_length = self.envelope['length_mm'] / 2
        car.half_width = self.envelope['width_mm'] / 2
        car.source, car.settings = self.source, self.settings
        car.heading_offset, car.static_return, car.drive_on_sight = 0., None, True
        car.now = 2.
        car.record_times, car.recorded = [0.], [{'pose_mm_rad': [0., 0., 0.]}]
        return car

    def test_sight_restart_before_a_bend_joins_a_nonzero_acceleration_knot(self):
        path = motion.Path([[0, 0], [1070, 0], [325, 725], [160, 2000]], 250)
        zones = [(0, 300), (1700, 1100)]
        program = motion.compile_motion(path, self.source, 1100, zone_caps=zones,
                                        variable_corner_speed=True)
        car = control.Controller(path, self.source, zones, motion_program=program)
        car.drive_on_sight = True
        origin = 774.
        car.y = origin
        car._record(0.)
        self.assertLess(car._zone_cap_at(origin), car.zone_velocity_cap)
        # Start from the observed stationary state on the approach. All actual
        # motions must pass the local prefix-plus-stop approval on a fresh scan.
        for tick in range(40):
            start, end = tick / 20, (tick + 1) / 20
            decision = car.decide(start, {'captured_s': start, 'returns_local_mm': []})
            if decision['mode'] == 'driving':
                self.assertIsNotNone(car.continuation_stop_clock)
                self.assertEqual(car._step_certificate['end_s'], end)
            car.advance(start, end)
            if car.y > origin:
                break
        self.assertGreater(car.y, origin)
        rejoin = next(row for row in car.profile_checks if row['kind'] == 'resume_rejoin')
        progress = rejoin['join_progress_mm']
        position, velocity, acceleration = control.F[:3]
        target = next(p for p in car.nominal_clock.points if p[position][0] == progress)
        self.assertGreater(abs(target[acceleration][0]), 1e-6)
        join = next(p for p in car.plan.points if abs(origin + p[position][0] - progress) < 1e-8)
        self.assertEqual(join[velocity], target[velocity])
        self.assertEqual(join[acceleration], target[acceleration])
        self.assertTrue(all(abs(t * 1000 - round(t * 1000)) < 1e-8 for t in car.plan.times))
        checked = next(row['proof'] for row in car.profile_checks if row['kind'] == 'resume_whole_clock')
        self.assertEqual(checked['time_quantum_s'], .001)
        self.assertLessEqual(checked['dynamics']['zone_velocity_maxima_mm_s']['300'], 300 * (1 + 1e-6))

    def test_fresh_anonymous_crossings_on_either_side_and_stationary_parallel_returns(self):
        for side in (1, -1):
            with self.subTest(side=side):
                car = self.stationary_observer()
                def observe(t, y):
                    return car._observed_gap({'captured_s': t, 'returns_local_mm': [[side*y, 1200.]]}, t+.1)
                self.assertEqual(observe(0., 2000.)[1], 'crossing_approach')
                self.assertEqual(observe(.1, 2000.)[1], 'perception_range_budget')
                self.assertEqual(observe(.2, 1880.)[1], 'crossing_approach')
                self.assertEqual(car._observed_gap({'captured_s': .2, 'returns_local_mm': []}, 1.),
                                 (0., 'scan_missing_or_stale'))
                # A new capture after a gap restarts observation of the side surface.
                self.assertEqual(observe(1., 1880.)[1], 'crossing_approach')

    def test_same_timestamp_cannot_clear_a_new_ambiguous_approach(self):
        car = self.stationary_observer()
        scan = {'captured_s': 0., 'returns_local_mm': [[-600., 1000.]]}
        self.assertEqual(car._observed_gap(scan, .1), car._observed_gap(scan, .15))
        replaced = {'captured_s': 0., 'returns_local_mm': []}
        self.assertEqual(car._observed_gap(replaced, .15)[0], 0.)
        later = {'captured_s': .1, 'returns_local_mm': [[-600., 1000.]]}
        car._observed_gap(later, .2)
        self.assertEqual(car._observed_gap(scan, .2)[0], 0.)
        self.assertAlmostEqual(car._hit_uncertainty(self.settings['range_mm']),
                               self.settings['range_mm'] - car.radius - car._visible_gap())
        self.assertGreaterEqual(car._hit_uncertainty(400),
                                self.settings['range_error_mm'] + self.source['geometry']['localization_tolerance_mm'])

    def test_anonymous_stopped_leader_always_limits_the_forward_gap(self):
        car = self.stationary_observer()
        observed = []
        for t, distance in [(0., 8000.), (.1, 8000.), (.2, 315.), (.3, 315.)]:
            gap, reason = car._observed_gap({'captured_s': t, 'returns_local_mm': [[0., distance]]}, t+.1)
            observed.append(gap)
        self.assertGreater(observed[1], 7000.)
        self.assertLess(observed[-1], car.settings['clearance_mm'])

    def test_two_plausible_previous_surfaces_cannot_clear_a_crossing(self):
        car = self.stationary_observer()
        car._observed_gap({'captured_s': 0., 'returns_local_mm': [[650., 1000.], [800., 1000.]]}, .1)
        gap, reason = car._observed_gap({'captured_s': .1, 'returns_local_mm': [[720., 1000.]]}, .2)
        self.assertEqual(reason, 'crossing_approach')
        self.assertLess(gap, 1500.)

    def test_two_crossing_drives_brake_and_resume_with_continuously_checked_separation(self):
        # Both straight paths reach the same conflict point at the same
        # nominal time. Static geometry and central resource grants play no role.
        routes = {'east': [[-6000, 0], [6000, 0]], 'north': [[0, -6000], [0, 6000]]}
        cars = {key: control.Controller(motion.Path(route), self.source) for key, route in routes.items()}
        for car in cars.values():
            car.drive_on_sight = True
        def truth():
            return {key: {'pose_mm': car.pose(), 'level': 'EG', 'z_mm': 0., 'floor_z_mm': 0.,
                          'aboard': False, 'radius_mm': self.envelope['radius_mm'],
                          'footprint_mm': [self.envelope['length_mm'], self.envelope['width_mm']]}
                    for key, car in cars.items()}

        world = sim.SensorWorld(self.settings, {'EG': []})
        reserve = self.settings['clearance_mm'] + self.source['geometry']['localization_tolerance_mm']
        auditor = sim.IntervalAuditor(reserve, {'EG': []})
        pending = deque()
        step = control.control_step_s(self.source)
        simultaneous = False
        for tick in range(math.ceil(65/step)):
            start = round(tick*step, 3)
            end = round(start+step, 3)
            before = truth()
            if tick % round(self.settings['period_s']/step) == 0:
                scans = {key: world.scan(key, before, start, {'level': 'EG', 'doors_open': False}) for key in cars}
                pending.append((round(start+self.settings['latency_s'], 3), scans))
            available = pending.popleft()[1] if pending and pending[0][0] <= start else {}
            curves, bounds = {}, {}
            for key, car in cars.items():
                first = len(car.recorded)-1
                car.decide(start, available.get(key))
                car.advance(start, end)
                curves[key] = floor.motion.Curve(floor.canonical(car.recorded[first:]))
                bounds[key] = world_velocity_bound(curves[key])
            auditor.audit(before, truth(), step, bounds, curves=curves, start_s=start, end_s=end)
            simultaneous |= all(car.v > 0.01 for car in cars.values())
            if all(car.mode == 'arrived' for car in cars.values()):
                break
        self.assertTrue(simultaneous)
        self.assertTrue(all(car.mode == 'arrived' for car in cars.values()), [(c.y, c.reason) for c in cars.values()])
        self.assertGreaterEqual(auditor.minima['vehicle_vehicle']+1e-6, reserve)
        events = cars['east'].events
        self.assertTrue(any(row['event']=='protective_stop' and row['reason']=='crossing_approach' for row in events))
        self.assertGreaterEqual(sum(row['event']=='resumed' for row in events), 2)


if __name__ == '__main__':
    unittest.main()
