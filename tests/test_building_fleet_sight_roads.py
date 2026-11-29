import copy
import math
from pathlib import Path
import sys
import unittest
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from building_fleet_motion import action_path
from building_fleet_sight_roads import right_hand_road, selected_roads, circulation_route
from building_fleet_sim import footprint, polygon_distance


class StraightHall:
    envelope = {'width_mm': 412., 'length_mm': 512.}
    radius = math.hypot(206, 256)
    reserve = 85.
    config = {'geometry': {'localization_tolerance_mm': 10.}}

    def __init__(self, bottom, top):
        self.bottom, self.top = bottom, top

    def _straight_hits(self, level, start, end):
        yaw = math.atan2(end[1]-start[1], end[0]-start[0])
        half = abs(math.sin(yaw)) * (256+self.reserve) + abs(math.cos(yaw)) * (206+self.reserve)
        return min(start[1], end[1])-half < self.bottom or max(start[1], end[1])+half > self.top


class SightRoadTest(unittest.TestCase):
    def road(self, nav, reverse=False):
        points = [[0., 0.], [4000., 0.], [8000., 0.], [12000., 0.]]
        if reverse:
            points.reverse()
        source = dict(level='EG', points_mm=points, zone_segments=[
            {'start_index': 1, 'end_index': 2, 'velocity_mm_s': 300}])
        original = copy.deepcopy(source)
        result = right_hand_road(nav, source)
        self.assertEqual(source, original)
        self.assertEqual(result['points_mm'][0], points[0])
        self.assertEqual(result['points_mm'][-1], points[-1])
        self.assertFalse(any(nav._straight_hits('EG', a, b)
                             for a, b in zip(result['points_mm'], result['points_mm'][1:])))
        zone, = result['zone_segments']
        self.assertEqual(zone['velocity_mm_s'], 300)
        self.assertEqual(result['points_mm'][zone['start_index']][0], points[1][0])
        self.assertEqual(result['points_mm'][zone['end_index']][0], points[2][0])
        return result

    def test_opposite_directions_pass_when_the_centreline_hugs_one_wall(self):
        nav = StraightHall(-300., 1600.)
        vehicles = []
        for opposite in (False, True):
            road = self.road(nav, opposite)
            path = action_path({'points_mm': road['points_mm'], 'corner_trim_mm': 250})
            pose, *_ = path.pva(path.length/2, 1., 0.)
            vehicles.append(footprint({'pose_mm': pose, 'footprint_mm': [512., 412.]}))
        self.assertGreater(polygon_distance(*vehicles), nav.reserve)

    def test_narrow_single_file_hall_keeps_the_original_static_route(self):
        nav = StraightHall(-400., 400.)
        for opposite in (False, True):
            result = self.road(nav, opposite)
            self.assertEqual(len(result['points_mm']), 4)
            self.assertTrue(all(point[1] == 0. for point in result['points_mm']))


    def test_private_inspection_and_its_marker_keep_their_position(self):
        nav = StraightHall(-1000., 1000.)
        public = {'level': 'EG', 'points_mm': [[0., 0.], [7000., 0.], [12000., 0.]],
                  'zone_segments': []}
        original = [[-1000., 0.], *public['points_mm'], [12000., 900.], [11500., 900.]]
        zones = [{'start_index': 2, 'end_index': 4, 'velocity_mm_s': 300}]
        marks = [{'point_index': 4, 'event': 'inspection_completed', 'mission_id': 'mission-3'}]
        caps = [{'point_index': 5, 'trim_mm': 15.}]
        cache = {}
        args = (nav, 'EG', original, zones, marks, caps, [public], cache)
        points, limits, events, corners = selected_roads(*args)
        self.assertEqual(events[0]['mission_id'], 'mission-3')
        self.assertEqual(points[events[0]['point_index']], original[4])
        self.assertEqual(points[corners[0]['point_index']], original[5])
        self.assertEqual(points[limits[0]['end_index']], original[4])
        self.assertEqual((points[0], points[-1]), (original[0], original[-1]))
        self.assertEqual(len(cache), 1)
        self.assertEqual(selected_roads(*args), (points, limits, events, corners))

    def test_doorway_keeps_its_zone_boundary_without_a_millimetre_double_bend(self):
        nav = StraightHall(-3000., 3000.)
        points = [[0., 0.], [1000., 0.], [1600., 450.], [1601., 450.4],
                  [2050., 1550.], [3050., 1550.]]
        route = {'level': 'EG', 'points_mm': points, 'zone_segments': []}
        cache = {('EG', tuple(points[0]), tuple(points[-1])): route}
        zones = [{'start_index': 1, 'end_index': 2, 'velocity_mm_s': 300}]
        crossing = {'point_index': 2, 'event': 'door_passed'}
        caps = [{'point_index': 4, 'maximum_trim_mm': 125.}]
        def selected(marks):
            return selected_roads(nav, 'EG', points, zones, marks, caps, [route], cache)
        new, limits, events, corners = selected([crossing])
        self.assertEqual(new, [*points[:3], *points[4:]])
        self.assertEqual((limits, events), (zones, [crossing]))
        self.assertEqual(new[corners[0]['point_index']], points[4])
        curve = action_path({'points_mm': new, 'corner_trim_mm': 250, 'corner_trim_caps': corners})
        self.assertGreater(min(piece['weight'] for piece in curve.pieces), 10.)
        marked = {'point_index': 3, 'event': 'inspection_completed'}
        self.assertEqual(selected([crossing, marked])[0], points)
        nav._straight_hits = lambda level, start, end: start == points[2] and end == points[4]
        self.assertEqual(selected([crossing])[0], points)

    def test_connected_single_file_doors_form_a_one_way_room_circuit(self):
        level = 'EG'
        a, b = [5500., 1500.], [10000., 1500.]
        outside = [0., 5500.]
        portal = {'opening': 'D_AB', 'areas': ['A', 'B']}
        nav = SimpleNamespace(
            portals={level: [portal]},
            polygons={level: {'A': [[4000, 0], [8000, 0], [8000, 4000], [4000, 4000]],
                              'B': [[8000, 0], [12000, 0], [12000, 4000], [8000, 4000]]}},
            inspections={(level,'A'): {'points_mm': [a]}, (level,'B'): {'points_mm': [b]}},
            config={'motion': {'zone_velocity_mm_s': 300}},
            _portal=lambda *args: {'points_mm': [[7600., 2000.], [8400., 2000.]]},
            _straight_hits=lambda *args: [])
        policy = {'rooms': ['A','B'], 'entry_room': 'A', 'exit_room': 'B',
                  'connector_opening': 'D_AB'}
        def route(level, start, end):
            inside = start if end == outside else end
            x = inside[0]
            points = [outside, [x,5500.], [x,4000.], [x,3000.], inside]
            if end == outside:
                points = list(reversed(points))
            return {'level': level, 'points_mm': points, 'zone_segments': []}
        graph = SimpleNamespace(route=route)
        for start, end, door in ((outside,b,5500.), (a,outside,10000.)):
            raw = route(level, start, end)
            new = circulation_route(nav, graph, raw, policy)
            points = new['points_mm']
            self.assertEqual((points[0],points[-1]), (start,end))
            self.assertEqual([p[0] for p in points if p[1] == 4000.], [door])
            self.assertIn([7600.,2000.], points)
            self.assertIn([8400.,2000.], points)
            self.assertTrue(new['zone_segments'])


if __name__ == '__main__':
    unittest.main()
