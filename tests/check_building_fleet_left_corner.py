"""Replay the BF02 encounter with four stationary EG peers on the checked native building."""

import argparse
from collections import Counter
import json
import math
from pathlib import Path

from check_building_fleet_depot_passing import assigned_floor_leg, prepare_drives
import building_fleet_model as model
import tr01_floor_motion as floor
from building_fleet_browser_runtime import _make_engine, _memoized_roots
from building_fleet_motion import action_path
from building_fleet_services import LiftService
from run_building_fleet_patrol import load_profile


# Public cb049a345dc3 Worker snapshots. Distances are odometry on the original
# mission leg; XY is independently checked when reconstructing pose and yaw.
# BF05 and BF06 had identical odometry in both samples. BF03 and BF04 are
# deliberately held at their second measured poses throughout this local case.
T_BEFORE, T_START = 527.6, 537.2
BF02_PREVIOUS_MM = 6533.4446253198785
BF02 = ('mission-2', 'KG', 'K0_012', 6533.51834129019, (10767.637801085955, 21548.00439629813))
PEERS = {
    'BF03': ('mission-3', 'R0_002', 54317.718220717215, (14256.680722588295, 18177.222108337504)),
    'BF04': ('mission-4', 'R0_001', 51382.21193538252, (13373.711250141583, 10897.162725466414)),
    'BF05': ('mission-5', 'R0_003', 3525.751083729697, (12482.653380008243, 21261.221021634723)),
    'BF06': ('mission-6', 'R0_014A', 30301.767910204224, (11423.742038477867, 19000.893728778865)),
}


def warm_history(engine, driver, duration):
    """Acquire genuine scans along interpolated BF02 odometry up to the local start."""
    dt, latency = engine.sensor['period_s'], engine.sensor['latency_s']
    for n in range(round(duration/dt)):
        at = round(n*dt + latency, 3)
        now = round(at + latency, 3)
        measured_at = T_START-duration+at
        fraction = (measured_at-T_BEFORE)/(T_START-T_BEFORE)
        driver.y = BF02_PREVIOUS_MM*(1-fraction) + BF02[3]*fraction
        driver.now = now
        driver._record(at)
        engine.vehicles['BF02']['pose_mm_rad'] = driver.pose()
        lift = engine.lift_snapshot(at=at)
        raw = engine.world.scan('BF02', engine.truth(), at, lift)
        engine.lift.now = now
        engine.capture_landing_observation('BF02', at, lift)
        own_landing = engine.own_closed_landing_return('BF02', at, now)
        driver._observed_gap(raw, now, own_landing)
        engine.capture_history['BF02'][at] = {
            'pose_mm_rad': driver.pose(), 'level': 'EG', 'z_mm': engine.nav.level_z['EG'],
            'aboard': False, 'own_rest': False,
        }
        engine._scene_history[at] = {'states': engine._states(diagnostics=False), 'lift': engine._lift_state(lift)}
        engine.latest_scans['BF02'] = raw
    driver.y = BF02[3]
    driver._record(duration)
    engine.vehicles['BF02']['pose_mm_rad'] = driver.pose()
    assert driver.v == driver.a == 0.
    engine.now = duration


def replay(cache, expect_stall=False):
    engine = _make_engine({'static_runtime_cache': cache}, model.load(), load_profile(), lambda _: None)
    engine.lift = LiftService(engine.nav.mesh.manifest['elevator'], engine.lift.door_duration,
                              engine.lift.lanes, initial_level='KG', navigation=engine.nav.mesh.manifest['navigation'])
    engine.vehicles = {who: engine.vehicles[who] for who in ('BF02', *PEERS)}
    drivers, checked = prepare_drives(engine, {'BF02': BF02}, returning=None)
    driver = drivers['BF02']
    fixed = {}
    for who, (mission, area, odometry, xy) in PEERS.items():
        action, _ = assigned_floor_leg(engine, who, mission, 'EG', area)
        inspection, = (m for m in action['markers'] if m['event'] == 'inspection_completed')
        assert (inspection['mission_id'], inspection['details']['area']) == (mission, area)
        pose = action_path(action).evaluate(odometry)[0]
        assert math.dist(pose[:2], xy) < 1e-6
        engine.vehicles[who]['pose_mm_rad'] = pose
        fixed[who] = pose
    dt, reserve = engine.restricted_dt, engine.nav.reserve
    assert dt == engine.sensor['period_s'] == .1 and engine.sensor['latency_s'] == .05 and reserve == 85
    warm_s, duration = 3., 32.
    warm_history(engine, driver, warm_s)
    reasons = Counter()
    for step in range(1, round(duration/dt)+1):
        engine.observe(step)
        engine._last_control_start_s = engine.now
        engine.advance_world(round(warm_s+step*dt, 3))
        reasons[engine.decision['BF02']['reason']] += 1
        assert all(engine.vehicles[who]['pose_mm_rad'] == pose for who, pose in fixed.items())
        assert engine.lift_snapshot()['open_sides'] == ['inward'] and engine.lift.level == 'KG'
    progress = driver.y-BF02[3]
    stats = engine.auditor.statistics()
    assert stats['intervals'] == round(duration/dt)
    lower = stats['lower_bounds_mm']
    assert lower['vehicle_vehicle'] >= reserve and lower['vehicle_static'] >= reserve
    door = next(p for p in engine.nav.portals['EG'] if p.get('opening') == 'D0_013')
    assert door['approach_areas'] == ['R0_013', 'C0_South']
    door_distance = sum((a-b)*n for a, b, n in zip(driver.pose(), door['centre_mm'], door['normal']))
    if expect_stall:
        assert 0 <= progress < 1. and door_distance < 0., (progress, reasons)
    else:
        assert progress > 3000. and door_distance > engine.nav.radius + reserve, (progress, reasons)
    return {'source_commit': 'cb049a345dc3', 'source_snapshot_s': T_START,
            'static_runtime_cache_sha256': model.digest(Path(cache)), 'BF02_route': checked['BF02'],
            'stationary_peer_poses_mm_rad': fixed, 'warmup_s': warm_s, 'elapsed_s': duration,
            'period_s': dt, 'minimum_separation_mm': reserve, 'BF02_progress_mm': progress,
            'door_centre_plane_distance_mm': door_distance, 'decision_counts': reasons, 'audit': stats,
            'qualification': 'Local synthetic encounter. Three seconds of interpolated own odometry, four fixed '
                             'peers and fresh lidar. No original prehistory, six-vehicle or hardware qualification.'}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--static-runtime-cache', '--cache', dest='cache', required=True)
    parser.add_argument('--expect-stall', action='store_true', help='check the historical controller on the same scene')
    args = parser.parse_args()
    floor.motion.real_roots = _memoized_roots(floor.motion.real_roots)
    print(json.dumps(replay(args.cache, args.expect_stall), ensure_ascii=False))
