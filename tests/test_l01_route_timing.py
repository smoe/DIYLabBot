"""Independent aisle timing without native workcell or sensor fixtures."""
import json
import math
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import l01_route_timing as timing

traffic = timing.traffic


class RouteTimingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.settings, cls.profile, cls.motion = traffic.load()
        config = json.loads((ROOT / 'model/l01-independent-fleet.demo.json').read_text())
        cls.motion['curve']['corner_trim_mm'] = config['controller']['corner_trim_mm']
        cls.ring = traffic.RingPath(cls.motion, cls.settings['path_projection_step_mm'])
        cls.stations = json.loads((ROOT / 'model/tr01-l01-workcell.protocol.json').read_text())['stations']

    def vehicle(self, mission):
        return timing.controller(mission, self.ring, self.motion, self.stations, self.profile,
                                 330., self.settings['encounter_rule'])

    def test_heading_reaches_both_docks_even_across_the_ring_seam(self):
        for mission in self.settings['missions']:
            c = self.vehicle(mission)
            start, end = c.progress, c.driver.goal*c.direction
            for key, s in (('from', start), ('to', end)):
                pose = c.path.evaluate(s)[0]
                self.assertAlmostEqual(pose[2], self.stations[mission[key]]['dock_pose_mm_rad'][2])
                self.assertLess(math.dist(pose[:2], self.motion['stations'][mission[key]]['park_xy_mm']), 1e-6)
            for fraction in (.1, .4, .9):
                s = start + fraction*(end-start)
                _, d1, d2 = c.path.evaluate(s)
                self.assertAlmostEqual(d1[2], (c.path.evaluate(end)[0][2]-c.pose()[2])/(end-start))
                self.assertEqual(d2[2], 0.)

    def test_reversing_at_the_rear_corner_reserves_jerk_for_the_bend(self):
        mission = next(m for m in self.settings['missions'] if m['initial_direction'] < 0)
        c = self.vehicle(mission)
        start = c.progress
        initial = dict(c.limits)
        c.direction = 1
        c.driver = c.new_driver(start)
        self.assertLess(c.limits['jerk'], initial['jerk'])
        self.assertEqual(c.limits['velocity'], initial['velocity'])
        self.assertEqual(c.driver.mode, 'waiting')
        self.assertIsNone(c.driver.plan)
        self.assertEqual(len(c.history), 1)
        self.assertEqual(c.pose()[2], self.stations[mission['to']]['dock_pose_mm_rad'][2])
        # Far enough from the bend, the same manoeuvre retains full jerk.
        c = self.vehicle(mission)
        c.direction = 1
        c.new_driver(start - 1000)
        self.assertEqual(c.limits, initial)
