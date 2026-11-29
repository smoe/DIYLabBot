"""Run every checked public engine tick on a fresh, fully verified package in CPython."""
import argparse
import hashlib
import json
import math
import os
import sys
import time
from pathlib import Path
from zipfile import ZipFile

def digest(data):
    return hashlib.sha256(data).hexdigest()

parser = argparse.ArgumentParser()
parser.add_argument('bundle', type=Path)
parser.add_argument('output', type=Path)
parser.add_argument('--model-seconds', type=float, default=1500.)
args = parser.parse_args()
bundle = args.bundle.resolve(strict=True)
out = args.output.resolve()
out.mkdir(parents=True, exist_ok=False)
project = out / 'verified-project'
project.mkdir()
manifest_data = (bundle / 'runtime-manifest.json').read_bytes()
manifest = json.loads(manifest_data)
archive = bundle / manifest['archive']['path']
assert archive.stat().st_size == manifest['archive']['bytes'] and digest(archive.read_bytes()) == manifest['archive']['sha256']
with ZipFile(archive) as z:
    assert len(z.namelist()) == len(manifest['files']) and set(z.namelist()) == set(manifest['files'])
    for name, ref in manifest['files'].items():
        destination = (project / name).resolve()
        assert destination.is_relative_to(project)
        data = z.read(name)
        assert len(data) == ref['bytes'] and digest(data) == ref['sha256'], name
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(data)
os.chdir(project)
sys.path.insert(0, str(project / 'scripts'))
import building_fleet_browser_runtime as runtime
import tr01_floor_motion as floor
from building_fleet_navigation import point_in_polygon
from building_fleet_sim import point_segment_distance

# Same exact memoization of the common root isolator as the WebAssembly Worker.
floor.motion.real_roots = runtime._memoized_roots(floor.motion.real_roots)
config = {**manifest['inputs'], 'root': str(project),
          'source_files_sha256': {key: ref['sha256'] for key, ref in manifest['files'].items()}}
raw = json.dumps(config, separators=(',', ':'), ensure_ascii=False, allow_nan=False)
first = json.loads(runtime.boot(raw))
assert first['model_time_s'] == 0 and first['traffic_policy'] == 'local_sight' and len(first['states']) == 6
runtime.boot_planner(raw)
e = runtime._runtime.engine
assert e.sight_driving and e._background_preparation is not None
expected = [('KG','K0_009'), ('KG','K0_012'), ('EG','R0_002'), ('EG','R0_001'), ('EG','R0_003'), ('EG','R0_014A')]
events_seen = 0
assigned = {}
completed = {}
left_depot = {}
first_actions={}
pending = []
last_report = -100.
start = time.monotonic()
cycles = 0
job_count = 0
audit = {}
try:
    while e.now < args.model_seconds and len(completed)<6:
        for result in pending:
            runtime.complete_job(result)
        pending = []
        runtime.tick(False)
        cycles += 1
        for ident,vehicle in e.vehicles.items():
            action=vehicle.get('action') or {}
            if ident not in first_actions and action.get('kind')=='drive':
                first_actions[ident]=action
                with (out/('source-action-'+ident+'.json')).open('x') as f:
                    json.dump(action,f,sort_keys=True,separators=(',',':'))
        # Each real geometry/preparation job is fully checked out of model time,
        # then applied on the following tick. This deterministic native scheduling
        # does not reproduce the browser's wall-dependent worker completion times.
        requests = json.loads(runtime.pending_jobs())
        requests.sort(key=lambda job: job.get('brake_headroom_mm', math.inf))
        pending.extend(runtime.prepare_job(job['request_json']) for job in requests)
        job_count += len(requests)
        completed_before=len(completed)
        for row in e.control_room.events[events_seen:]:
            event = row['payload']
            who = row['vehicle_id']
            details = event['details']
            if event['event'] == 'mission_assigned' and details.get('acknowledged') is True and who not in assigned:
                goal = details['goal']
                idx = int(who[2:])-1
                assert goal['kind']=='inspection_pass' and (goal['level'],goal['area']) == expected[idx]
                assigned[who] = row
            if event['event'] == 'inspection_completed' and who in assigned:
                own = assigned[who]['payload']['details']
                if details.get('mission_id') == own['mission_id']:
                    assert (details['level'],details['area']) == (own['goal']['level'],own['goal']['area'])
                    assert row['seq'] > assigned[who]['seq'] and row['received_s'] >= row['sent_s'] >= assigned[who]['sent_s']
                    completed.setdefault(who, row)
        events_seen = len(e.control_room.events)
        for ident,car in e.vehicles.items():
            if ident in left_depot or car['level']!=car['home']['level']:
                continue
            xy=car['pose_mm_rad'][:2]
            shape=e.nav.polygons[car['level']][car['home']['area']]
            if not point_in_polygon(xy,shape) and min(point_segment_distance(xy,a,b) for a,b in zip(shape,shape[1:]+shape[:1]))>e.nav.radius+e.nav.reserve:
                left_depot[ident]={'first_observed_s':e.now,'xy_mm':xy,'depot_area':car['home']['area']}
        assert not e.resources.holds and not any(e.resources.queues.values())
        if e.now - last_report >= 10 or len(completed) != completed_before:
            last_report = e.now
            audit = e.auditor.statistics()
            poses={}
            for ident,vehicle in e.vehicles.items():
                driver=vehicle['driver'];dec=e.decision.get(ident,{})
                obs=dec.get('own_landing_observation') or {}
                poses[ident]=[vehicle['level'],*[round(x,1) for x in vehicle['pose_mm_rad'][:2]],round(driver.y,1) if driver else None,
                              dec.get('reason') or vehicle.get('hold_condition'),round(dec.get('observed_gap_mm') or 0,1),
                              obs.get('matched_returns')]
            print(json.dumps({'model_s':e.now,'wall_s':round(time.monotonic()-start,3),'jobs':job_count,'ticks':cycles,
                  'received_first':list(assigned),'completed':list(completed),'intervals':audit['intervals'],
                  'lift':[e.lift.level,e.lift.phase], 'poses':poses, 'left_depot':list(left_depot)}), flush=True)
finally:
    audit=e.auditor.statistics()
    checked=audit['intervals'] >= math.ceil(e.now/e.dt-1e-8) and e.nav.reserve==85. and all(
        math.isfinite(audit['lower_bounds_mm'][key]) and audit['lower_bounds_mm'][key]>=e.nav.reserve-1e-6
        for key in ('vehicle_vehicle','vehicle_static'))
    report={'scope':'CPython original sealed release, authentic geometry results accepted on the next model tick; synthetic motion, no browser/real sensors',
           'runtime_manifest_sha256':digest(manifest_data),'model_s':e.now,'wall_s':time.monotonic()-start,'first':assigned,'reached':completed,
           'prepared_jobs':job_count,'ticks':cycles,'left_depot':left_depot,'audit':e.auditor.statistics(),'preparation':e._background_preparation.snapshot(),
           'passed':len(completed)==6 and len(left_depot)==6 and checked and not e._background_preparation.snapshot()['failures']}
    (out/'result.json').write_text(json.dumps(report,indent=2,ensure_ascii=False)+'\n')
if not report['passed']:
    sys.exit(2)
