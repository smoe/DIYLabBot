import copy
import math
from pathlib import Path
import sys
import unittest
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from building_fleet_motion import action_path
from building_fleet_sight_roads import right_hand_road, selected_roads, circulation_route, _lift_lobby_lanes, _depot_door_lanes
from building_fleet_sight_roads import bay_departure_lane, bay_departure_points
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

    def test_complete_lift_lobby_crossings_use_separate_lanes(self):
        polygon = [[0., 0.], [3200., 0.], [3200., 3000.], [0., 3000.]]
        gates = [
            {'kind': 'open_boundary', 'areas': ['front', 'lobby'], 'centre_mm': [1600., 0.],
             'normal': [0., 1.], 'opening_width_mm': 3200.},
            {'kind': 'open_boundary', 'areas': ['lobby', 'rear'], 'centre_mm': [1600., 3000.],
             'normal': [0., -1.], 'opening_width_mm': 3200.}]
        bay = [[120., 1200.], [620., 1200.], [620., 1500.], [120., 1500.]]
        nav = SimpleNamespace(
            envelope=StraightHall.envelope, reserve=85., radius=StraightHall.radius,
            config=StraightHall.config, waiting_bay_polygons={'EG': [bay]},
            polygons={'EG': {'lobby': polygon}}, portals={'EG': gates},
            _straight_hits=lambda *args: [])
        inbound = [[1300., -1600.], [1200., -20.], [900., 1300.],
                   [1600., 1650.], [1050., 2900.], [1600., 4500.]]
        def refine(points, zones=(), markers=()):
            return _lift_lobby_lanes(nav,'EG',points,set(range(1,len(points)-1)),set(zones),set(markers))
        outward, out_map = refine(inbound,[1])
        back, back_map = refine(list(reversed(inbound)),[len(inbound)-2])
        self.assertEqual(outward[out_map[1]][1], inbound[1][1])
        self.assertEqual(back[back_map[-2]][1], inbound[1][1])
        self.assertEqual((outward[0],outward[-1]),(inbound[0],inbound[-1]))
        self.assertEqual((back[0],back[-1]),(inbound[-1],inbound[0]))
        # The bridges extend beyond both ends. On the entire straight crossing,
        # the transverse distance between the two physical sides is constant.
        lane1 = outward[out_map[1]][0]
        lane2 = back[back_map[-2]][0]
        self.assertGreater(lane1-lane2-nav.envelope['width_mm'], nav.reserve)
        self.assertEqual(refine(inbound,[1],[2])[0],inbound)
        halt = inbound[:3]
        self.assertEqual(refine(halt)[0],halt)  # Own waiting place inside the lobby.
        same_end = [inbound[0], *inbound[1:4], [2000., -1300.]]
        self.assertEqual(refine(same_end)[0],same_end)
        # A documented, connected through corridor is necessary for removing
        # a side trip. Retain the exact endpoint, bay, event and zone anchors.
        nav.polygons['EG']['front'] = [[0.,-2000.],[3200.,-2000.],[3200.,0.],[0.,0.]]
        for order in (same_end, list(reversed(same_end))):
            direct, mapping = refine(order)
            self.assertEqual(direct,[order[0],order[-1]])
            self.assertEqual([direct[mapping[k]] for k in (0,-1)],direct)
            self.assertEqual(refine(order,[2])[0],order)
            self.assertEqual(refine(order,markers=[2])[0],order)
        self.assertEqual(refine(halt)[0],halt)
        nav.polygons['EG']['front'] = [[0.,-2000.],[3200.,-2000.],[3200.,0.],
            [1720.,0.],[1720.,-1800.],[1540.,-1800.],[1540.,0.],[0.,0.]]
        self.assertEqual(refine(same_end)[0],same_end)
        nav._straight_hits = lambda *args: ['reserved_bay']
        nav.polygons['EG']['front'] = [[0.,-2000.],[3200.,-2000.],[3200.,0.],[0.,0.]]
        self.assertEqual(refine(same_end)[0],same_end)
        self.assertEqual(refine(inbound,[1])[0], inbound)

    def test_two_depot_door_lanes_keep_goals_and_the_shared_zone_boundary(self):
        nav, gate, points = self.depot_crossing()
        timed = [{'start_index': 0, 'end_index': 2, 'velocity_mm_s': 300.}]
        goal = {'point_index': 4, 'event': 'inspection_completed'}
        curves = []
        for sequence in (points, list(reversed(points))):
            selected, zones, events, caps = selected_roads(
                nav, 'EG', sequence, timed, [goal], [], [], {}, gate['opening'])
            cut = selected[zones[0]['end_index']]
            curves.append((cut, math.atan2(sequence[-1][1]-sequence[0][1], 0.)))
            self.assertEqual(cut[1], 0.)
            self.assertEqual(zones[0]['velocity_mm_s'], timed[0]['velocity_mm_s'])
            self.assertEqual(selected[events[0]['point_index']], sequence[-1])
            self.assertEqual((selected[0], selected[-1]), (sequence[0], sequence[-1]))
        separation = polygon_distance(*[footprint({'pose_mm': [*point, heading],
                        'footprint_mm': [512., 412.]}) for point, heading in curves])
        self.assertGreater(separation, nav.reserve)
        for centre, _ in curves:
            self.assertGreaterEqual(gate['opening_width_mm']/2 - abs(centre[0]) - 206., nav.reserve)

    @staticmethod
    def depot_crossing():
        gate = {'kind': 'door', 'opening': 'D0_013', 'centre_mm': [0., 0.],
                'normal': [0., -1.], 'approach_areas': ['depot', 'hall'],
                'approach_mm': [[0., 700.], [0., -700.]], 'opening_width_mm': 1170.}
        points = [[0., 3200.], [150., 1100.], [100., 0.], [100., -400.], [0., -2400.]]
        nav = SimpleNamespace(envelope=StraightHall.envelope, radius=StraightHall.radius, reserve=85.,
            config={**StraightHall.config, 'depot': {'areas': ['depot']}},
            portals={'EG': [gate]}, polygons={'EG': {
                'depot': [[-3000., 0.], [3000., 0.], [3000., 4000.], [-3000., 4000.]],
                'hall': [[-3000., -3500.], [3000., -3500.], [3000., 0.], [-3000., 0.]]}},
            _straight_hits=lambda *args: [])
        return nav, gate, points

    def test_narrow_blocked_or_anchored_depot_opening_keeps_its_original_route(self):
        nav, gate, points = self.depot_crossing()
        def refine(boundaries=(), events=()):
            return _depot_door_lanes(nav, 'EG', points, set(boundaries), set(events), gate['opening'])[0]
        self.assertNotEqual(refine([2]), points)
        self.assertEqual(refine(events=[1]), points)
        gate['opening_width_mm'] = 1000.
        self.assertEqual(refine(), points)
        gate['opening_width_mm'] = 1170.
        nav._straight_hits = lambda *args: ['door_leaf']
        self.assertEqual(refine(), points)
        nav._straight_hits = lambda level, a, b: ['occupied_home'] if a == points[0] else []
        def blocked(*args):
            raise ValueError('No connected route in the depot')
        nav._area_route = blocked
        self.assertEqual(refine(), points)
        nav._straight_hits = lambda *args: []
        nav.polygons['EG']['other'] = [[-300., 900.], [-270., 900.], [-270., 1200.], [-300., 1200.]]
        self.assertEqual(refine(boundaries=[1]), points)
        self.assertEqual(_depot_door_lanes(nav, 'EG', points, set(), set(), None)[0], points)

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


class BayDepartureLaneTests(unittest.TestCase):
    def setUp(self):
        self.lane = {'level': 'KG', 'waiting_slot': 1, 'circulation_area': 'hall',
                     'inspection_area': 'lab', 'wall_body': 'KG__Wall_east'}
        self.profile = {'patrol': {'traffic_policy': 'local_sight'}, 'bay_departure_lane': self.lane}
        wall = {'id': 'KG__Wall_east', 'level_id': 'KG', 'role': 'concept_storey_wall'}
        mesh = SimpleNamespace(scene={'groups': [wall], 'linear_tessellation_deflection_mm': 1.,
                                     'maximum_float32_error_mm': 0.},
                               bounds=lambda _: {'min': [3000., -500.], 'max': [3180., 1800.]})
        self.nav = SimpleNamespace(mesh=mesh, radius=328., reserve=85., navigation_margin_mm=4.,
                                   waits={'KG': [[0., -500., math.pi], [0., 500., math.pi]]},
                                   road_hubs={'KG': [0., 0.]}, _straight_hits=lambda *_: [],
                                   polygons={'KG': {'hall': [[-500., -1000.], [3000., -1000.],
                                                            [3000., 3000.], [-500., 3000.]]}})
        self.route = {'level': 'KG', 'points_mm': [[0., 0.], [50., 0.], [650., 200.], [1100., 1450.],
                                                   [1900., 2400.], [2000., 2600.]],
                      'bottleneck_spans': [{'start_index': 0, 'end_index': 1}],
                      'zone_segments': [{'start_index': 4, 'end_index': 5}]}
        self.own = {'level': 'KG', 'pose_mm_rad': self.nav.waits['KG'][1]}
        self.grants = {'waiting_place': {'status': 'granted', 'level': 'KG', 'role': 'start', 'slot': 1}}
        self.goal = {'kind': 'inspection_pass', 'level': 'KG', 'area': 'lab'}

    def propose(self):
        return bay_departure_points(self.nav, self.route, self.lane, self.own, self.grants, self.goal)

    def test_uses_inside_mesh_face_envelope_and_only_unmarked_road(self):
        self.assertEqual(bay_departure_lane(self.profile), self.lane)
        source = copy.deepcopy(self.route)
        result = self.propose()
        self.assertEqual(result, [*source['points_mm'][:2], [2582., 200.], [2582., 1450.], *source['points_mm'][4:]])
        self.assertEqual(self.route, source)
        self.route['resources'] = [{'start_index': 3, 'end_index': 4}]
        self.assertEqual(self.propose()[3:], source['points_mm'][3:])

    def test_requires_original_departure_grant_position_heading_and_target(self):
        for obj, key, value in [(self.grants['waiting_place'], 'slot', 0),
                                (self.grants['waiting_place'], 'role', 'destination'),
                                (self.own, 'pose_mm_rad', [0., 500., 0.]),
                                (self.own, 'pose_mm_rad', self.nav.waits['KG'][0]),
                                (self.goal, 'area', 'other'), (self.route, 'level', 'EG')]:
            with self.subTest(key=key, value=value):
                original = obj[key]
                obj[key] = value
                self.assertIs(self.propose(), self.route['points_mm'])
                obj[key] = original

    def test_no_remaining_width_or_unmarked_controls_rejects_a_selected_route(self):
        self.nav.mesh.bounds = lambda _: {'min': [250., -500.], 'max': [430., 1800.]}
        with self.assertRaisesRegex(ValueError, 'No clear width'):
            self.propose()
        self.nav.mesh.bounds = lambda _: {'min': [3000., -500.], 'max': [3180., 1800.]}
        self.route['zone_segments'] = [{'start_index': 2, 'end_index': 4}]
        with self.assertRaisesRegex(ValueError, 'no movable public connection'):
            self.propose()

    def test_missing_wall_wrong_policy_and_obstructed_segments_rejected(self):
        self.profile['patrol']['traffic_policy'] = 'reservation'
        with self.assertRaises(ValueError):
            bay_departure_lane(self.profile)
        self.nav._straight_hits = lambda *_: ['actual obstruction']
        with self.assertRaisesRegex(ValueError, 'straight clearance'):
            self.propose()
        self.nav.mesh.scene['groups'] = []
        with self.assertRaisesRegex(ValueError, 'Missing source wall'):
            self.propose()


if __name__ == '__main__':
    unittest.main()
