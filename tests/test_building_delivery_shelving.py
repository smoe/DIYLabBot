"""Registered full-wall storage and continuous clearance at both EG doors."""

import math
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

import building_delivery_shelving as shelving
from building_fleet_geometry import vehicle_envelope
import building_fleet_model as fleet_model
import building_furnishings as furnishings
import building_stack as stack
import wall_worktops


def swept_bounds(shape, hinge, span):
    if shape['kind'] == 'polygon_prism':
        points = shape['points']
    else:
        axis = shape['axis'][:2]
        normal = [-axis[1], axis[0]]
        points = [[origin + along * u + side * n for origin, u, n in zip(shape['origin'], axis, normal)]
                  for along in (0, shape['height']) for side in (-shape['radius'], shape['radius'])]
    extrema = []
    for x, y in points:
        radius = math.hypot(x - hinge[0], y - hinge[1])
        angle = math.atan2(y - hinge[1], x - hinge[0])
        low, high = sorted((angle, angle + span))
        angles = [low, high, *(i * math.pi / 2 for i in range(-4, 5) if low < i * math.pi / 2 < high)]
        extrema.extend([hinge[0] + radius * math.cos(a), hinge[1] + radius * math.sin(a)] for a in angles)
    return extrema


class DeliveryShelvingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.spec = stack.load()
        cls.p = stack.parameters(cls.spec)
        cls.plan = stack.level_plan(cls.spec, 'EG')
        cls.source = furnishings.read(cls.spec['sources']['furnishings'])['delivery_shelving']
        cls.catalog = furnishings.read(cls.source['catalog'])
        cls.interface = stack.interfaces(cls.spec, cls.p)
        cls.expanded = stack.expanded(cls.spec, cls.p)
        cls.room = next(room for room in cls.interface['furnishings']['rooms'] if room['id'] == cls.source['id'])

    def test_shelving_spans_the_usable_left_wall_with_open_bays(self):
        shelf = self.room['wall_shelving']
        self.assertEqual(self.room['template_areas'], ['R0_004'])
        self.assertEqual(shelf['wall_id'], 'EW025')
        self.assertEqual(self.room['presentation_scale'], 1)
        self.assertGreater(shelf['length_mm'], 0.95 * wall_worktops.wall_frame(
            self.plan, next(area for area in self.plan['areas'] if area['id'] == 'R0_004'), 'EW025', self.p)[3])
        self.assertAlmostEqual(sum(shelf['bay_lengths_mm']), shelf['length_mm'])
        operations = [op for op in self.expanded['operations'] if op['body'] in self.room['body_ids']]
        self.assertEqual(len([op for op in operations if op['id'].endswith('_Open')]), shelf['bay_count'])
        self.assertEqual(shelf['interior_shelf_count'], 3)
        self.assertEqual(len([op for op in operations if op['action'] == 'create']), 4 * shelf['bay_count'])
        created = [op for op in operations if op['action'] == 'create']
        self.assertEqual(sorted({op['shape']['offset'] for op in created if '_Shelf' in op['body']}),
                         [450, 900, 1350])
        self.assertEqual(min(op['shape']['offset'] for op in created), 0)
        self.assertEqual(max(op['shape']['offset'] + op['shape']['depth'] for op in created), shelf['height_mm'])
        self.assertEqual(len({op['id'] for op in operations}), len(operations))

    def test_depth_change_clears_the_depot_height_band(self):
        shelf = self.room['wall_shelving']
        self.assertEqual(shelf['depth_mm'], 500)
        self.assertEqual([round(math.dist(points[0], points[1])) for points in shelf['floor_footprints_mm']],
                         [150, 150, 500])
        cuts = [op['shape'] for op in self.expanded['operations']
                if op['body'] in self.room['body_ids'] and op['id'].endswith('_DepotClearance')]
        self.assertTrue(cuts)
        fleet = fleet_model.load()
        clearance_height = vehicle_envelope()['height_mm'] + fleet['geometry']['height_reserve_mm']
        self.assertTrue(all(shape['offset'] < 0 and shape['offset'] + shape['depth'] > clearance_height
                            for shape in cuts))

    def test_opposite_wall_cannot_be_substituted(self):
        with self.assertRaisesRegex(ValueError, 'left wall'):
            shelving.compile({**self.source, 'wall_id': 'EW031'}, self.catalog, self.plan, self.p, 0)

    def test_both_continuous_door_sweeps_clear_the_shelf(self):
        footprint = self.room['wall_shelving']['footprint_mm']
        for key in ('entrance_opening_id', 'facade_opening_id'):
            with self.subTest(opening=key):
                door = self.interface['exterior']['door_bindings']['EG__' + self.source[key]]
                pose = door['placement']
                closed, opened = pose['closed_axis'], pose['opening_axis']
                sign = closed[0] * opened[1] - closed[1] * opened[0]
                bodies = {door['leaf_body_id'], *door['detail_body_ids']}
                swept = [point for op in self.expanded['operations'] if op['body'] in bodies and op['action'] != 'cut'
                         for point in swept_bounds(op['shape'], pose['hinge_mm'], -sign * math.pi / 2)]
                low_y = min(point[1] for point in swept)
                high_y = max(point[1] for point in swept)
                band = wall_worktops.clip(footprint, [0, low_y], [0, 1], 0)
                band = wall_worktops.clip(band, [0, high_y], [0, -1], 0)
                self.assertTrue(band)
                gap = min(point[0] for point in band) - max(point[0] for point in swept)
                self.assertGreater(gap, self.source['mounting_gap_mm'])


if __name__ == '__main__':
    unittest.main()
