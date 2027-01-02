"""CAD-free checks for independent L01 arm timing and its exported evidence."""
import json
import math
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'scripts'))
import l01_arm_timing as timing


class ArmTimingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.settings = json.loads(timing.SOURCE.read_text())['arm_timing']
        workcell = timing.workcell
        definition = workcell.load()
        cls.profile = json.loads((ROOT/definition['limits_reference']['source']).read_text())
        cls.kin = workcell.pickup.Kinematics(workcell.floor.robot.load(), workcell.pickup.load())
        cls.jets = timing.sample_motion.KinematicJets(cls.kin)
        # A short non-planar arc with nonzero wrist rotation exercises all
        # derivative channels without relying on a generated CAD artefact.
        cls.q = [[s, .1+.1*s, 1.-s**2, .2*s, .6, .2*s] for s in (0., .05, .11, .16, .205, .25, .3)]
        source = {'points': timing.motion.from_positions(list(range(len(cls.q))), cls.q),
                  'duration_s': len(cls.q)-1}
        cls.references = [[x, y, z] for x in (-7., 7.) for y in (-7., 7.) for z in (-10., 30.)]
        cls.empty, cls.loaded = (
            timing._phase(source, cls.kin, cls.jets, points, cls.settings, cls.profile)
            for points in ([], cls.references))

    def test_refinement_contract_and_repeated_positions(self):
        for bad in ({'method': 'off'}, {'minimum_subdivisions': True}, {'maximum_subdivisions': 0},
                    {'maximum_subdivisions': 23}):
            with self.assertRaises(ValueError):
                timing.validate_settings({**self.settings, **bad})
        with self.assertRaisesRegex(ValueError, 'Repeated'):
            timing._plan([self.q[0], self.q[0], self.q[1]], self.kin, [1., 2., 20.], [])

    def test_local_clock_retains_knots_and_endpoint_rests(self):
        for result in (self.empty, self.loaded):
            curve = timing.motion.Curve(result['points'])
            self.assertEqual(self.q, [p[timing.P] for p in curve.points])
            self.assertGreater(curve.times[1], curve.times[3]-curve.times[2])
            self.assertEqual(curve.times[-1], result['duration_s'])
            self.assertEqual(len(result['no_stop']['quiet_intervals_s']), 2)
            for p in (curve.points[0], curve.points[-1]):
                for field in (timing.V, timing.A):
                    self.assertFalse(any(p[field]))
            for t in curve.times[1:-1]:
                self.assertLess(math.dist(curve.evaluate(t, 'left')[timing.J],
                                          curve.evaluate(t, 'right')[timing.J]), 1.e-7)
            self.assertEqual(timing.motion.bounds(curve), result['joint_bounds'])
            self.assertLessEqual(result['timing']['final_limit_time_factor'], 1.)

    def test_only_carried_motion_uses_the_sample_caps(self):
        self.assertLess(self.empty['duration_s'], self.loaded['duration_s'])
        self.assertFalse(self.empty['fk_bounds']['points'])
        self.assertEqual(len(self.loaded['fk_bounds']['points']), 8)
        limits = self.profile['limits']
        for key in timing.LINEAR:
            self.assertLessEqual(self.loaded['fk_bounds'][key], limits['sample_translation'][key])
        for key, unit in zip(timing.ANGULAR, ('velocity_deg_s', 'acceleration_deg_s2', 'jerk_deg_s3')):
            self.assertLessEqual(math.degrees(self.loaded['fk_bounds'][key]), limits['sample_rotation'][unit])

    def test_fk_bounds_include_off_grid_extrema_and_both_jerk_sides(self):
        curve = timing.motion.Curve(self.loaded['points'])
        bound = self.loaded['fk_bounds']
        for a, b in zip(curve.times, curve.times[1:]):
            for u in (0., .137, .52, .901, 1.):
                state = curve.evaluate(a+(b-a)*u if u<1 else b, 'left' if u==1 else 'right')
                fk = self.jets.evaluate(state, self.references)
                for point, caps in zip([fk, *fk['points']], [bound['tool'], *bound['points']]):
                    for k in timing.LINEAR:
                        self.assertLessEqual(math.hypot(*point[k]), caps[k])
                for k in timing.ANGULAR:
                    self.assertLessEqual(math.hypot(*fk[k]), bound[k])


if __name__ == '__main__':
    unittest.main()
