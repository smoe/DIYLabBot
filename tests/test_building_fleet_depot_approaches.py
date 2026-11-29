"""Regression for the sight-driving depot departure at D0_013."""

import copy
import math
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from building_fleet_sight_roads import refine_depot_approach


class DepotApproachTests(unittest.TestCase):
    def setUp(self):
        # A short outbound/return itinerary on the two already separated native
        # door lanes. The external inspection point stands in for the long tour.
        self.home = [14700., 21800.]
        self.outbound = [
            self.home, [14700., 20729.227206705316], [12925., 21075.],
            [10795.009356981333, 21971.69280986646],
            [10707.356534413731, 20614.90164021557],
            [10677.216573974682, 20148.3606780487],
            [10623.889284369088, 19322.899574585845],
            [10820.23069493202, 18522.98086956711],
            [12044.10151034849, 18190.467455338152],
        ]
        self.inbound = [
            [11190.65898786049, 19286.284533621507],
            [11243.986277466083, 20111.74563708436],
            [11361.779060472734, 21935.077768902123],
            [10975., 22025.], [11275., 22475.], [14700., 22870.772793294684],
            self.home,
        ]
        self.points = self.outbound + self.inbound
        self.boundaries = {1, 4, 5, 10}
        self.events = {8}
        self.policy = {'opening': 'D0_013', 'depot_area': 'R0_013', 'inner_approach_slot': 6}
        self.terminal = {'kind': 'capacity_home', 'level': 'EG'}
        self.gate = {
            'kind': 'door', 'opening': 'D0_013', 'centre_mm': [10960.601425720382, 20130.05315756653],
            'normal': [-0.06446863989980543, -0.9979197334803381],
            'opening_width_mm': 1169.951193343717, 'approach_areas': ['R0_013', 'C0_South'],
            'areas': ['C0_South', 'R0_013'],
            'approach_mm': [[11005.729473650246, 20828.596971002768],
                            [10915.473377790518, 19431.509344130292]],
        }
        def world(station, side):
            x, y = self.gate['centre_mm']
            nx, ny = self.gate['normal']
            return [x+station*nx+side*ny, y+station*ny-side*nx]

        self.in_door_frame = world

        def rectangle(start, end):
            return [world(start, -7500.), world(end, -7500.),
                    world(end, 7500.), world(start, 7500.)]

        self.nav = SimpleNamespace(
            portals={'EG': [self.gate]}, reserve=85., radius=math.hypot(256., 206.),
            navigation_margin_mm=1., envelope={'length_mm': 512., 'width_mm': 412.},
            config={'depot': {'level': 'EG', 'areas': ['R0_004', 'R0_013']},
                    'geometry': {'localization_tolerance_mm': 10.}},
            polygons={'EG': {'R0_013': rectangle(-7500., 0.), 'C0_South': rectangle(0., 4000.)}},
            homes={'arbitrary-vehicle-alias': {'level': 'EG', 'area': 'R0_013', 'slot': 6,
                   'pose_mm_rad': [*self.home, -math.pi/2],
                   'departure_xy_mm': self.outbound[1], 'arrival_xy_mm': self.inbound[-2]}},
            _straight_hits=lambda level, start, end: [],
        )

    def refine(self, **overrides):
        options = {'level': 'EG', 'points': self.points, 'boundaries': self.boundaries,
                   'events': self.events, 'policy': self.policy, 'terminal': self.terminal}
        options.update(overrides)
        return refine_depot_approach(self.nav, options['level'], options['points'],
                                     options['boundaries'], options['events'], options['policy'],
                                     options['terminal'], 250.)

    def assert_original(self, **overrides):
        points = overrides.get('points', self.points)
        self.assertEqual(self.refine(**overrides), (points, list(range(len(points)))))

    def test_native_leaf_approach_preserves_door_lanes_and_protected_points(self):
        original = copy.deepcopy(self.points)
        refined, mapping = self.refine()
        self.assertEqual(self.points, original)
        self.assertEqual(len(mapping), len(original))
        self.assertEqual(mapping, sorted(mapping))
        self.assertEqual(refined[:3], original[:3])
        self.assertEqual(refined[6:], original[4:])
        # Coordinates independently recorded from the floor- and envelope-checked route.
        measured = [[12002.420473929973, 21463.391578276878],
                    [11604.830953064258, 21676.27924295458],
                    [10779.369849601402, 21729.606532560174]]
        for result, reference in zip(refined[3:6], measured):
            self.assertLess(math.dist(result, reference), 1e-7)
        for index in self.boundaries | self.events | {0, len(original)-1}:
            self.assertEqual(refined[mapping[index]], original[index])
        self.assertEqual(refined[mapping[len(self.outbound)]:], self.inbound)

    def test_approach_moves_with_the_own_home_and_registered_door(self):
        def rotate(point):
            return [30000. - point[1], point[0] - 5000.]

        reference, indices = self.refine()
        self.points = [rotate(point) for point in self.points]
        for name, polygon in self.nav.polygons['EG'].items():
            self.nav.polygons['EG'][name] = [rotate(point) for point in polygon]
        self.gate['centre_mm'] = rotate(self.gate['centre_mm'])
        nx, ny = self.gate['normal']
        self.gate['normal'] = [-ny, nx]
        self.gate['approach_mm'] = [rotate(point) for point in self.gate['approach_mm']]
        home = self.nav.homes['arbitrary-vehicle-alias']
        pose = home['pose_mm_rad']
        home['pose_mm_rad'] = [*rotate(pose), pose[2] + math.pi/2]
        for key in ('departure_xy_mm', 'arrival_xy_mm'):
            home[key] = rotate(home[key])
        refined, rotated_indices = self.refine()
        self.assertEqual(rotated_indices, indices)
        self.assertEqual(len(refined), len(reference))
        for point, source in zip(refined, reference):
            self.assertLess(math.dist(point, rotate(source)), 1e-7)

    def test_unselected_departures_and_inbound_only_retain_source_indices(self):
        self.assert_original(policy=None)
        self.assert_original(level='OG1')
        self.nav.homes['arbitrary-vehicle-alias']['slot'] = 5
        self.assert_original()
        self.nav.homes['arbitrary-vehicle-alias']['slot'] = 6
        self.nav.homes['arbitrary-vehicle-alias']['area'] = 'R0_004'
        self.assert_original()
        self.nav.homes['arbitrary-vehicle-alias']['area'] = 'R0_013'
        self.assert_original(points=self.inbound, boundaries={1}, events=set())

    def test_different_functional_terminal_keeps_the_same_home_route(self):
        self.assert_original(terminal={'kind': 'lift_wait', 'level': 'EG',
                                      'slot': 1, 'mission_id': 'mission-2'})
        self.assert_original(terminal={'kind': 'capacity_home', 'level': 'KG'})

    def test_open_boundary_cannot_stand_in_for_configured_depot_door(self):
        self.gate['kind'] = 'open_boundary'
        self.assert_original()

    def test_selected_approach_rejects_inadequate_space_for_the_original_trim(self):
        short = copy.deepcopy(self.points)
        short[2] = [short[3][0]+250., short[3][1]]
        with self.assertRaisesRegex(ValueError, 'straight'):
            self.refine(points=short)

    def test_other_and_narrow_door_cannot_select_the_new_lane(self):
        self.gate['opening_width_mm'] = 850.
        self.assert_original()
        self.gate['opening_width_mm'] = 1169.951193343717
        unsplit = copy.deepcopy(self.points)
        unsplit[3] = self.gate['approach_mm'][0]
        self.assert_original(points=unsplit)

        # Also provide a real second opening. Its matching aperture width alone
        # cannot authorize changes to the route through D0_013.
        other = copy.deepcopy(self.gate)
        other['opening'] = 'D0_004'
        other['centre_mm'][0] += 9000.
        for point in other['approach_mm']:
            point[0] += 9000.
        self.nav.portals['EG'].append(other)
        self.assert_original(policy={**self.policy, 'opening': other['opening']})

    def test_explicit_event_or_zone_cut_cannot_be_relocated(self):
        for key in ('boundaries', 'events'):
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.refine(**{key: getattr(self, key) | {3}})

    def test_blocked_leaf_transfer_fails_closed(self):
        self.nav._straight_hits = lambda level, start, end: ['parked_home_envelope']
        with self.assertRaises(ValueError):
            self.refine()

    def outer(self, **options):
        # Isolate the public turn from the optional source-bay-specific inner approach.
        return self.refine(policy={**self.policy, 'inner_approach_slot': 0,
                                   'outer_circulation_area': 'C0_South'}, **options)

    def test_outbound_turn_preserves_inspection_return_and_lift_wait_routes(self):
        corner = 7
        home = self.nav.homes['arbitrary-vehicle-alias']
        lift_points = [[15400., 24000.], [15400., 22929.227206705316], [11275., 22475.],
                       [10975., 22025.], *self.outbound[3:4], *self.outbound[5:7],
                       [10723.22838789809, 18694.82598441981], [11960.993973600835, 18260.066825501563],
                       [13775., 16725.]]
        for points, slot, terminal in [(self.points, 6, self.terminal),
                (lift_points, 17, {'kind': 'lift_wait', 'slot': 1, 'level': 'EG', 'mission_id': 'mission-2'})]:
            with self.subTest(slot=slot, terminal=terminal['kind']):
                home.update(slot=slot, pose_mm_rad=[*points[0], -math.pi/2])
                original = copy.deepcopy(points)
                zones = {1, 5, 6}
                markers = {8} if terminal['kind'] == 'capacity_home' else set()
                refined, mapping = self.outer(points=points, boundaries=zones, events=markers, terminal=terminal)
                self.assertEqual(points, original)
                self.assertEqual(mapping, list(range(len(original))))
                self.assertEqual(refined[:corner], original[:corner])
                self.assertEqual(refined[corner+1:], original[corner+1:])
                delta = [p-q for p,q in zip(refined[corner], original[corner])]
                nx, ny = self.gate['normal']
                self.assertGreater(delta[0]*nx + delta[1]*ny, self.nav.reserve)
                self.assertAlmostEqual(delta[0]*ny - delta[1]*nx, 0.)

    def test_outer_turn_skips_the_incoming_strip_and_an_unrelated_bend(self):
        points = self.inbound
        self.assertEqual(self.outer(points=points, boundaries={1}, events=set()),
                         (points, list(range(len(points)))))
        other_direction = copy.deepcopy(self.points)
        # The road continues to the opposite side of the outbound door strip.
        other_direction[8] = self.in_door_frame(1800., 1500.)
        self.assertEqual(self.outer(points=other_direction),
                         (other_direction, list(range(len(other_direction)))))

    def test_outer_turn_rejects_moving_an_event_or_zone_at_the_bend(self):
        for key in ('events', 'boundaries'):
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.outer(**{key: getattr(self, key) | {7}})

    def test_outer_turn_stays_in_the_connected_corridor_cross_section(self):
        # At the bend's transverse coordinate the second polygon has another
        # wide region beyond a notch. There is too little room before the notch.
        for section in [[(0, -4000), (1920, -4000), (1920, 3000), (0, 3000)],
                        [(0, -4000), (4100, -4000), (4100, 3000), (2500, 3000),
                         (2500, -800), (1920, -800), (1920, 3000), (0, 3000)]]:
            with self.subTest(section=section), self.assertRaises(ValueError):
                self.nav.polygons['EG']['C0_South'] = [self.in_door_frame(s, t) for s, t in section]
                self.outer()

    def test_outer_turn_checks_both_approach_sweeps(self):
        for blocked in ('before', 'after'):
            with self.subTest(blocked=blocked), self.assertRaises(ValueError):
                def occupied(level, a, b):
                    if (blocked == 'before' and a == self.points[6]) or (blocked == 'after' and b == self.points[8]):
                        return ['occupied_surface']
                    return []
                self.nav._straight_hits = occupied
                self.outer()



if __name__ == '__main__':
    unittest.main()
