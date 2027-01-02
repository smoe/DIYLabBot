"""CAD-free checks of direct L01 docking and per-interval motion bounds."""
import json
import math
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import l01_dock_timing as dock
import tr01_floor_motion as floor


class DockTimingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = floor.load()
        cls.definition = json.loads((ROOT / 'model/tr01-l01-workcell.protocol.json').read_text())
        approaches = {
            key: {
                'id': key + '.approach',
                'points': [{'pose_mm_rad': [*spec['park_xy_mm'], 0.]}],
                'dynamics': {'radius_mm': 330.},
            }
            for key, spec in cls.source['stations'].items()
        }
        cls.manual = approaches['TS01']
        program = {'definition': cls.definition, 'approaches': approaches}
        dock.optimize(program, {'mode': 'direct_dock_heading'})
        cls.routes = program['approaches']

    def test_only_direct_robotic_legs_use_the_station_heading(self):
        self.assertIs(self.routes['TS01'], self.manual)
        with self.assertRaises(ValueError):
            dock.optimize({}, {'mode': 'unrecognized'})
        for station in ('DNA', 'CF01', 'QC'):
            with self.subTest(station=station):
                route = self.routes[station]
                start = self.source['stations'][station]['park_xy_mm']
                end = self.definition['stations'][station]['dock_pose_mm_rad']
                points = route['points']
                self.assertEqual(points[0]['pose_mm_rad'], [*start, end[2]])
                self.assertEqual(points[-1]['pose_mm_rad'], end)
                self.assertEqual(route['duration_s'], points[-1]['time_s'])
                self.assertLess(route['duration_s'], 6.4)
                for p in (points[0], points[-1]):
                    for field in floor.PUBLIC[1:]:
                        self.assertEqual(p[field], [0., 0., 0.])
                for p in points:
                    x, y, angle = p['pose_mm_rad']
                    self.assertEqual(angle, end[2])
                    self.assertAlmostEqual((x - start[0]) * (end[1] - start[1]),
                                           (y - start[1]) * (end[0] - start[0]))
                    self.assertAlmostEqual(p['time_s'] * 1000, round(p['time_s'] * 1000))

    def test_exported_approaches_and_reversals_have_no_internal_stop_or_excess(self):
        for station in ('DNA', 'CF01', 'QC'):
            route = self.routes[station]
            inbound = floor.canonical(json.loads(json.dumps(route['points'])))
            outbound = [
                {'time_s': route['duration_s'] - p['time_s'], floor.F[0]: p[floor.F[0]],
                 floor.F[1]: [-v for v in p[floor.F[1]]], floor.F[2]: p[floor.F[2]]}
                for p in reversed(inbound)
            ]
            for leg in (inbound, outbound):
                with self.subTest(station=station, reverse=leg is outbound):
                    curve = floor.motion.Curve(leg)
                    self.assertTrue(floor.no_stop(curve)['passed'])
                    bounds = floor.dynamics(curve, route['dynamics']['radius_mm'])
                    for kind in dock.KINDS:
                        for metric, maximum in self.source['limits'][kind].items():
                            self.assertLessEqual(bounds[kind][metric], maximum)
                    self.assertGreater(bounds['linear']['velocity'],
                                       .99 * self.source['limits']['linear']['velocity'])

    def test_distinct_legs_do_not_add_unrelated_extrema(self):
        curve = floor.motion.Curve([
            {'time_s': t, floor.F[0]: p, floor.F[1]: [0.] * 3, floor.F[2]: [0.] * 3}
            for t, p in ((0., [0., 0., 0.]), (1., [100., 0., 0.]), (4., [100., 0., .6]))
        ])
        result = dock.interval_dynamics(curve, 100.)
        # A rest-to-rest quintic covering 100 mm in one second peaks at its
        # midpoint. Its jerk at the final knot differs from the next segment.
        self.assertAlmostEqual(result['carried_points']['velocity'], 187.5)
        self.assertAlmostEqual(result['carried_points']['jerk'], 6000.)
        self.assertLess(result['carried_points']['velocity'],
                        floor.dynamics(curve, 100.)['carried_points']['velocity'])
        for invalid in (0., -1., math.inf, math.nan, True):
            with self.assertRaises(ValueError):
                dock.interval_dynamics(curve, invalid)

    def test_rigid_point_acceleration_and_jerk_still_include_rotation(self):
        radius = 310.
        curve = floor.motion.Curve([
            {'time_s': t, floor.F[0]: p, floor.F[1]: [0.] * 3, floor.F[2]: [0.] * 3}
            for t, p in ((0., [0., 0., 0.]), (2., [60., 10., 1.]), (5., [0., 50., 2.]))
        ])
        bounds = dock.interval_dynamics(curve, radius)['carried_points']
        for step in range(101):
            for side in ('left', 'right'):
                state = curve.evaluate(step / 20, side)
                angle, omega, alpha, jerk = (state[field][2] for field in floor.F)
                radial = radius * complex(math.cos(angle), math.sin(angle))
                terms = (1j * omega, 1j * alpha - omega**2,
                         1j * (jerk - omega**3) - 3 * omega * alpha)
                for metric, factor, field in zip(dock.METRICS, terms, floor.F[1:]):
                    actual = complex(*state[field][:2]) + radial * factor
                    self.assertLessEqual(abs(actual), bounds[metric] + 1e-8)


if __name__ == '__main__':
    unittest.main()
