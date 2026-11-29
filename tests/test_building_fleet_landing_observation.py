"""Closed booked landing observations and anonymous foreground in the synthetic fleet."""
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from building_fleet_runner import WorldRunner
from building_fleet_services import ResourceServices
from building_fleet_sim import SegmentIndex, SensorWorld
import test_building_fleet_sight_control as sight_fixtures


class LandingObservationTests(unittest.TestCase):
    def setUp(self):
        world = WorldRunner.__new__(WorldRunner)
        world.sight_driving = True
        world.booked_landing_observers = frozenset({'BF02'})
        world.resources = ResourceServices({}, {'EG': [[0, 0]], 'KG': [[0, 0]]})
        booking = world.resources.book_mission('BF02', 'mission-2', 'EG', 'KG', 0.)
        port = {'id': 'EG-in', 'level_id': 'EG', 'side': 'inward'}
        world.planner = SimpleNamespace(ports={'EG': port})
        world.nav = SimpleNamespace(level_z={'KG': -4250., 'EG': 0.})
        self.terminal = {'kind': 'lift_wait', 'level': 'EG', 'slot': 0, 'mission_id': 'mission-2',
                         'booking_id': booking['booking_id'], 'to_level': 'KG'}
        world.vehicles = {'BF02': {'level': 'EG', 'aboard': False,
                                   'action': {'level': 'EG', 'terminal': self.terminal}}}
        world.sensor = {'stale_after_s': .45, 'latency_s': .05, 'range_mm': 12000.}
        self.snapshot = {'time_s': 1., 'level': 'KG', 'door_open_fraction': 1., 'phase': 'boarding'}
        world.lift = SimpleNamespace(ports={port['id']: port}, phase_started=0., snapshot=lambda: self.snapshot)
        self.fk = {'leaf-low': 0., 'leaf-high': 0.}
        world.lift_values = lambda sample, *, door_ids: {k:self.fk[k] for k in door_ids if k in self.fk}
        # Two finite leaves with the real 4-mm seam, plus its visible end face.
        self.segments = [((1000., -500.), (1000., -2.)), ((1000., 2.), (1000., 500.)),
                         ((1000., 2.), (1018., 2.))]
        world.closed_landing_surfaces = {port['id']: (self.fk.copy(), SegmentIndex(self.segments))}
        world.landing_observations = {}
        self.world = world

    def capture(self):
        self.world.capture_landing_observation('BF02', 1., self.snapshot.copy())
        self.snapshot['time_s'] = 1.1

    def match(self):
        return self.world.own_closed_landing_return('BF02', 1., 1.1)

    def test_only_measured_finite_first_returns_at_the_covered_times(self):
        self.capture()
        match = self.match()
        self.assertEqual(set(match.observation), {'mission_id','booking_id','slot','port_id','state',
                                                 'captured_s','confirmed_s','valid_until_s','matched_returns'})
        pose = [0.,0.,0.]
        for local in ((100.,1000.),(-100.,1000.),(2.,1009.)):
            self.assertTrue(match(pose, local, 1., 1.1), local)
        for local in ((100.,999.999),(100.,1000.001),(0.,1000.),(0.,1030.),(501.,1000.)):
            self.assertFalse(match(pose, local, 1., 1.1), local)
        self.assertFalse(match(pose, (100.,1000.), .9, 1.1))
        self.assertFalse(match(pose, (100.,1000.), 1., 1.2))

    def test_absent_profile_opt_in_cannot_disclose_a_port(self):
        del self.world.booked_landing_observers
        self.capture()
        self.assertIsNone(self.match())
        self.world.booked_landing_observers = frozenset({'BF01'})
        self.assertIsNone(self.match())

    def test_both_measured_leaves_and_both_timestamps_are_required(self):
        self.assertIsNone(self.match())
        self.fk['leaf-high'] = 1.
        self.capture()
        self.fk['leaf-high'] = 0.
        self.assertIsNone(self.match())
        self.snapshot['time_s'] = 1.
        self.capture()
        self.assertIsNotNone(self.match())
        del self.fk['leaf-low']
        self.assertIsNone(self.match())
        self.fk['leaf-low'] = 0.
        self.world.lift.phase_started = 1.05
        self.assertIsNone(self.match())
        self.world.lift.phase_started = 0.
        self.assertIsNone(self.world.own_closed_landing_return('BF02', 1., 1.04))
        self.snapshot['time_s'] = 1.46
        self.assertIsNone(self.world.own_closed_landing_return('BF02', 1., 1.46))
        self.snapshot.update(time_s=1., level='EG', phase='opening_pickup', door_open_fraction=0.)
        self.capture()
        self.snapshot.update(phase='idle')
        self.assertIsNone(self.match())

    def test_owner_mission_booking_slot_and_ground_approach_are_rechecked(self):
        self.capture()
        for key, value in [('mission_id','other'),('booking_id','other'),('slot',1),
                           ('kind','capacity_wait'),('level','KG'),('to_level','EG')]:
            with self.subTest(key=key), patch.dict(self.terminal, {key:value}):
                self.assertIsNone(self.match())
        with patch.dict(self.world.vehicles['BF02'], {'aboard':True}):
            self.assertIsNone(self.match())
        with patch.dict(self.world.vehicles['BF02']['action'], {'lift_phase':{'kind':'boarding'}}):
            self.assertIsNone(self.match())
        with patch.dict(self.world.resources.wait_owners, {('EG',0):'BF03'}):
            self.assertIsNone(self.match())

    def test_latest_used_observation_is_visible_only_in_current_owned_diagnostics(self):
        from building_fleet_patrol import PatrolWorldRunner
        self.capture()
        match = self.match()
        self.assertFalse(match([0.,0.,0.], (20.,900.), 1., 1.1))
        self.assertEqual(match.observation['matched_returns'],0)
        self.assertTrue(match([0.,0.,0.], (20.,1000.), 1., 1.1))
        world = self.world
        world._last_control_start_s = 1.1
        world.now = 1.2
        world.departures = None
        world.dispatcher = SimpleNamespace(vehicle_jobs={})
        world.vehicles['BF02'].update(driver=SimpleNamespace(now=1.2,mode='driving'),
                                      z_mm=0.,pose_mm_rad=[0.,0.,0.],phase='driving')
        world.decision = {'BF02': {'own_landing_observation':match.observation}}
        visible = PatrolWorldRunner._states(world)[0]['own_landing_observation']
        self.assertEqual(visible['matched_returns'],1)
        self.assertIsNot(visible,match.observation)
        self.assertNotIn('own_landing_observation',PatrolWorldRunner._states(world,diagnostics=False)[0])
        with patch.dict(self.terminal, {'booking_id':'other'}):
            self.assertNotIn('own_landing_observation',PatrolWorldRunner._states(world)[0])
        world._last_control_start_s = 1.2
        self.assertNotIn('own_landing_observation',PatrolWorldRunner._states(world)[0])

    def test_scan_queue_delivers_only_anonymous_vectors_after_capture(self):
        world = self.world
        world.world = SensorWorld({'range_mm':12000., 'angular_step_deg':.36}, {'EG':self.segments})
        world.scan_queue = []
        world.scan_serial = 0
        world.evidence = None
        row = {'level':'EG','z_mm':0.,'floor_z_mm':0.,'aboard':False,
               'pose_mm':[0.,0.,0.], 'footprint_mm':[512.,412.]}
        self.snapshot.update(z_mm=-4250., doors_open=True)
        world.capture_scans({'BF02':row},1.,self.snapshot)
        delivery,_,identity,scan = world.scan_queue[0]
        self.assertEqual((delivery,identity,set(scan)), (1.05,'BF02',{'captured_s','returns_local_mm'}))
        self.snapshot['time_s'] = delivery
        self.assertIsNotNone(world.own_closed_landing_return(identity,scan['captured_s'],delivery))

    def test_real_anonymous_peer_in_front_remains_an_obstacle(self):
        self.capture()
        match = self.match()
        scanner = SensorWorld({'range_mm':12000., 'angular_step_deg':.36}, {'EG':self.segments})
        row = {'level':'EG','z_mm':0.,'floor_z_mm':0.,'aboard':False,'footprint_mm':[512.,412.]}
        own = {**row,'pose_mm':[0.,0.,0.]}
        lift = {'level':'KG','z_mm':-4250.,'doors_open':False}
        ray = lambda scan: next(v for v in scan['returns_local_mm'] if v[1]>0 and 0.05<v[0]/v[1]<0.06)
        clear = scanner.scan('BF02',{'BF02':own},1.,lift)
        self.assertTrue(match(own['pose_mm'],ray(clear),1.,1.1))
        peer = {**row,'pose_mm':[600.,0.,0.]}
        occupied = scanner.scan('BF02',{'BF02':own,'BF03':peer},1.,lift)
        self.assertFalse(match(own['pose_mm'],ray(occupied),1.,1.1))
        # The closed door itself must still bound the forward stopping path.
        sight_fixtures.SightControlTests.setUpClass()
        car = sight_fixtures.SightControlTests().stationary_observer()
        gap,reason = car._observed_gap(clear,1.1,match)
        self.assertEqual(reason,'local_obstacle')
        self.assertLess(gap,1000.)
        near,_ = car._observed_gap(occupied,1.1,match)
        self.assertLess(near,gap)


if __name__ == '__main__':
    unittest.main()
