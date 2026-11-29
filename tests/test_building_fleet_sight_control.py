"""Synthetic two-vehicle sight driving, delayed returns and continuous body clearance."""
import math
from collections import deque
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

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

    def test_resampled_corner_requires_two_fresh_fixed_faces_and_an_unconflicted_path(self):
        from run_building_fleet_patrol import load_profile
        car = self.stationary_observer()
        car.source = model.patrol_source(self.source, load_profile())
        car.settings = model.resolved_sensor(car.source)
        car.path = motion.LaneShiftPath([[13625., 15325.], [13610., 15325.],
                                        [13085., 15907.813256], [11356.756757, 15907.813256]])
        car.y = 253.889186
        world = sim.SensorWorld(car.settings, {'EG': []})
        template = {'level': 'EG', 'z_mm': 0., 'floor_z_mm': 0., 'aboard': False,
                    'radius_mm': car.radius, 'footprint_mm': [2*car.half_length, 2*car.half_width]}
        # Actual opposing body and successive source lane-shift sightlines in the EG foyer.
        def scan(at, *, dx=0., yaw_change=0., raw_only=False):
            own = [13371.110814-8*at, 15559.532015+15*at, 1.97008438-.003*at]
            peer = [14626.567212+dx, 18039.612282, -.744285886+yaw_change]
            raw = world.scan('driver', {k: {**template, 'pose_mm': p} for k, p in
                                      [('driver', own), ('peer', peer)]}, at, {'level': 'KG', 'doors_open': False})
            if raw_only:
                return own, raw
            co, si = math.cos(own[2]), math.sin(own[2])
            return sorted((math.atan2(side, forward), math.hypot(side, forward),
                           [own[0]+co*forward-si*side, own[1]+si*forward+co*side])
                          for side, forward in raw['returns_local_mm'])
        observer = self.stationary_observer()
        observer.source, observer.settings = car.source, car.settings
        observer.path, observer.y = car.path, car.y
        observer.goal = observer.path.length
        for tick in range(31):
            at = tick/10
            pose, raw = scan(at, raw_only=True)
            observer.own_pose_at = lambda _: pose
            observer.pose = lambda: pose
            _, reason = observer._observed_gap(raw, at+car.settings['latency_s'])
            if tick == 0 or tick >= 24:
                self.assertEqual(reason, 'crossing_approach' if not tick else 'perception_range_budget')
        returned = set()
        for tick in range(26):
            at = tick/10
            rays = scan(at)
            returned = car._stationary_corner_returns(rays, at)
            if at <= 1.5:
                self.assertFalse(returned)
        self.assertEqual(returned, {tuple(ray[2]) for ray in rays})
        # Changing a sub-millimetre position or rotating around the body's centre
        # invalidates the entire stationary observation on the very next scan.
        self.assertFalse(car._stationary_corner_returns(scan(2.6, dx=-.001), 2.6))
        self.assertFalse(car._stationary_corner_returns(scan(2.7, yaw_change=.0001), 2.7))
        self.assertFalse(car._stationary_corner_returns(scan(3.5), 3.5))
        for tick in range(36, 62):
            car._stationary_corner_returns(scan(tick/10), tick/10)
        rays = scan(6.2)
        self.assertTrue(car._stationary_corner_returns(rays, 6.2))
        # A duplicate with conflicting evidence, missing observations, an isolated
        # return, and a flat face cannot independently establish a stationary corner.
        self.assertFalse(car._stationary_corner_returns(rays[:1], 6.2))
        self.assertFalse(car._stationary_corner_returns(rays, 6.3))
        for tick in range(64, 91):
            self.assertFalse(car._stationary_corner_returns(scan(tick/10)[-8:], tick/10))
        for tick in range(91, 118):
            car._stationary_corner_returns(scan(tick/10), tick/10)
        # A different anonymous group at a physically reachable position leaves
        # the next observation ambiguous, even if its corner happens to match.
        rays = scan(11.8)
        first = rays[0]
        competitor = (first[0]-.04, first[1], [first[2][0]+10., first[2][1]+10.])
        self.assertFalse(car._stationary_corner_returns([competitor, *rays], 11.8))
        self.assertFalse(car._stationary_corner_returns(scan(11.9), 11.9))
        # A straight approach keeps its original courtesy until the physical
        # nose reaches the bend. This also covers the last 9.314 mm in the depot.
        car.path = motion.LaneShiftPath([[14000., 15325.], [13610., 15325.],
                                        [13085., 15907.813256], [11356.756757, 15907.813256]])
        car.y = car.path.ends[0]-car.half_length-.01
        for tick in range(120, 147):
            self.assertFalse(car._stationary_corner_returns(scan(tick/10), tick/10))
        car.y = car.path.ends[0]-9.314
        for tick in range(147, 174):
            result = car._stationary_corner_returns(scan(tick/10), tick/10)
        self.assertTrue(result)
        # Crossing either supporting plane along a path through the observed
        # body keeps the courtesy even after stationary history is complete.
        car.path = motion.Path([[13625., 15325.], [14000., 17000.], [14626.567212, 18039.612282]], 100.)
        car.y = (car.path.ends[0] + car.path.ends[1])/2
        for tick in range(174, 203):
            self.assertFalse(car._stationary_corner_returns(scan(tick/10), tick/10))

    def test_stationary_left_corner_on_straight_approach_to_a_two_face_bypass(self):
        from run_building_fleet_patrol import load_profile
        observer = self.stationary_observer()
        observer.source = model.patrol_source(self.source, load_profile())
        observer.settings = model.resolved_sensor(observer.source)
        world = sim.SensorWorld(observer.settings, {'EG': []})
        body = {'level': 'EG', 'z_mm': 0., 'floor_z_mm': 0., 'aboard': False,
                'footprint_mm': [2*observer.half_length, 2*observer.half_width]}
        route = [[0., 0.], [0., -1800.], [2800., -2900.], [5600., -4100.]]
        mirror = False

        def capture(at, *, dx=0., rotation=0., spare=False, block=False):
            observer.y = at * .01  # Resample the resting body's two finite faces from a moving eye.
            own = observer.pose()
            peer = [1715.+dx, -287., 2.743+rotation]
            if mirror:
                peer = [-peer[0], peer[1], math.pi-peer[2]]
            scene = {'ego': {**body, 'pose_mm': own}, 'peer': {**body, 'pose_mm': peer}}
            if block:
                scene['near'] = {**body, 'pose_mm': [own[0], own[1]-630., own[2]]}
            raw = world.scan('ego', scene, at, {'level': 'EG', 'z_mm': 0., 'doors_open': False})
            observer.own_pose_at = lambda _: own
            c, s = math.cos(own[2]), math.sin(own[2])
            beams = sorted((math.atan2(side, forward), math.hypot(side, forward),
                            (own[0]+c*forward-s*side, own[1]+s*forward+c*side))
                           for side, forward in raw['returns_local_mm'])
            if spare:
                angle, distance, _ = beams[0]
                angle -= 2 * math.radians(observer.settings['angular_step_deg'])
                beams.insert(0, (angle, distance, (own[0]+distance*math.cos(own[2]+angle),
                                                   own[1]+distance*math.sin(own[2]+angle))))
            return raw, beams

        def learn(start):
            for tick in range(start, start+30):
                at = tick/10
                _, beams = capture(at)
                matched = observer._stationary_corner_returns(beams, at)
            return matched

        observer.path = motion.Path(route)
        self.assertTrue(learn(0))
        _, shifted = capture(3., dx=.001)
        self.assertFalse(observer._stationary_corner_returns(shifted, 3.))
        self.assertTrue(learn(31))
        _, turned = capture(6.1, rotation=.0001)
        self.assertFalse(observer._stationary_corner_returns(turned, 6.1))
        self.assertTrue(learn(62))
        _, ambiguous = capture(9.2, spare=True)
        self.assertFalse(observer._stationary_corner_returns(ambiguous, 9.2))
        _, clear = capture(9.3)
        self.assertFalse(observer._stationary_corner_returns(clear, 9.3))
        self.assertTrue(learn(94))
        raw, _ = capture(12.4, block=True)
        gap, why = observer._observed_gap(raw, 12.45)
        self.assertEqual(why, 'local_obstacle')
        self.assertLess(gap, 150.)
        self.assertEqual(observer._observed_gap(None, 12.45), (0., 'scan_missing_or_stale'))
        self.assertEqual(observer._observed_gap(raw, 13.), (0., 'scan_missing_or_stale'))
        _, after_outage = capture(13.1)
        self.assertFalse(observer._stationary_corner_returns(after_outage, 13.1))
        self.assertFalse(observer._stationary_corner_returns(after_outage[:2], 13.2))
        # A pure straight, or a route which actually intersects the measured body,
        # must retain its original crossing behaviour even with complete history.
        for index, points in enumerate(([[0., 0.], [0., -6000.]], [[0., 0.], [0., -100.], [1715., -287.]])):
            observer.path = motion.Path(points)
            self.assertFalse(learn(140+index*30))
        # Right-hand traffic keeps its priority even on the same two-face bypass.
        mirror = True
        observer.path = motion.Path([[-x, y] for x, y in route])
        self.assertFalse(learn(200))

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

    def test_previous_parallel_motion_cannot_clear_slow_inward_drift_or_ambiguous_tracks(self):
        def track(observer, tick, rays):
            captured = tick * self.settings['period_s']
            observer.now = captured + self.settings['latency_s']
            return observer._observed_gap({'captured_s': captured, 'returns_local_mm': rays}, observer.now)[1]

        drift = self.stationary_observer()
        for tick in range(5):
            reason = track(drift, tick, [[800., 4000.-60.*tick]])
        self.assertEqual(reason, 'perception_range_budget')
        # Each half-second window sees at most 10 mm of inward drift. The
        # cumulative displacement from the observed lane edge exceeds 25 mm.
        for tick in range(5, 25):
            reason = track(drift, tick, [[800.-2.*(tick-4), 4000.-60.*tick]])
        self.assertEqual(reason, 'crossing_approach')

        ambiguous = self.stationary_observer()
        track(ambiguous, 0, [[800., 4000.]])
        self.assertEqual(track(ambiguous, 1, [[800., 3940.]]), 'perception_range_budget')
        track(ambiguous, 2, [[800., 3880.], [920., 3960.]])
        self.assertEqual(track(ambiguous, 3, [[850., 3870.]]), 'crossing_approach')

    def test_opposing_lane_keeps_its_clearance_as_the_neighbour_passes(self):
        footprint = [self.envelope['length_mm'], self.envelope['width_mm']]
        reserve = self.settings['clearance_mm'] + self.source['geometry']['localization_tolerance_mm']
        lane_spacing = 650.
        self.assertGreater(lane_spacing - footprint[1], reserve)
        def vehicle(pose):
            return {'pose_mm': pose, 'level': 'EG', 'z_mm': 0., 'floor_z_mm': 0.,
                    'aboard': False, 'radius_mm': self.envelope['radius_mm'], 'footprint_mm': footprint}
        for yaw, side in [(0., 1), (.7, -1)]:
            with self.subTest(yaw=yaw, side=side):
                c, s = math.cos(yaw), math.sin(yaw)
                observer = self.stationary_observer()
                observer.path = motion.Path([[0., 0.], [12000.*c, 12000.*s]])
                observer.recorded[0]['pose_mm_rad'] = [0., 0., yaw]
                sensor = sim.SensorWorld(self.settings, {'EG': []})
                for tick in range(73):
                    captured = tick * self.settings['period_s']
                    x = 3800. - tick*60.
                    y = side*lane_spacing
                    truth = {'self': vehicle([0., 0., yaw]),
                             'other': vehicle([c*x-s*y, s*x+c*y, yaw+math.pi])}
                    scan = sensor.scan('self', truth, captured, {'level': 'EG', 'doors_open': False})
                    observer.now = captured + self.settings['latency_s']
                    gap, reason = observer._observed_gap(scan, observer.now)
                    if 0 <= x <= 2400:
                        self.assertEqual(reason, 'perception_range_budget', (x, gap))

    def test_own_turn_resamples_stationary_left_neighbours_without_a_crossing(self):
        from run_building_fleet_patrol import load_profile
        observer = self.stationary_observer()
        observer.source = model.patrol_source(self.source, load_profile())
        observer.settings = model.resolved_sensor(observer.source)
        sensor = sim.SensorWorld(observer.settings, {'EG': []})
        def vehicle(pose):
            return {'pose_mm': pose, 'level': 'EG', 'z_mm': 0., 'floor_z_mm': 0., 'aboard': False,
                    'radius_mm': self.envelope['radius_mm'],
                    'footprint_mm': [self.envelope['length_mm'], self.envelope['width_mm']]}
        truth = {'left_front': vehicle([2225.719, 1831.974, -.77244619]),
                 'left_rear': vehicle([-464.999, 2489.609, .02581448])}
        # Beginning a bend changes which rays see the neighbours' narrow
        # end faces. Their world poses remain fixed through every capture.
        poses = [(0., 0., 0.)]*3 + [(.966, 0., -.00069673), (2.266, -.002, -.00165898),
                  (2.266, -.002, -.00165898), (3.251, -.004, -.00240638),
                  (4.559, -.008, -.00342547)]
        for tick, (x, y, angle) in enumerate(poses):
            captured = tick * model.control_step_s(observer.source)
            pose = [x, y, angle]
            observer.path = motion.Path([[x, y], [x+12000.*math.cos(angle), y+12000.*math.sin(angle)]])
            observer.goal = observer.path.length
            observer.record_times, observer.recorded = [captured], [{'pose_mm_rad': pose}]
            observer.now = captured + observer.settings['latency_s']
            truth['self'] = vehicle(pose)
            scan = sensor.scan('self', truth, captured, {'level': 'EG', 'doors_open': False})
            _, reason = observer._observed_gap(scan, observer.now)
            self.assertEqual(reason, 'perception_range_budget' if tick else 'crossing_approach', tick)

    def test_single_new_return_does_not_establish_a_stationary_end_face(self):
        face = tuple((x, 800.) for x in range(1000, 1520, 20))
        old = (None, face)
        new = (None, face + ((1500., 940.),))
        self.assertFalse(control._unchanged_left_face(new, old, 25.))
        self.assertTrue(control._unchanged_left_face(new, new, 25.))
        self.assertFalse(control._unchanged_left_face((None, face + ((1350., 940.),)), new, 25.))

    def test_observed_approach_that_parks_releases_after_a_new_stable_window(self):
        # Rounded registered returns from the lift seen by BF01 at its
        # stopped ground-floor approach. Mirror them to exercise right-hand
        # courtesy as well as the cumulative lateral-motion witness.
        lift_face = [(2660.6, 1759.7), (2620.2, 1709.4), (2581.3, 1661.0),
                     (2543.9, 1614.4), (2507.8, 1569.5), (2473.0, 1526.1),
                     (2439.3, 1484.3), (2406.9, 1443.9), (2375.5, 1404.9)]
        period = self.settings['period_s']
        for side in (1., -1.):
            with self.subTest(side=side):
                observer = self.stationary_observer()
                def scan(tick, sideways, advance):
                    at = observer.now = round(tick*period, 6)
                    rays = [[side*(y+sideways), x+advance] for y, x in lift_face]
                    return observer._observed_gap({'captured_s': at, 'returns_local_mm': rays}, at)[1]
                for tick in range(5):
                    scan(tick, 65., 65.*(8-tick))
                for tick in range(5, 9):
                    reason = scan(tick, 65.-(tick-4)*15., 65.*(8-tick))
                self.assertEqual(reason, 'crossing_approach')
                start = 9
                self.assertEqual(scan(start, 0., 0.), 'crossing_approach')
                for _ in range(10):
                    self.assertEqual(scan(start, 0., 0.), 'crossing_approach')
                wait = self.settings['clear_observation_s']
                if side < 0:
                    wait += self.settings['clear_observation_s'] + 2*model.control_step_s(self.source) + period + self.settings['latency_s']
                window = math.ceil(wait/period-1e-9)
                for tick in range(start+1, start+window):
                    self.assertEqual(scan(tick, 0., 0.), 'crossing_approach')
                self.assertEqual(scan(start+window, 0., 0.), 'perception_range_budget')
                # Each offset individually fits the range error. The
                # cumulative new approach must again be detected.
                for drift in range(1, 18):
                    reason = scan(start+window+drift, -2.*drift, 0.)
                self.assertEqual(reason, 'crossing_approach')

    def test_two_plausible_parked_surfaces_do_not_clear_previous_courtesy(self):
        observer = self.stationary_observer()
        period = self.settings['period_s']
        def face(x, y):
            return [[y, x+offset] for offset in (0., 10., 20.)]
        def scan(tick, rays):
            at = observer.now = tick*period
            return observer._observed_gap({'captured_s':at, 'returns_local_mm':rays}, at)[1]
        for tick in range(5):
            reason = scan(tick, face(2000., -1000.+50.*tick))
        self.assertEqual(reason, 'crossing_approach')
        stopped = face(2000., -800.)
        ambiguous = stopped + face(2120., -700.)
        for tick in range(5, 16):
            self.assertEqual(scan(tick, ambiguous), 'crossing_approach')
        for tick in range(16, 35):
            reason = scan(tick, stopped)
        self.assertEqual(reason, 'perception_range_budget')

    def test_only_an_entire_clear_surface_aft_of_the_bumper_has_passed(self):
        def observed(rays):
            car = self.stationary_observer()
            return car._observed_gap({'captured_s': 0., 'returns_local_mm': rays}, 0.)[1]
        # Own rear is 256 mm behind the origin. The observed crossing car
        # is over 2 m off the lane and has finished passing our rear corner.
        self.assertEqual(observed([[2500., x] for x in (-345., -355., -365.)]),
                         'perception_range_budget')
        # One possible return still extends forward of the measured rear
        # bumper after uncertainty. A close following corner is protected too.
        self.assertEqual(observed([[2500., x] for x in (-285., -310., -335.)]),
                         'crossing_approach')
        self.assertEqual(observed([[230., -315.]]), 'crossing_approach')

    def test_prefix_with_insufficient_time_to_brake_is_rejected_before_search(self):
        from run_building_fleet_patrol import load_profile
        source = model.patrol_source(self.source, load_profile())
        driver = control.Controller(motion.Path([[0, 0], [12000, 0]]), source, zone_caps=[(0., 300.)])
        driver.drive_on_sight = True
        driver._goal_plan(0.)
        scan = {'captured_s': 0., 'returns_local_mm': []}
        for step in (.05, .1, .4):
            with self.subTest(step=step):
                prefix = driver._planned_prefix(step)
                bound = driver._prefix_stop_gap_lower_bound(prefix)
                self.assertGreater(bound, driver._clock_requirement(prefix, driver.y)[0])
                # Even one representable millimetre fraction below the lower
                # bound cannot admit any fully checked stop.
                small = math.nextafter(bound, -math.inf)
                with patch.object(control.Controller, '_checked_brake', side_effect=AssertionError('unnecessary search')):
                    self.assertIsNone(driver._preview_stop(step, small, scan))
                with patch.object(control.Controller, '_prefix_stop_gap_lower_bound', return_value=-math.inf):
                    self.assertIsNone(driver._preview_stop(step, small, scan))
                    previous = driver._preview_stop(step, driver._visible_gap(), scan)
                required = driver._clock_requirement(previous, driver.y)[0]
                self.assertLessEqual(bound, required)
                # A real prefix-plus-stop witness fitting the new scan still
                # goes through the same complete proof at the upper boundary.
                gap = math.nextafter(required, math.inf)
                proved = driver._preview_stop(step, gap, scan)
                self.assertEqual(proved.points, previous.points)
                self.assertTrue(driver._approve_step(proved, step, gap, scan))

    def test_concrete_stop_filter_preserves_the_full_witness_in_motion(self):
        from run_building_fleet_patrol import load_profile
        source = model.patrol_source(self.source, load_profile())
        path = motion.Path([[0, 0], [12000, 0]])
        driver = control.Controller(path, source, zone_caps=[(0., 300.), (4000., 1100.)])
        driver.drive_on_sight = True
        driver._goal_plan(0.)
        # Use the true jet of the quantized trajectory after departure.
        driver.now = .37
        jet = driver.plan.evaluate(driver.now)
        driver.y, driver.v, driver.a = (jet[field][0] for field in control.F[:3])
        self.assertGreater(driver.v, 0.)
        self.assertGreater(driver.a, 0.)
        scan = {'captured_s': driver.now, 'returns_local_mm': []}
        original = control.Controller._checked_brake
        def exhaustive(owner, *args, **kwargs):
            kwargs.pop('fits_scan', None)
            return original(owner, *args, **kwargs)
        def witness(end, available):
            clock = driver._preview_stop(end, available, scan)
            return clock.points if clock is not None else None
        for step in (.05, .1, .4):
            with self.subTest(step=step):
                end = round(driver.now + step, 3)
                clock = driver._preview_stop(end, driver._visible_gap(), scan)
                self.assertIsNotNone(clock)
                required = driver._clock_requirement(clock, driver.y)[0]
                weak = driver._prefix_stop_gap_lower_bound(driver._planned_prefix(end))
                tight = math.nextafter(weak, math.inf)
                self.assertLess(tight, required)
                gaps = [tight, required, math.nextafter(required, math.inf), driver._visible_gap()]
                with patch.object(control.Controller, '_checked_brake', exhaustive):
                    reference = [witness(end, gap) for gap in gaps]
                self.assertIsNone(reference[0])
                self.assertEqual([witness(end, gap) for gap in gaps], reference)
                approved = driver._preview_stop(end, gaps[2], scan)
                self.assertEqual(approved.points, clock.points)
                self.assertTrue(driver._approve_step(approved, end, gaps[2], scan))

    def drive_routes(self, routes, duration, *, patrol_step=None):
        source, settings = self.source, self.settings
        caps = []
        if patrol_step is not None:
            from run_building_fleet_patrol import load_profile
            source = model.patrol_source(source, load_profile())
            settings = model.resolved_sensor(source)
            caps = [(0., source['motion']['zone_velocity_mm_s'])]
        cars = {key: control.Controller(motion.Path(route), source, zone_caps=caps) for key, route in routes.items()}
        for car in cars.values():
            car.drive_on_sight = True
        def truth():
            return {key: {'pose_mm': car.pose(), 'level': 'EG', 'z_mm': 0., 'floor_z_mm': 0.,
                          'aboard': False, 'radius_mm': self.envelope['radius_mm'],
                          'footprint_mm': [self.envelope['length_mm'], self.envelope['width_mm']]}
                    for key, car in cars.items()}

        world = sim.SensorWorld(settings, {'EG': []})
        lift = {'level': 'EG', 'doors_open': False}
        reserve = settings['clearance_mm'] + source['geometry']['localization_tolerance_mm']
        auditor = sim.IntervalAuditor(reserve, {'EG': []})
        pending = deque()
        def capture(scene, at):
            scans = {key: world.scan(key, scene, at, lift) for key in cars}
            pending.append((round(at+settings['latency_s'], 3), scans))
        step = patrol_step or control.control_step_s(source)
        simultaneous = False
        for tick in range(math.ceil(duration/step)):
            start = round(tick*step, 3)
            end = round(start+step, 3)
            before = truth()
            if patrol_step is None and tick % round(settings['period_s']/step) == 0:
                capture(before, start)
            available = {}
            while pending and pending[0][0] <= start:
                available = pending.popleft()[1]
            curves, bounds = {}, {}
            for key, car in cars.items():
                first = len(car.recorded)-1
                car.decide(start, available.get(key), step_end_s=end)
                car.advance(start, end)
                curves[key] = floor.motion.Curve(floor.canonical(car.recorded[first:]))
                bounds[key] = world_velocity_bound(curves[key])
            auditor.audit(before, truth(), step, bounds, curves=curves, start_s=start, end_s=end)
            if patrol_step is not None:
                # The live patrol captures during each actual 100/400 ms
                # interval against the simultaneous exported vehicle poses.
                period_ms = round(1000*settings['period_s'])
                for ms in range(round(1000*start)+period_ms//2, round(1000*end), period_ms):
                    at = ms/1000
                    scene = {key: {**row, 'pose_mm': curves[key].evaluate(at)[floor.F[0]]}
                             for key, row in before.items()}
                    capture(scene, at)
            simultaneous |= all(car.v > 0.01 for car in cars.values())
            if all(car.mode == 'arrived' for car in cars.values()):
                break
        self.assertTrue(simultaneous)
        self.assertTrue(all(car.mode == 'arrived' for car in cars.values()), [(c.y, c.reason) for c in cars.values()])
        self.assertGreaterEqual(auditor.minima['vehicle_vehicle']+1e-6, reserve)
        return cars

    def test_opposing_drivers_pass_between_the_two_functional_endpoints(self):
        self.drive_routes({'east': [[-4000, 0], [4000, 0]],
                           'west': [[4000, 650], [-4000, 650]]}, 40.)

    def test_live_patrol_control_intervals_clear_a_crossing_at_depot_speed(self):
        from run_building_fleet_patrol import load_profile
        source = model.patrol_source(self.source, load_profile())
        for step in (model.restricted_control_step_s(source), model.control_step_s(source)):
            with self.subTest(step=step):
                self.drive_routes({'east': [[-6000, 0], [6000, 0]],
                                  'north': [[0, -6000], [0, 6000]]}, 150., patrol_step=step)

    def test_two_crossing_drives_brake_and_resume_with_continuously_checked_separation(self):
        # Both straight paths reach the same conflict point at the same
        # nominal time. Static geometry and central resource grants play no role.
        cars = self.drive_routes({'east': [[-6000, 0], [6000, 0]],
                                  'north': [[0, -6000], [0, 6000]]}, 65.)
        events = cars['east'].events
        self.assertTrue(any(row['event']=='protective_stop' and row['reason']=='crossing_approach' for row in events))
        self.assertGreaterEqual(sum(row['event']=='resumed' for row in events), 2)


if __name__ == '__main__':
    unittest.main()
