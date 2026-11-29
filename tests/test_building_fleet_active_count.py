"""Live selection changes occupants, never the reference map or its proof scope."""
import copy
import json
import math
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import building_fleet_browser_runtime as browser
import building_fleet_model as model
from building_fleet_missions import MissionPlanner
from building_fleet_patrol import PatrolWorldRunner
from building_fleet_runtime_cache import _outward_home, _separated_home_slots, bind_active_fleet
from building_fleet_services import cabin_lanes
import run_building_fleet_patrol as local


def prepared_map(source):
    """Small scan-only fixture; no native or motion qualification is asserted."""
    envelope = {'length_mm': 512, 'width_mm': 412, 'height_mm': 700,
                'radius_mm': math.hypot(256, 206)}
    homes = {'BF%02d' % i: {'level': 'EG', 'area': 'R0_004' if i <= 2 else 'R0_013',
        'slot': i - 1 if i <= 2 else i - 3, 'pose_mm_rad': [3000. * i, 0. if i <= 2 else 20000., 0.],
        'departure_xy_mm': [3000. * i + 1000., 0. if i <= 2 else 20000.],
        'arrival_xy_mm': [3000. * i - 1000., 0. if i <= 2 else 20000.]}
        for i in range(1, 21)}
    port = {'id': 'EG-inward', 'level_id': 'EG', 'z_mm': 0., 'active': True,
            'side': 'inward', 'plane_x_mm': -50000., 'door_object_ids': []}
    interior = {'min': [0., 0., 0.], 'max': [2000., 2000., 2200.]}
    elevator = {'object_id': 'Lift', 'ports': [port], 'speed_mm_s': 1000.,
                'reference_level': 'EG', 'reference_z_mm': 0.,
                'cabin_bounds_mm': interior}
    nav = SimpleNamespace(config=source, homes=homes, envelope=envelope,
        radius=envelope['radius_mm'], height=720., reserve=85., navigation_margin_mm=1.,
        level_z={'EG': 0.}, waits={'EG': [[-10000., 0., 0.], [-10000., 1000., 0.]]},
        cabin_interior_mm=interior, mesh=SimpleNamespace(manifest={
            'elevator': elevator, 'objects': []}),
        portals={'EG': [{'kind': 'door', 'opening': 'D0_013', 'approach_areas': ['R0_013', 'C0_South']}]},
        polygons={'EG': {'R0_004': [[0., -2000.], [9000., -2000.],
                    [9000., 2000.], [0., 2000.]],
            'R0_013': [[6000., 18000.], [64000., 18000.],
                    [64000., 22000.], [6000., 22000.]]}})
    graph = SimpleNamespace(navigation=nav, sealed=True, centreline={'fixture': 'unchanged'})
    aliases = {('EG', 'R0_004'): 'A', ('EG', 'R0_013'): 'B'}
    catalog = SimpleNamespace(nav=nav, room_alias=aliases, canonical={'A': 'A', 'B': 'B'},
                              resources={'A': 'room', 'B': 'room'})
    states = {identity: {'queue': [], 'seen': {}, 'completed': set(), 'active': None,
        'terminal': None, 'done': False, 'requested': False, 'admission_deferred': False,
        'home_confirmation': None} for identity in homes}
    planner = SimpleNamespace(source=source, nav=nav, graph=graph, states=states,
        port_paths=SimpleNamespace(nav=nav),
        cabin_lanes_override=cabin_lanes(interior, [512, 412], 250., maximum=2))
    class Geometry:
        def __init__(self):
            self.nav = nav
        def __call__(self, *_):
            return {'passed': True, 'scope': 'fixture only'}
    return {'nav': nav, 'graph': graph, 'catalog': catalog,
            'planner': planner, 'geometry_checks': Geometry()}


class ActiveFleetTests(unittest.TestCase):
    def setUp(self):
        self.source = model.load()
        self.profile = local.load_profile()

    def untimed_profile(self):
        profile = copy.deepcopy(self.profile)
        profile.pop('timing')
        profile.pop('bay_departure_lane', None)
        profile.pop('ground_room_circulation', None)
        profile.pop('ground_depot_passing_opening', None)
        profile.pop('ground_depot_approaches', None)
        profile.pop('booked_landing_observers', None)
        profile['patrol'].pop('traffic_policy', None)
        for route in ('ground_boarding', 'ground_boarding_alternate', 'foyer_wait_approach', 'basement_alighting',
                      'basement_departure', 'basement_return'):
            profile['patrol'].pop(route, None)
        return profile

    def test_source_is_still_twenty_and_current_profile_explicitly_selects_six(self):
        self.assertEqual((self.source['fleet']['count'], self.source['depot']['slots']), (20, 20))
        self.assertEqual(self.profile['vehicle_count'], 6)
        self.assertEqual(model.active_vehicle_ids(self.source, self.profile),
                         tuple('BF%02d' % i for i in range(1, 7)))
        legacy = self.untimed_profile()
        legacy.pop('vehicle_count')
        with patch.object(local.model, 'read_json', return_value=legacy):
            self.assertEqual(local.load_profile(), legacy)
        expected = tuple('BF%02d' % i for i in range(1, 21))
        self.assertEqual(model.active_vehicle_ids(self.source, legacy), expected)
        explicit = {**legacy, 'vehicle_count': 20}
        self.assertEqual(model.active_vehicle_ids(self.source, explicit), expected)

    def test_bad_counts_fail_in_both_normal_profile_validators(self):
        for count in (True, 6., None, 0, 1, 5, 7, 21, '6'):
            with self.subTest(count=count):
                value = {**self.profile, 'vehicle_count': count}
                with self.assertRaises(ValueError):
                    model.active_vehicle_ids(self.source, value)
                with patch.object(local.model, 'read_json', return_value=value):
                    with self.assertRaises(ValueError):
                        local.load_profile()

    def test_active_adapter_preserves_static_geometry_and_original_home_bytes(self):
        original = prepared_map(self.source)
        before = copy.deepcopy(original['nav'].homes)
        active = bind_active_fleet(original, self.source, self.profile)
        expected = set(model.active_vehicle_ids(self.source, self.profile))
        self.assertEqual(set(active['nav'].homes), expected)
        self.assertEqual(set(active['planner'].states), expected)
        occupied = list(active['nav'].homes.values())
        source_slots = {json.dumps(slot) for slot in before.values()}
        self.assertEqual(len({json.dumps(slot) for slot in occupied}), len(expected))
        self.assertTrue(all(json.dumps(slot) in source_slots for slot in occupied))
        self.assertGreater(len({slot['area'] for slot in occupied}), 1)
        self.assertEqual(original['nav'].homes, before)
        self.assertEqual(len(original['planner'].states), 20)
        self.assertIs(active['nav'].config, self.source)
        self.assertIs(active['nav'].mesh, original['nav'].mesh)
        self.assertIs(active['nav'].polygons, original['nav'].polygons)
        self.assertIs(active['graph'].centreline, original['graph'].centreline)
        self.assertIs(active['graph'].navigation, active['nav'])
        self.assertIs(active['catalog'].nav, active['nav'])
        self.assertIs(active['planner'].nav, active['nav'])
        self.assertEqual(active['planner'].depot_approaches, {
            'depot_area': 'R0_013', 'inner_approach_slot': 6, 'opening': 'D0_013', 'outer_circulation_area': 'C0_South'})
        self.assertIs(active['planner'].port_paths.nav, active['nav'])
        self.assertIs(active['geometry_checks'].nav, active['nav'])
        active['nav'].homes['BF01']['pose_mm_rad'][0] = -1
        self.assertEqual(original['nav'].homes, before)

    def test_depot_approach_requires_an_existing_room_local_slot_before_selection(self):
        original = prepared_map(self.source)
        for area, slot in (('R0_013', 19), ('R0_004', 2)):
            profile = {**self.profile, 'ground_depot_approaches': {'depot_area': area, 'inner_approach_slot': slot}}
            with self.subTest(area=area, slot=slot), self.assertRaisesRegex(ValueError, 'full reference home map'):
                bind_active_fleet(original, self.source, profile)

        active = bind_active_fleet(original, self.source, self.profile)
        occupied = {(h['area'], h['slot']) for h in active['nav'].homes.values()}
        slot = next(h['slot'] for h in original['nav'].homes.values()
                    if h['area'] == 'R0_013' and ('R0_013', h['slot']) not in occupied)
        profile = {**self.profile, 'ground_depot_approaches': {'depot_area': 'R0_013', 'inner_approach_slot': slot}}
        rebound = bind_active_fleet(original, self.source, profile)
        self.assertEqual(rebound['planner'].depot_approaches['inner_approach_slot'], slot)
        self.assertEqual(rebound['nav'].homes, active['nav'].homes)

    def test_each_approach_can_be_selected_independently(self):
        for selector in ({'inner_approach_slot': 6}, {'outer_circulation_area': 'C0_South'}):
            approach = {'depot_area': 'R0_013', **selector}
            with self.subTest(approach=approach):
                active = bind_active_fleet(prepared_map(self.source), self.source,
                                           {**self.profile, 'ground_depot_approaches': approach})
                self.assertEqual(active['planner'].depot_approaches, {**approach, 'opening': 'D0_013'})

    def test_outer_approach_is_bound_to_the_opposite_side_of_the_source_door(self):
        prepared = prepared_map(self.source)
        for corridor, opening in (('C0_North', 'D0_013'), ('C0_South', 'D0_999')):
            approach = {**self.profile['ground_depot_approaches'], 'outer_circulation_area': corridor}
            profile = {**self.profile, 'ground_depot_approaches': approach, 'ground_depot_passing_opening': opening}
            with self.subTest(corridor=corridor, opening=opening), self.assertRaisesRegex(ValueError, 'actual corridor'):
                bind_active_fleet(prepared, self.source, profile)

    def test_sight_home_selection_separates_complete_lanes_and_breaks_ties_stably(self):
        # The most distant parking centre lies behind the first departure;
        # the parallel lanes to the left and right leave more usable space.
        homes = {key: {'arrival_xy_mm': [x, y - 2000.], 'pose_mm_rad': [x, y, math.pi / 2],
                       'departure_xy_mm': [x, y + 2000.]}
                 for key, x, y in [('A', 0., 0.), ('B', 0., 3000.),
                                   ('C', 1500., 0.), ('D', -1500., 0.)]}
        self.assertEqual(_separated_home_slots(homes, 2), ['A', 'C'])
        self.assertEqual(_separated_home_slots(dict(reversed(homes.items())), 2), ['A', 'C'])

    def test_two_parking_rows_keep_their_own_departure_and_arrival_aisles(self):
        homes = {key: {'arrival_xy_mm': [x, y - 1000.], 'pose_mm_rad': [x, y, math.pi / 2],
                       'departure_xy_mm': [x, y + 1000.]}
                 for key, x, y in [('A', 0., 0.), ('B', 0., 2500.), ('C', 1000., 0.)]}
        self.assertEqual(_separated_home_slots(homes, 2), ['A', 'B'])

    def test_through_bay_faces_its_shorter_verified_exit_and_returns_to_the_same_centre(self):
        home = {'level': 'EG', 'pose_mm_rad': [0., 0., math.pi / 2],
                'arrival_xy_mm': [0., -1000.], 'departure_xy_mm': [0., 1000.],
                'aisle_loop_mm': [[-600., -1000.], [600., -1000.], [600., 1000.],
                                  [-600., 1000.], [-600., -1000.]]}
        original = copy.deepcopy(home)
        hub = (0., -5000.)
        graph = SimpleNamespace(hubs={'EG': hub}, centreline={
            ('EG', (0., -1000.), hub): {'points_mm': [[0., -1000.], hub]},
            ('EG', (0., 1000.), hub): {'points_mm': [[0., 1000.], [-600., 1000.], [-600., -1000.], hub]}})
        outgoing = _outward_home(home, graph)
        self.assertEqual(outgoing['pose_mm_rad'], [0., 0., -math.pi / 2])
        self.assertEqual(outgoing['departure_xy_mm'], original['arrival_xy_mm'])
        self.assertEqual(outgoing['arrival_xy_mm'], original['departure_xy_mm'])
        self.assertEqual(_outward_home(outgoing, graph), outgoing)
        self.assertEqual(home, original)

    def test_sight_start_and_confirmed_return_reference_the_same_checked_slot(self):
        active = bind_active_fleet(prepared_map(self.source), self.source, self.profile)
        homes = active['nav'].homes
        planner = MissionPlanner.__new__(MissionPlanner)
        planner.__dict__.update(vars(active['planner']))
        for identity, home in homes.items():
            own = {'vehicle_id': identity, 'home': True, 'level': home['level'],
                   'pose_mm_rad': list(home['pose_mm_rad'])}
            self.assertTrue(planner._home_observed(own))
            mission = {'mission_id': 'return-' + identity, 'vehicle_id': identity,
                       'assigned_s': 0., 'goal': {'kind': 'home', **home}}
            self.assertTrue(planner.receive_assignment(identity, mission))
            other = next(slot for slot in homes.values() if slot != home)
            self.assertFalse(planner._home_observed({**own, 'pose_mm_rad': other['pose_mm_rad']}))
            with self.assertRaisesRegex(ValueError, 'own source home'):
                planner.receive_assignment(identity, {**mission, 'mission_id': 'wrong-' + identity,
                    'goal': {'kind': 'home', **other}})

    def test_legacy_reduced_profile_preserves_original_identity_to_home_mapping(self):
        original = prepared_map(self.source)
        active = bind_active_fleet(original, self.source, self.untimed_profile())
        for identity, home in active['nav'].homes.items():
            self.assertEqual(home, original['nav'].homes[identity])

    def test_explicit_and_legacy_twenty_use_original_context_without_new_assumptions(self):
        original = prepared_map(self.source)
        # A historical state remains untouched; this selection is not a restart.
        original['planner'].states['BF20']['active'] = {'mission_id': 'existing'}
        for count in (None, 20):
            profile = self.untimed_profile()
            if count is None:
                profile.pop('vehicle_count')
            else:
                profile['vehicle_count'] = count
            self.assertIs(bind_active_fleet(original, self.source, profile), original)

    def test_six_cannot_hide_missing_homes_or_drop_an_existing_commitment(self):
        for mutate in (lambda p: p['nav'].homes.pop('BF20'),
                       lambda p: p['planner'].states['BF20'].update(requested=True),
                       lambda p: p['planner'].states['BF07']['queue'].append({'mission_id': 'old'})):
            original = prepared_map(self.source)
            mutate(original)
            with self.assertRaises(ValueError):
                bind_active_fleet(original, self.source, self.profile)

    def test_real_world_scan_loop_contains_only_active_occupants_and_received_cameras(self):
        for count in (6, 20):
            with self.subTest(count=count):
                prepared = prepared_map(self.source)
                profile = self.profile if count == 6 else {**self.untimed_profile(), 'vehicle_count': 20}
                engine = PatrolWorldRunner(self.source, prepared['nav'], prepared['graph'],
                    prepared['catalog'], prepared['planner'], profile,
                    geometry_checker=prepared['geometry_checks'],
                    scan_geometry=({'EG': []}, {(): [], ('inward',): []},
                                   {('EG', ()): [], ('EG', ('inward',)): []}),
                    zone_regions={'EG': []})
                expected = set(model.active_vehicle_ids(self.source, profile))
                self.assertEqual(set(engine.vehicles), expected)
                self.assertEqual(set(engine.truth()), expected)
                self.assertEqual(set(engine.dispatcher.homes), expected)
                self.assertEqual(set(engine.depot_maps), set() if engine.sight_driving else expected)
                self.assertEqual(set(engine.planner.states), expected)
                self.assertEqual(set(engine.geometry_checker.nav.homes), expected)
                self.assertEqual(len(prepared['nav'].homes), 20)
                if not engine.sight_driving:
                    engine.depot_maps['BF03'].set_own_grant({'status': 'granted', 'resource': 'B'})
                matches = engine.static_return('EG', identity='BF03')
                # An inactive source slot is available space, not a known
                # occupied surface that may hide an anonymous return.
                origin = prepared['nav'].homes['BF03']['pose_mm_rad']
                at = prepared['nav'].homes['BF07']['pose_mm_rad'][0] - 256.
                self.assertEqual(matches(origin, [0., at - origin[0]]), count == 20)
                # No mission or native geometry is mocked as qualified. The
                # actual scanner, observation latency, radio and camera scenes
                # still run, while assignments are held outside this fixture.
                engine.idle_action = lambda identity: None
                for _ in range(23):
                    engine.step()
                snapshot = engine.snapshot()
                self.assertEqual(snapshot['vehicle_count'], count)
                self.assertEqual({s['id'] for s in snapshot['states']}, expected)
                self.assertEqual({f['vehicle_id'] for f in snapshot['camera_frames']}, expected)
                self.assertTrue(snapshot['startup_ready'])
                scans_per_vehicle = 23*4 if count==6 else len(range(0,23,engine.scan_step))
                self.assertEqual(engine.world.scans, count*scans_per_vehicle)
                for frame in snapshot['camera_frames']:
                    self.assertEqual({s['id'] for s in frame['states']}, expected)
                self.assertEqual({t['vehicle_id'] for t in snapshot['executed_window']['trajectories']}, expected)
                self.assertEqual({m['vehicle_id'] for m in engine.control_room.messages}, expected)

    def test_background_worker_refuses_inactive_requests_before_any_route_computation(self):
        context = bind_active_fleet(prepared_map(self.source), self.source, self.profile)
        context.update(source=self.source, source_binding='current-source')
        old = browser._planner_context
        browser._planner_context = context
        self.addCleanup(setattr, browser, '_planner_context', old)
        for kind in ('full_route', 'continuation', 'route_interval'):
            request = {'kind': kind, 'vehicle_id': 'BF07',
                       'source_binding': 'current-source'}
            with self.subTest(kind=kind):
                with self.assertRaisesRegex(ValueError, 'inactive vehicle'):
                    browser.prepare_job(json.dumps(request))

    def test_browser_planner_uses_the_same_active_map_as_the_world(self):
        prepared = prepared_map(self.source)
        config = {'fixture': 'same-profile'}
        old = browser._planner_context
        browser._planner_context = None
        self.addCleanup(setattr, browser, '_planner_context', old)
        with patch.object(browser, '_configuration', return_value=(
                {'static_runtime_cache': 'fixture-cache'}, self.source, self.profile, {})), \
                patch('building_fleet_runtime_cache.restore', return_value=prepared):
            ready = json.loads(browser.boot_planner(json.dumps(config)))
        self.assertEqual(ready, {'status': 'ready', 'vehicle_count': 6})
        self.assertIs(browser._planner_context['sight_driving'], True)
        self.assertEqual(set(browser._planner_context['nav'].homes),
                         set(model.active_vehicle_ids(self.source, self.profile)))
        self.assertEqual(len(prepared['nav'].homes), 20)


if __name__ == '__main__':
    unittest.main()
