"""Replay the observed KG encounter with the checked native map and real local sight."""
import argparse
import copy
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import building_fleet_model as model
import tr01_floor_motion as floor
from building_fleet_background import BackgroundPreparation, _caps, _geometry
from building_fleet_browser_runtime import _make_engine, _memoized_roots
from building_fleet_control import Controller, source_perception_limit
from building_fleet_motion import action_path, compile_motion
from building_fleet_runner import ResourceGate
from building_fleet_services import LiftService
from run_building_fleet_patrol import load_profile

# Rounded odometry before the paths differ, from the original native six-car run at 464 s.
# Both replay controllers start from rest with a fresh raw scan history.
START = {'BF01': (0, 'K0_009', 18799.5, [14315.4, 19181.2]),
         'BF02': (1, 'K0_012', 955.1, [13524.8, 16044.1])}


def replay(cache, reference):
    profile = load_profile()
    if reference:
        del profile['bay_departure_lane']
    engine = _make_engine({'static_runtime_cache': cache}, model.load(), profile, lambda _: None)
    engine.lift = LiftService(engine.nav.mesh.manifest['elevator'], engine.lift.door_duration,
                              engine.lift.lanes, initial_level='KG', navigation=engine.nav.mesh.manifest['navigation'])
    for who, (slot, area, _, _) in START.items():
        mission = 'mission-' + str(slot + 1)
        booking = engine.resources.book_mission(who, mission, 'EG', 'KG', 0.)
        goal = next(g for g in engine.source['missions']['targets'] if g['level'] == 'KG' and g['area'] == area)
        engine.planner.receive_assignment(who, {'mission_id': mission, 'vehicle_id': who, 'source_level': 'EG',
                                               'booking_id': booking['booking_id'], 'goal': goal, 'assigned_s': 0.})
    checked = {}
    for who, (slot, _, progress, xy) in START.items():
        engine.resources.mark_mission_boarded(who, 'mission-' + str(slot + 1), 0.)
        engine.resources.release_waiting_place(who, 0.)
        grant = engine.resources.promote_destination_waiting_place(who, 'KG', 0.)
        assert grant['slot'] == slot
        row = engine.vehicles[who]
        wait = engine.nav.waits['KG'][slot]
        row.update(level='KG', z_mm=engine.nav.level_z['KG'], pose_mm_rad=wait[:])
        own = engine.own(who)
        departure = engine.planner.port_paths.waiting_departure('KG', slot)
        engine.planner.states[who]['admission_deferred'] = True
        grants = engine.own_grants(who)
        action = engine.planner._floor_leg(own, grants, departure['points_mm'],
                                           prefix_caps=departure['corner_trim_caps'])
        path = action_path(action)
        caps = _caps(engine.source, engine.nav, path, action, engine.zone_regions)
        speed = source_perception_limit(engine.source, engine.nav.radius)['applied_velocity_mm_s']
        program = compile_motion(path, engine.source, speed, reverse=action['reverse'], zone_caps=caps,
                                 variable_corner_speed=engine.variable_corner_speed)
        driver = Controller(path, engine.source, caps, radius_mm=engine.nav.radius, motion_program=program)
        driver.align_initial_heading(wait[2])
        row['action_context'] = grants
        request = BackgroundPreparation(engine, '1' * 64)._request(who, action, caps, 'full_route')
        geometry = _geometry({'source': engine.source, 'nav': engine.nav, 'geometry_checks': engine.geometry_checker},
                             request, driver, driver.nominal_clock, 0., 'kg_encounter_regression')['geometry']
        lower = geometry['minimum_interval_clearance_lower_mm']
        assert lower >= engine.nav.reserve and all(r['floor_support'] for r in geometry['intervals'])
        checked[who] = {'intervals': len(geometry['intervals']), 'clearance_lower_mm': lower}
        driver.y = progress
        driver.drive_on_sight = True
        driver.static_return = engine.static_return('KG', None, who)
        driver._record(0.)
        assert math.dist(driver.pose()[:2], xy) < .17 and driver.v == driver.a == 0.
        row.update(action=action, driver=driver, gate=ResourceGate(engine, who, driver, 'KG'),
                   pose_mm_rad=driver.pose(), phase='driving', leg_id=slot+1,
                   markers=[copy.deepcopy(m) for m in action['markers'] if m['progress_mm'] > progress])
    dt = engine.sensor['period_s']
    assert dt == .1 and engine.sensor['latency_s'] == .05
    last = None
    fixed_since = 0.
    for step in range(1, 3001):
        engine.observe(step)
        engine._last_control_start_s = engine.now
        engine.advance_world(round(step * dt, 3))
        positions = tuple(tuple(engine.vehicles[who]['pose_mm_rad']) for who in START)
        if positions != last:
            fixed_since = engine.now
        last = positions
        if engine.inspection_witnesses or engine.now - fixed_since >= 90.:
            break
    stats = engine.auditor.statistics()
    assert all(stats['lower_bounds_mm'][name] >= engine.nav.reserve for name in ('vehicle_vehicle', 'vehicle_static'))
    assert not engine.resources.holds and not any(engine.resources.queues.values())
    if reference:
        assert not engine.inspection_witnesses and engine.now - fixed_since >= 90.
    else:
        witness, = engine.inspection_witnesses
        assert (witness['vehicle_id'], witness['mission_id'], witness['level'], witness['area']) == (
            'BF02', 'mission-2', 'KG', 'K0_012')
        assert engine.vehicles['BF01']['driver'].y - START['BF01'][2] > 2500.
    return {'model_s': engine.now, 'geometry': checked, 'audit': stats, 'witnesses': engine.inspection_witnesses,
            'no_movement_s': round(engine.now - fixed_since, 3),
            'qualification': 'Bounded synthetic encounter, fresh scan history, no physical vehicle or lift.'}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--static-runtime-cache', required=True)
    parser.add_argument('--reference', action='store_true', help='reproduce the original counter-traffic standstill')
    args = parser.parse_args()
    floor.motion.real_roots = _memoized_roots(floor.motion.real_roots)
    print(json.dumps(replay(args.static_runtime_cache, args.reference), ensure_ascii=False))
