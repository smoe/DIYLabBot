"""Conservative separation of the composed Lab 3.003 and observed BF01 run.

The two model clocks are independent. Compare every audited fleet interval
with every possible pose of each displayed laboratory mechanism.
"""

import argparse
import json
import math
from pathlib import Path
import re

import export_building_walkthrough_freecad as native
import robot_spec as robot
import walkthrough_world
from check_lab3003_cf01_transfer_freecad import _swept_box, corners, lower_distance
from tr01_floor_motion import motion, PUBLIC as PLANAR

ROOT = Path(__file__).resolve().parents[1]
ALLOWANCE_MM = 0.1
JAW = ('positions_mm', 'velocities_mm_s', 'accelerations_mm_s2')
FORMAT = 'solidcraftbot.building-fleet-lab3003-clearance/1'


def box(points):
    axes = list(zip(*points))
    if len(axes) != 3 or not all(math.isfinite(v) for axis in axes for v in axis):
        raise ValueError('Finite three-dimensional bounds required')
    return tuple(min(a) for a in axes) + tuple(max(a) for a in axes)


def merge_boxes(rows):
    return box(point for row in rows for point in (row[:3], row[3:]))


def body_box(body):
    bounds = body['bounds_mm']
    lo, hi = bounds['min'], bounds['max']
    if len(lo) != 3 or len(hi) != 3 or any(a > b for a, b in zip(lo, hi)):
        raise ValueError('Ordered native mesh bounds required: ' + body['id'])
    return box((lo, hi))


def padded(b):
    return tuple(v - ALLOWANCE_MM for v in b[:3]) + tuple(v + ALLOWANCE_MM for v in b[3:])


def pva_control(left, right, fields, axes):
    """The six Bernstein controls of the shared quintic Hermite segment."""
    p, v, a = (left[field] for field in fields)
    q, w, b = (right[field] for field in fields)
    h = right['time_s'] - left['time_s']
    if not math.isfinite(h) or h <= 0 or not all(len(row) == axes for row in (p, v, a, q, w, b)):
        raise ValueError('Increasing, well-formed PVA knots required')
    controls = []
    for x, dx, ddx, y, dy, ddy in zip(p, v, a, q, w, b):
        left_jet, right_jet = dx * h, dy * h
        controls.append((x, x + left_jet / 5, x + 2 * left_jet / 5 + ddx * h*h / 20,
                         y - 2 * right_jet / 5 + ddy * h*h / 20, y - right_jet / 5, y))
    if not all(math.isfinite(value) for row in controls for value in row):
        raise ValueError('Finite PVA controls required')
    return list(zip(*controls))


def shift_box(bounds, axis, low, high):
    return merge_boxes(tuple(value + axis[i % 3] * shift for i, value in enumerate(bounds))
                       for shift in (low, high))


def transform_box(transform, bounds):
    return box(robot.transform(transform, point) for point in corners(bounds))


def around(origin, radius):
    return tuple(v-radius for v in origin) + tuple(v+radius for v in origin)


def radial_xy(bounds, origin):
    return max(math.hypot(p[0]-origin[0], p[1]-origin[1]) for p in corners(bounds))


def rotation(joint, angle):
    """Rigid rotation around a world-reference axis through its named pivot."""
    x, y, z = joint['axis']
    if not math.isclose(math.hypot(x,y,z), 1, abs_tol=1e-7, rel_tol=0):
        raise ValueError('Arm reference joint axis must be a unit vector')
    c, s = math.cos(angle), math.sin(angle)
    t = 1-c
    frame = robot.identity()
    frame[0][:3] = [c+x*x*t, x*y*t-z*s, x*z*t+y*s]
    frame[1][:3] = [y*x*t+z*s, c+y*y*t, y*z*t-x*s]
    frame[2][:3] = [z*x*t-y*s, z*y*t+x*s, c+z*z*t]
    pivot = joint['origin_mm']
    for i, mapped in enumerate(robot.transform(frame, pivot)):
        frame[i][3] = pivot[i] - mapped
    return frame


def flange(arm, track, time):
    angles = motion.Curve(track['points']).evaluate(time)['positions_rad']
    transform = robot.identity()
    for joint, angle, ref in zip(arm['joints'], angles, arm['reference_deg'], strict=True):
        transform = robot.multiply(transform, rotation(joint, angle-math.radians(ref)))
    return transform


def covered_lap_envelope(lap, selected):
    """Bound every orientation of the covered vehicle over the continuous PVA lap."""
    room = lap['room_to_world']
    native.validate_rigid(room)
    if any(abs(a-b)>1e-9 for a,b in zip(room[2], (0,0,1,room[2][3]))):
        raise ValueError('The covered lap requires a horizontal room frame')
    dock = robot.transform(room, [*lap['points'][0][PLANAR[0]][:2],0.])
    covered = merge_boxes(selected(ident) for ident in lap['body_ids'])
    radius = radial_xy(covered, dock)
    xy = box(robot.transform(room, [point[0],point[1],0.])
             for left,right in zip(lap['points'],lap['points'][1:])
             for point in pva_control(left,right,PLANAR,3))
    return padded((xy[0]-radius, xy[1]-radius, covered[2], xy[3]+radius, xy[4]+radius, covered[5]))


def station_joint_envelope(bounds, joint, values):
    if joint['type'] == 'revolute':
        # A full circle is conservative for a lid and covers spin and braking.
        return _swept_box(bounds, robot.identity(), {'type':'revolute',
            'axis':joint['axis'], 'origin':joint['origin_mm'], 'limits':(0, 360)})
    if joint['type'] != 'prismatic':
        raise ValueError('Unsupported station joint')
    return shift_box(bounds, joint['axis'], min(values)-joint['reference_value'],
                     max(values)-joint['reference_value'])


def station_envelopes(cycle, selected):
    """Enclose each rendered station joint and its native tube representations."""
    joints = cycle['joints']
    steps = cycle['steps']
    strokes = [(joints['lid'], (0,)), (joints['rotor'], (0,))]
    if cycle.get('arm_motion') or any('pusher_mm' in row for row in steps):
        strokes.append((joints['pusher'], [row['pusher_mm'] for row in steps]))
    for index, joint in enumerate(joints['latches']):
        strokes.append((joint, [row['latch_mm'][index] for row in steps]))
    if cycle.get('arm_motion') or cycle.get('open_lid_indexing'):
        strokes.extend((joint, [0., joint['release_mm']]) for joint in joints['brakes'])
    station_boxes = []
    for joint, values in strokes:
        station_boxes.extend(station_joint_envelope(selected(ident), joint, values) for ident in joint['body_ids'])
    station_boxes.extend(station_joint_envelope(selected(ident), joints['rotor'], (0,))
                         for ident in cycle['empty_rotor_body_ids'])

    return station_boxes


def lab_envelopes(payload):
    """Bound arm, tool, carried tubes, station articulation and covered lap."""
    cycle, lap = payload['lab3003_cf01_cycle'], payload['tr01_lap']
    arm, joints = cycle['arm_motion'], cycle['joints']
    groups = {g['id']: g for g in payload['scenes']['building']['groups'] if g.get('laboratory_id') == 'Lab3003'}

    def selected(ident):
        return body_box(groups[ident])

    pivots = [row['origin_mm'] for row in arm['joints']]
    lengths = [math.dist(left, right) for left, right in zip(pivots, pivots[1:])]
    chain = [0., *[sum(lengths[:i+1]) for i in range(len(lengths))]]
    arm_boxes = [
        around(pivots[0], chain[index] + max(math.dist(pivots[index], p) for p in corners(selected(ident))))
        for index, joint in enumerate(arm['joints']) for ident in joint['body_ids']
    ]
    all_tracks = [*arm['samples'], *arm['return_samples']]
    gaps = [control[0] for track in all_tracks for left, right in zip(track['jaw_points'], track['jaw_points'][1:])
            for control in pva_control(left, right, JAW, 1)]
    jaw_travel = max(abs(gap-arm['tool']['reference_gap_mm']) for gap in gaps)
    arm_boxes.extend(around(pivots[0], chain[-1] + math.hypot(*row['gap_axis'])*jaw_travel
                            + max(math.dist(pivots[-1], p) for p in corners(selected(row['id']))))
                     for row in arm['tool']['bodies'])

    steps = cycle['steps']
    station_boxes = station_envelopes(cycle, selected)
    lift_values = [row['lift_mm'] for row in steps]
    returns = {row['id']: row for row in arm['return_samples']}
    for sample, track in zip(cycle['samples'], arm['samples'], strict=True):
        ident = sample['id']
        if track['id'] != ident or ident not in returns:
            raise ValueError('Both physical tube custody tracks required')
        bounds = selected(sample['carrier_body_id'])
        grip = flange(arm, track, track['grip_s'])
        release = flange(arm, track, track['seat_s'])
        raised = transform_box(robot.multiply(release, robot.inverse(grip)), bounds)
        return_grip = flange(arm, returns[ident], returns[ident]['grip_s'])
        for pose, held in ((grip, bounds), (return_grip, raised)):
            pivot = robot.transform(pose, pivots[-1])
            arm_boxes.append(around(pivots[0], chain[-1] + max(math.dist(pivot,p) for p in corners(held))))
        event, = (row for row in steps if row['phase']=='pusher_transfer' and row['tube_id']==ident)
        lift = event['lift_mm']
        supported = shift_box(raised, joints['pusher']['axis'], min(lift_values)-lift, max(lift_values)-lift)
        station_boxes.extend([supported, station_joint_envelope(supported, joints['rotor'], (0,))])

    for item in groups.values():
        ident = item['id']
        if item.get('role') in {'viewing_cone','planning_overlay','marker','room_marker','surface_marking_visual_only'}:
            continue
        # Immutable parts of the three animated assemblies stay in the scene.
        if ident.startswith('Lab3003_ArmC_'):
            arm_boxes.append(selected(ident))
        if ident.startswith('Lab3003_CF01_'):
            station_boxes.append(selected(ident))
    if not arm_boxes or not station_boxes:
        raise ValueError('The composed scene omits an animated laboratory assembly')
    return {'ArmC and carried tubes':padded(merge_boxes(arm_boxes)),
            'CF01 and supported tubes':padded(merge_boxes(station_boxes)),
            'covered TR01 and cassette':covered_lap_envelope(lap, selected)}


def fleet_box(ctrl, z_low, z_high, hull):
    radius = radial_xy(hull, (0,0))
    x, y = zip(*(p[:2] for p in ctrl))
    if not all(math.isfinite(value) for value in (*x, *y, z_low, z_high)) or z_low > z_high:
        raise ValueError('Finite observed vehicle position and ordered cabin height required')
    return padded((min(x)-radius, min(y)-radius, z_low+hull[2],
                   max(x)+radius, max(y)+radius, z_high+hull[5]))


def lift_height(window, time):
    z = window['lift_initial_state']['z_mm']
    for row in window['lift_schedule']:
        if row['kind'] != 'travel' or time < row['start_s']:
            continue
        fraction = min(1., (time-row['start_s'])/(row['end_s']-row['start_s']))
        z = row['from_z_mm'] + fraction**3 * (10 + fraction*(-15+6*fraction)) * (row['to_z_mm']-row['from_z_mm'])
    return z


def vehicle_intervals(window, start, end, levels, identities):
    """Window-bounded exact trajectory knots and all intervening lift extrema."""
    current_levels = {row['id']:row['z_mm'] for row in window['levels']}
    if current_levels != levels or sorted(row['vehicle_id'] for row in window['trajectories']) != sorted(identities):
        raise ValueError('Executed window is missing current floors or vehicles')
    travels = [row for row in window.get('lift_schedule', []) if row['kind'] == 'travel']
    if (any(not all(math.isfinite(row[k]) for k in ('start_s','end_s','from_z_mm','to_z_mm'))
            or row['start_s'] >= row['end_s'] for row in travels)
            or any(a['end_s'] > b['start_s'] or a['to_z_mm'] != b['from_z_mm']
                   for a,b in zip(travels,travels[1:]))):
        raise ValueError('Continuous nonoverlapping lift travel required')
    for row in window['trajectories']:
        boundary = start
        for episode in row['episodes']:
            if episode['end_s'] <= start or episode['start_s'] >= end:
                continue
            points = episode['points']
            if points[0]['time_s'] != episode['start_s'] or points[-1]['time_s'] != episode['end_s']:
                raise ValueError('Executed episode is missing its boundary knots')
            for a,b in zip(points,points[1:]):
                lo,hi = max(start,a['time_s']),min(end,b['time_s'])
                if hi <= lo:
                    continue
                if lo != boundary:
                    raise ValueError(f'Uncovered/overlapping PVA interval for {row["vehicle_id"]} at {boundary}')
                boundary = hi
                height = levels[episode['level_id']]
                zs = [height]
                if episode['attached_cabin']:
                    breaks = [v for travel in travels
                              for v in (travel['start_s'], travel['end_s']) if lo<v<hi]
                    zs = [lift_height(window,t) for t in (lo,hi,*breaks)]
                yield (row['vehicle_id'],lo,hi,episode['level_id'],
                       pva_control(a,b,PLANAR,3),min(zs),max(zs))
        if boundary != end:
            raise ValueError(f'Executed PVA stops at {boundary} for {row["vehicle_id"]}, expected {end}')


def browser_payload(html, name):
    pattern = ('<script id="'+name+'" type="application/json">(.*?)</script>').encode()
    match = re.search(pattern, html, re.S)
    if match is None:
        raise ValueError('Missing exact current browser payload: ' + name)
    return json.loads(match.group(1))


def checked_session(bundle, report, trace_path):
    """Bind the existing verification receipts to the exact files actually served."""
    refs = {
        'build_report_sha256': native.digest(bundle/'browser-build-report.json'),
        'html_sha256': native.digest(bundle/'index.html'),
        'runtime_manifest_sha256': native.digest(bundle/'runtime-manifest.json'),
        'test_sha256': native.digest(ROOT/'tests/check_building_fleet_lab3003_browser.cjs'),
    }
    build = json.loads((bundle/'browser-build-report.json').read_bytes())
    runtime = json.loads((bundle/'runtime-manifest.json').read_bytes())
    if (build['format'] != 'solidcraftbot.building-fleet-browser-build/1'
            or build['passed'] is not True or build['bundle_only']
            or not build['inputs'].get('lab3003_preview') or build['vehicle_count'] != 6
            or runtime['inputs']['lab3003_reserved'] is not True
            or runtime['qualification'] != build['qualification']
            or build['runtime_manifest']['sha256'] != refs['runtime_manifest_sha256']
            or build['files']['index.html']['sha256'] != refs['html_sha256']):
        raise ValueError('A successful current compact lab-plus-fleet build is required')
    native.verify_pins(build['source_files_sha256'])
    cache_path = native.project_path(runtime['inputs']['static_runtime_cache'])
    world_path = native.project_path(Path(build['inputs']['walkthrough_export']) / walkthrough_world.REPORT)
    cache = json.loads(cache_path.read_bytes())
    if cache['derivation_inputs']['original_world_report'] != json.loads(world_path.read_bytes()):
        raise ValueError('Fleet runtime and combined viewer must bind the same native world receipt')
    for relative, row in build['files'].items():
        path = native.project_path(bundle / relative)
        if not path.is_relative_to(bundle) or path.stat().st_size != row['bytes'] or native.digest(path) != row['sha256']:
            raise ValueError('Changed compact browser file: ' + relative)
    if (report['format'] != 'solidcraftbot.building-fleet-lab3003-live-webgl/1'
            or report['passed'] is not True or report['inputs'] != refs
            or report['trace_sha256'] != native.digest(trace_path)
            or report['playback']['page_clock_overridden'] is not False):
        raise ValueError('A full unmodified-clock WebGL run for the exact build and trace is required')
    return refs, build['qualification'], {name: row['sha256'] for name,row in runtime['files'].items()}


def trace_intervals(stream, browser, refs, qualification, runtime_pins, levels, identities, audit):
    """Reject capture gaps instead of inferring execution from nearby snapshots."""
    header = json.loads(next(stream))
    if (header.pop('type', None) != 'header'
            or header.pop('format', None) != 'solidcraftbot.building-fleet-lab3003-motion-trace/1'
            or header.pop('vehicle_count', None) != len(identities)
            or header.pop('qualification', None) != qualification or header != refs):
        raise ValueError('The motion trace header differs from the browser build')

    sequence = count = null_windows = 0
    wall = clock = covered = 0.
    session = reservation = terminal = last_presentation = None
    observed_release = []
    occupied = {vehicle:set() for vehicle in identities}
    for line in stream:
        row = json.loads(line)
        kind = row['type']
        if terminal is not None:
            raise ValueError('Motion data occurs after trace termination')
        if kind == 'end':
            terminal = row
            continue
        if (row['sequence'] != sequence+1 or not math.isfinite(row['wall_s']) or row['wall_s'] < wall):
            raise ValueError('Missing or reordered browser observation')
        sequence, wall = row['sequence'], row['wall_s']
        if kind in {'worker_command', 'worker_ack'}:
            if (kind=='worker_command' and row['command']['command']['action']=='lab3003_docked'
                    or kind=='worker_ack' and row['ack']['action']=='lab3003_docked'):
                observed_release.append(row)
            continue
        if kind == 'presentation':
            last_presentation = row
            if row.get('drawn') == len(identities):
                for rendered in row['states']:
                    point = rendered['pose_xyz_mm']
                    audit(rendered['id'], row['display_s'], row['display_s'], rendered['level_id'],
                          [point], point[2], point[2], 'sampled rendered state')
            continue
        if kind != 'worker_state':
            raise ValueError('Unexpected worker event prevents an execution claim: ' + kind)

        state = row['state']
        if not count:
            session, reservation = state['session_id'], state['lab3003_reservation_id']
            if (not session or not reservation or state['model_time_s'] != 0
                    or state['lab3003_reserved'] is not True or state['source_files_sha256'] != runtime_pins):
                raise ValueError('The original reserved boot and exact sources must be observed')
        model_s = state['model_time_s']
        if (state['session_id'] != session or state['lab3003_reservation_id'] != reservation
                or not math.isfinite(model_s) or model_s < clock or state['status'] != 'ready'
                or state['execution_host'] != 'browser_wasm_worker' or state['recording_fallback'] is not False
                or sorted(item['id'] for item in state['states']) != sorted(identities)):
            raise ValueError('The observed fleet left its exact live session')
        clock = model_s
        count += 1
        for item in state['states']:
            point = item['pose_xyz_mm']
            occupied[item['id']].add(item['level_id'])
            audit(item['id'], clock, clock, item['level_id'], [point], point[2], point[2], 'worker state')
        window = state['executed_window']
        if window is None:
            null_windows += 1
            continue
        if not 0. <= window['start_s'] < window['end_s'] <= clock:
            raise ValueError('An executed window escapes its observed clock')
        if window['start_s'] > covered:
            raise ValueError(f'Executed fleet PVA omitted {covered:.3f}–{window["start_s"]:.3f} seconds')
        if window['end_s'] <= covered:
            continue
        for value in vehicle_intervals(window, covered, window['end_s'], levels, identities):
            audit(*value, 'executed PVA')
        covered = window['end_s']

    if (not terminal or terminal['passed'] is not True or covered != clock
            or terminal['worker_model_s'] != clock or browser['worker_model_s'] != clock
            or terminal.get('errors') != [] or browser['worker_observations'] != count
            or last_presentation is None or last_presentation != browser['end'] or last_presentation['sequence'] != terminal['sequence']
            or last_presentation['release'] != 'confirmed' or not browser.get('arm_overlap')
            or not browser.get('lap_overlap') or not browser.get('pivot')
            or observed_release != [browser['release_command'], browser['release_ack']]
            or observed_release[0]['command']['command']['reservation_id'] != reservation
            or observed_release[1]['ack']['reservation_id'] != reservation
            or observed_release[1]['ack']['id'] != observed_release[0]['command']['id']
            or not observed_release[0]['sequence'] < observed_release[1]['sequence'] < terminal['sequence']
            or observed_release[1]['ack']['session_id'] != session
            or observed_release[1]['ack']['lab3003_reserved'] is not False
            or state['lab3003_reserved'] is not False or not count):
        raise ValueError(f'The complete released session and fleet curve coverage are required (through {covered:.3f} of {clock:.3f} s)')
    return {'session_id':session, 'fleet_model_time_s':[0.,clock], 'worker_observations':count,
            'worker_null_windows':null_windows,
            'occupied_levels':{vehicle:sorted(values) for vehicle,values in occupied.items()}}


def check(bundle, browser_path, trace_path):
    bundle = native.project_path(bundle)
    browser_path, trace_path = map(native.project_path, (browser_path, trace_path))
    browser = json.loads(browser_path.read_bytes())
    refs, qualification, pins = checked_session(bundle, browser, trace_path)
    html = (bundle/'index.html').read_bytes()
    payload = browser_payload(html, 'walkthrough-data')
    mesh = browser_payload(html, 'building-fleet-data')['vehicle_mesh']['scene']
    hull = merge_boxes(body_box(group) for group in mesh['groups'])
    levels = {row['id']:row['z_mm'] for row in payload['levels'] if row['id'] != 'ROOF'}
    identities = [f'BF{index:02}' for index in range(1,7)]
    envelopes = lab_envelopes(payload)
    smallest = {name:{'lower_bound_mm':math.inf} for name in envelopes}
    counts = {}

    def audit(ident, start, end, level, controls, z_min, z_max, kind):
        if ident not in identities or level not in levels:
            raise ValueError('Unknown observed vehicle or floor')
        bounds = fleet_box(controls, z_min, z_max, hull)
        counts[kind] = counts.get(kind,0) + 1
        for name, keepout in envelopes.items():
            lower = lower_distance(bounds, keepout)
            if lower < smallest[name]['lower_bound_mm']:
                smallest[name] = {'lower_bound_mm':lower, 'identity':ident, 'level_id':level,
                                  'fleet_interval_s':[start,end], 'source':kind,
                                  'fleet_envelope_mm':bounds}

    with trace_path.open() as stream:
        coverage = trace_intervals(stream, browser, refs, qualification, pins, levels, identities, audit)
    if not counts.get('executed PVA'):
        raise ValueError('No executed fleet motion intervals')
    passed = all(math.isfinite(v['lower_bound_mm']) and v['lower_bound_mm'] > 0 for v in smallest.values())
    cycle, lap = payload['lab3003_cf01_cycle'],payload['tr01_lap']
    return {
        'format':FORMAT, 'passed':passed, 'status':'separated' if passed else 'envelopes_overlap_unproven',
        'building_source':payload['scene_sources']['building'],
        'inputs':{**refs, 'browser_report_sha256':native.digest(browser_path),
                  'motion_trace_sha256':native.digest(trace_path),
                  'checker_sha256':native.digest(Path(__file__))},
        'coverage':{**coverage, 'checks':counts, 'station_model_time_s':[0.,cycle['duration_s']],
                    'lab_tr01_model_time_s':[0.,lap['duration_s']]},
        'minimum_separation':smallest, 'lab_swept_envelopes_mm':envelopes,
        'numerical_allowance_per_envelope_mm':ALLOWANCE_MM,
        'qualification':qualification,
        'scope':'Rendered model geometry for one complete, source-bound live browser session. '
                'Independent clocks: all audited fleet intervals against every modeled pose of each lab mechanism. '
                'Local lab-only contact/collision evidence remains separate. No claims about physical tolerances, '
                'hardware, personnel protection, loads, other sessions, or complete fleet mission coverage.',
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('bundle','browser-report','trace','output'):
        parser.add_argument('--'+name,type=Path,required=True)
    args = parser.parse_args()
    result = check(args.bundle,args.browser_report,args.trace)
    with native.project_path(args.output).open('x') as stream:
        json.dump(result,stream,indent=2,allow_nan=False)
        stream.write('\n')
    print(json.dumps({'passed':result['passed'],'status':result['status'],
                      'lower_bounds_mm':{k:v['lower_bound_mm'] for k,v in result['minimum_separation'].items()}}))
    raise SystemExit(0 if result['passed'] else 1)


if __name__ == '__main__':
    main()
