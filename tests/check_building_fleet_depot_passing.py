"""Replay the three-vehicle sight encounter at D0_013 with the checked native building."""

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


# WASM snapshot odometry from dbe6fef. BF02/BF05 are measured from departure.
# The returning BF03/BF06 are measured backwards from home on the unchanged
# return path, so a different earlier outbound arc keeps the observed pose.
INNER_START = {
    'BF02': ('mission-2', 'KG', 'K0_012', 6549.22687805836, (10766.625093085695, 21532.32853747307)),
    'BF03': ('mission-3', 'EG', 'R0_002', 6853.685384578079, (11232.443855486506, 19933.078758374355)),
    'BF05': ('mission-5', 'EG', 'R0_003', 3238.5108963336397, (12747.195515803647, 21149.856014483426)),
}


OUTER_START = {
    'BF02': ('mission-2', 'KG', 'K0_012', 7862.778935494664, (10681.942178505185, 20221.50901840368)),
    'BF05': ('mission-5', 'EG', 'R0_003', 4204.2717091821105, (11857.289506822803, 21524.48944981942)),
    'BF06': ('mission-6', 'EG', 'R0_014A', 10278.966372674713, (11372.01173573828, 19010.729996484853)),
}


def assigned_floor_leg(engine, who, mission, level, area, booking_id=None):
    goal = next(g for g in engine.source['missions']['targets'] if (g['level'], g['area']) == (level, area))
    engine.planner.receive_assignment(who, {'vehicle_id': who, 'mission_id': mission,
        'source_level': 'EG', 'goal': goal, 'assigned_s': 0., 'booking_id': booking_id})
    engine.planner.states[who]['admission_deferred'] = True
    grants = engine.own_grants(who)
    return engine.planner._floor_leg(engine.own(who), grants), grants


def prepare_drives(engine, starts, returning):
    # Preserve the original slot allocation: BF01 held the earlier reservation
    # for its own KG mission. It is on a different floor in the source snapshot.
    first_booking = engine.resources.book_mission('BF01', 'mission-1', 'EG', 'KG', 0.)
    booking = engine.resources.book_mission('BF02', 'mission-2', 'EG', 'KG', 0.)
    assert first_booking and booking and first_booking['booking_id'] != booking['booking_id']
    checked = {}
    drivers = {}
    for who, (mission, level, area, distance, xy) in starts.items():
        action, grants = assigned_floor_leg(engine, who, mission, level, area,
                                            booking['booking_id'] if who == 'BF02' else None)
        path = action_path(action)
        progress = path.length - distance if who == returning else distance
        terminal = action['terminal']
        if who == 'BF02':
            assert terminal == {'kind': 'lift_wait', 'level': 'EG', 'slot': 1, 'booking_id': booking['booking_id'],
                                'mission_id': mission, 'to_level': 'KG'}
        else:
            assert terminal == {'kind': 'capacity_home', 'level': 'EG'}
            inspection, = (m for m in action['markers'] if m['event'] == 'inspection_completed')
            assert (inspection['mission_id'], inspection['details']['area']) == (mission, area)
            assert (inspection['progress_mm'] < progress) == (who == returning)

        caps = _caps(engine.source, engine.nav, path, action, engine.zone_regions)
        maximum = source_perception_limit(engine.source, engine.nav.radius)['applied_velocity_mm_s']
        program = compile_motion(path, engine.source, maximum, reverse=action['reverse'], zone_caps=caps,
                                 variable_corner_speed=engine.variable_corner_speed)
        driver = Controller(path, engine.source, caps, radius_mm=engine.nav.radius, motion_program=program)
        driver.align_initial_heading(engine.nav.homes[who]['pose_mm_rad'][2])
        row = engine.vehicles[who]
        row['action_context'] = grants
        request = BackgroundPreparation(engine, '1'*64)._request(who, action, caps, 'full_route')
        checks = _geometry({'source': engine.source, 'nav': engine.nav, 'geometry_checks': engine.geometry_checker},
                           request, driver, driver.nominal_clock, 0., 'depot_encounter_regression')
        native = checks['geometry']
        assert native['minimum_interval_clearance_lower_mm'] >= engine.nav.reserve
        assert all(interval['floor_support'] for interval in native['intervals'])
        assert checks['fixed_home']['minimum_distance_lower_bound_mm'] >= engine.nav.reserve
        checked[who] = {'mission_id': mission, 'target': [level, area], 'terminal': terminal,
                        'native_intervals': len(native['intervals']),
                        'static_clearance_lower_mm': native['minimum_interval_clearance_lower_mm'],
                        'other_home_clearance_lower_mm': checks['fixed_home']['minimum_distance_lower_bound_mm']}

        driver.drive_on_sight = True
        driver.y = progress
        driver.static_return = engine.static_return('EG', None, who)
        driver._record(0.)
        assert math.dist(driver.pose()[:2], xy) < 1e-6 and driver.v == driver.a == 0.
        drivers[who] = driver
        row.update(driver=driver, action=action, pose_mm_rad=driver.pose(), phase='driving',
                   leg_id=len(drivers), gate=ResourceGate(engine, who, driver, 'EG'),
                   markers=[copy.deepcopy(m) for m in action['markers'] if m['progress_mm'] > progress])
    return drivers, checked


def replay(cache, reference, outer=False):
    starts, returning = (OUTER_START, 'BF06') if outer else (INNER_START, 'BF03')
    profile = load_profile()
    if reference:
        del profile['ground_depot_approaches']
    else:
        # Each A/B pair changes just the relevant approach on the source routes.
        other_option = 'inner_approach_slot' if outer else 'outer_circulation_area'
        profile['ground_depot_approaches'].pop(other_option, None)
    engine = _make_engine({'static_runtime_cache': cache}, model.load(), profile, lambda _: None)
    engine.lift = LiftService(engine.nav.mesh.manifest['elevator'], engine.lift.door_duration,
                              engine.lift.lanes, initial_level='KG', navigation=engine.nav.mesh.manifest['navigation'])
    # Only the three encounter participants take part in this local replay.
    # The static full-curve check still includes all other reserved home envelopes.
    engine.vehicles = {who: engine.vehicles[who] for who in starts}
    drivers, checked = prepare_drives(engine, starts, returning)
    gate = next(p for p in engine.nav.portals['EG'] if p.get('opening') == 'D0_013')
    assert gate['approach_areas'] == ['R0_013', 'C0_South']
    def outward(who):
        xy = engine.vehicles[who]['pose_mm_rad'][:2]
        return sum((q-p)*n for q, p, n in zip(xy, gate['centre_mm'], gate['normal']))

    assert outward('BF02') < 0 and outward('BF05') < 0 and outward(returning) > 0
    dt = engine.restricted_dt
    assert dt == engine.sensor['period_s'] == .1 and engine.sensor['latency_s'] == .05
    assert not engine.scan_queue and not engine.latest_scans
    reserve = engine.nav.reserve
    assert reserve == 85
    # The circumscribed radius plus the reserve clears the whole body for any yaw.
    clear = engine.nav.radius + reserve
    exits = {}
    entrance = None
    home_rest = None
    motion_at = 0.
    previous = drivers['BF05'].y
    limit_s = 80. if outer else 650.
    for step in range(1, round(limit_s/dt)+1):
        engine.observe(step)
        engine._last_control_start_s = engine.now
        engine.advance_world(round(step*dt, 3))
        lift = engine.lift_snapshot()
        assert lift['level'] == 'KG' and lift['open_sides'] == ['inward']
        for who in ('BF02', 'BF05'):
            if who not in exits and outward(who) > clear:
                exits[who] = engine.now
        if entrance is None and outward(returning) < -clear:
            entrance = engine.now
        if home_rest is None and engine.vehicles[returning]['phase'] == 'capacity_home':
            assert engine.own(returning)['home'] and entrance is not None
            assert drivers[returning].v == drivers[returning].a == 0.
            home_rest = engine.now
        progress = drivers['BF05'].y
        if progress != previous:
            motion_at = engine.now
        previous = progress
        if outer:
            if not reference and entrance is not None and len(exits) == 2:
                break
        elif home_rest is not None and ('BF05' in exits or (reference and engine.now-motion_at >= 90.)):
            break
    stats = engine.auditor.statistics()
    assert all(stats['lower_bounds_mm'][key] >= reserve for key in ('vehicle_vehicle', 'vehicle_static'))
    assert not engine.resources.holds and not any(engine.resources.queues.values())
    if outer and reference:
        assert engine.now == limit_s and not exits and entrance is None
    else:
        assert 'BF02' in exits and entrance is not None
        if not outer:
            assert home_rest is not None
        if reference:
            assert 'BF05' not in exits and outward('BF05') < -clear and engine.now-motion_at >= 90.
        else:
            assert 'BF05' in exits
            assert outward(returning) < -clear and all(outward(who) > clear for who in exits)
    return {'approach': 'outer' if outer else 'inner', 'reference': reference,
            'source_snapshot': {'commit': 'dbe6fef6a91c', 'model_s': 1601.2 if outer else 1243.6},
            'static_runtime_cache_sha256': model.digest(Path(cache)), 'elapsed_model_s': engine.now,
            'control_period_s': dt, 'scan_latency_s': engine.sensor['latency_s'], 'minimum_separation_mm': reserve,
            'full_exits_s': exits, 'returning': {'vehicle': returning, 'full_entrance_s': entrance,
                                                 'own_home_rest_s': home_rest},
            'BF05_stationary_s': round(engine.now-motion_at, 3),
            'geometry': checked, 'audit': stats,
            'qualification': 'Local synthetic encounter at measured path positions, initialized at rest with fresh '
                             'scan histories; no re-creation of earlier motion, six-vehicle timing or hardware.'}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--static-runtime-cache', '--cache', dest='cache', required=True)
    parser.add_argument('--outer', action='store_true', help='replay the later encounter on the public apron')
    parser.add_argument('--reference', action='store_true', help='check the same scene on the original routes')
    args = parser.parse_args()
    floor.motion.real_roots = _memoized_roots(floor.motion.real_roots)
    print(json.dumps(replay(args.cache, args.reference, args.outer), ensure_ascii=False))
