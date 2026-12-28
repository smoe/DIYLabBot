"""Build the local walkthrough overlay from a certified Lab 3.003 TR01 lap."""
import argparse
from array import array
import base64
import json
import math
from pathlib import Path
import sys

import build_building_walkthrough as browser
import building_stack
import building_walkthrough
import export_building_walkthrough_freecad as mesh
import lab3003_cf01_cycle
import lab3003_tr01_camera
import lab_layout_model as layout
import robot_spec as robot

ROOT = browser.ROOT


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def checked_file(ref):
    path = mesh.project_path(ref['file'])
    if mesh.digest(path) != ref['sha256']:
        raise ValueError('Changed lap artifact: '+str(path))
    return path


def certified_route(path, baseline):
    proof = read(path)
    if (proof.get('passed') is not True or proof.get('cover_on') is not True
            or proof['required_clearance_mm'] != 15 or proof['minimum_certified_clearance_mm'] < 15
            or not proof['floor_support']['passed'] or not proof['native_collision_clearance']['passed']
            or [p['direction'] for p in proof['direction_checks']] != ['forward', 'reverse']
            or any(not p['longitudinal']['passed'] or not p['no_stop_within_section']['passed']
                   for p in proof['direction_checks'])):
        raise ValueError('A complete 15 mm certificate including reverse docking is required')
    if proof['geometry_changes'] != {'body_ids': [], 'left_window_worktop': 'original_full_depth',
                                     'stools': 'original_rolling_stools'}:
        raise ValueError('The local lap requires the original window worktop and stool positions')
    mesh.verify_pins(proof['source_files_sha256'])
    route_path = checked_file(proof['motion_program'])
    native_path = checked_file(proof['native_model'])
    if proof['native_stock_sha256'] != baseline['native_builds']['building']['native_sha256']:
        raise ValueError('The checked route and building scene do not share the same native stock')
    program = read(route_path)
    route, = program['routes']
    if (route['duration_s'] != proof['model_duration_s'] or route['dock'] != proof['dock']
            or route['reversal'] != proof['reversal'] or route['direction_sections'] != proof['direction_sections']):
        raise ValueError('The playback points differ from the proven reverse-docking lap')
    return proof, route, native_path


def unpack(value, kind):
    result = array(kind)
    result.frombytes(base64.b64decode(value, validate=True))
    if sys.byteorder != 'little':
        result.byteswap()
    return result


def replacement_mesh(path, old_scene, lab, proof, stock):
    import FreeCAD as App
    import MeshPart
    sys.path.insert(0, str(ROOT/'scripts/freecad'))
    from solidcraftbot_freecad import world_shape

    old_groups = {group['id']: group for group in old_scene['groups']}
    tr = next(d for d in lab['device_instances'] if d['id'] == 'TR01')
    trans = lab['transform']
    room_source = read(mesh.project_path(lab['layout_source']['source']))
    instance = next(d for d in room_source['instances'] if d['id'] == 'TR01')
    provider = layout.provider('transporter')
    equipment = layout.instance_source(room_source, instance)
    cover = next(b for b in provider.expanded(equipment, provider.parameters(equipment),
                 layout.instance_variant(equipment, instance))['bodies'] if b['id'] == 'TransportCover')
    color = cover['appearance']['color']
    cover_style = {'color': [int(color[i:i+2], 16)/255 for i in (1, 3, 5)],
                   'opacity': cover['appearance']['opacity']}
    doc = App.openDocument(str(path))
    output = mesh.MeshBuilder()
    try:
        physical = {obj.Label: obj for obj in doc.Objects if obj.TypeId == 'Part::Feature'}
        replacements = {name: physical[name] for name in proof['geometry_changes']['body_ids']}
        vehicles = {tr['body_prefix']+name.removeprefix('TR01_'): obj
                    for name, obj in physical.items() if name.startswith('TR01_')}
        cover_id = tr['body_prefix']+'TransportCover'
        if cover_id not in vehicles or len(vehicles) != 57:
            raise ValueError('The checked native vehicle must include all 57 bodies and the cover')
        expected = set(vehicles)-{cover_id}
        if expected != {k for k in old_groups if k.startswith(tr['body_prefix'])}:
            raise ValueError('Incomplete stock TR01 scene mapping')
        camera, frame, camera_report = lab3003_tr01_camera.native_camera(lab, tr, physical, vehicles, proof, stock)
        shapes = {name: (world_shape(obj), old_groups.get(name) or {**cover_style, 'role': cover['role'], 'instance_id': 'TR01'})
                  for name, obj in {**replacements, **vehicles}.items()}
        for name, (shape, body) in camera.items():
            style = body['appearance']
            shapes[name] = (shape, {'color': [v/255 for v in style['color']], 'opacity': style['opacity'],
                                    'role': body['role'], 'instance_id': 'TR01'})
        for name, (shape, group) in shapes.items():
            if shape.isNull() or not shape.isValid() or not shape.Solids:
                raise ValueError('Invalid checked native shape: '+name)
            points, triangles, normals = mesh.native_face_mesh(shape, 1., .35, MeshPart)
            output.add(name, [mesh.rigid_point(trans, p) for p in points], triangles, group,
                       level_id=lab['level_id'], role=group['role'], instance_id=group['instance_id'],
                       normals=[mesh.rigid_point(trans, n, vector=True) for n in normals])
            output.groups[-1].update(laboratory_id=lab['id'])
        return output.result(), sorted(vehicles.keys() | camera.keys()), cover_id, frame, camera_report
    finally:
        App.closeDocument(doc.Name)


def replace_mesh(scene, replacement):
    changed = {group['id'] for group in replacement['groups']}
    old_indices = unpack(scene['indices_base64'], 'I')
    indices = array('I')
    groups = []
    for group in scene['groups']:
        if group['id'] in changed:
            continue
        offset = group['index_start']
        groups.append({**group, 'index_start': len(indices)})
        indices.extend(old_indices[offset:offset+group['index_count']])
    next_vertex = scene['vertex_count']
    next_index = len(indices)
    indices.extend(index+next_vertex for index in unpack(replacement['indices_base64'], 'I'))
    groups.extend({**g, 'index_start': g['index_start']+next_index} for g in replacement['groups'])
    result = {**scene, 'groups': groups, 'index_count': len(indices), 'indices_base64': mesh.packed(indices),
              'native_body_count': len(groups), 'vertex_count': next_vertex+replacement['vertex_count']}
    for key in ('positions_base64', 'normals_base64'):
        values = unpack(scene[key], 'f')
        values.extend(unpack(replacement[key], 'f'))
        result[key] = mesh.packed(values)
    result.pop('native_face_count', None)
    result['scope'] = 'Local checked native overlay for Lab 3.003 and the covered TR01'
    return result


def configuration(program, lab, proof, route, body_ids, cover_id):
    stop_id = 'tr01-runde'
    boundary = set(program['isolation']['body_ids'])
    objects = []
    states = {}
    for original in program['objects']:
        obj = dict(original)
        if obj['id'].startswith(lab['id']+'.') or boundary.intersection(obj['moving_body_ids']):
            # The stock lap was certified with the freezer closed and other
            # fixtures in their native reference poses.
            fixed = 'closed' if obj.get('asset') == 'freezer_minus20' else obj['reference_state']
            # Robot joints use their source reference value and are also
            # monitored through the arm session's home-state predicate.
            obj['initial_state'] = fixed
            states[obj['id']] = fixed
        objects.append(obj)
    program['objects'] = objects
    lab_stop = next(stop for stop in program['stops'] if stop['id'] == 'lab')
    entry = {**lab_stop['anchor'], 'opening': 'D3_003B'}
    building = building_stack.load(ROOT/program['scene_sources']['building']['source'])
    plan = building_stack.level_plan(building, lab['level_id'])
    eye, _ = building_walkthrough.building_camera(
        entry, plan, building_stack.parameters(building)['display_scale'],
        lab['transform'][2][3], program['settings']['eye_height_mm'])
    x, y, _ = route['points'][0]['pose_mm_rad']
    target = robot.transform(lab['transform'], [x, y, 620])
    program['stops'] = [*program['stops'], {**lab_stop, 'id': stop_id,
        'label': 'Labor 3.003 · TR01', 'eye_mm': eye, 'target_mm': target, 'anchor': entry}]
    program['default_stop'] = stop_id
    program['tr01_lap'] = {
        'stop_id': stop_id, 'scene': 'building', 'level_id': lab['level_id'],
        'laboratory_id': lab['id'], 'autoplay': False,
        'room_to_world': lab['transform'], 'body_ids': body_ids, 'cover_body_id': cover_id,
        'fixture_states': states,
        'parked_robots': [r['id'] for r in program['robots'] if r['id'].startswith(lab['id']+'.')],
        'points': route['points'], 'duration_s': route['duration_s'],
        'direction_sections': route['direction_sections'], 'reversal': route['reversal'],
        'length_mm': proof['length_mm'], 'minimum_clearance_mm': proof['required_clearance_mm'],
        'playback_rates': [1, 4, 8, 16], 'default_playback_rate': 8,
    }


def equivalent(a, b):
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(equivalent(value, b[key]) for key, value in a.items())
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(equivalent(x, y) for x, y in zip(a, b))
    if isinstance(a, float) and type(b) in (int, float):
        return math.isclose(a, b, rel_tol=0, abs_tol=1e-9)
    return a == b


def _lap_interval_boxes(lap, selected):
    """Refine the validated whole-lap envelope without sampling the curve."""
    import building_fleet_lab3003_clearance as bounds

    points = lap['points']
    if points[0]['time_s'] != 0 or points[-1]['time_s'] != lap.get('duration_s'):
        return []
    room = lap['room_to_world']
    dock = robot.transform(room, [*points[0][bounds.PLANAR[0]][:2], 0.])
    covered = bounds.merge_boxes(selected(body) for body in lap['body_ids'])
    # Keep the original dock as the rotation centre for every interval.
    hull = tuple(value - dock[i % 3] for i, value in enumerate(covered))
    result = []
    for left, right in zip(points, points[1:]):
        controls = bounds.pva_control(left, right, bounds.PLANAR, 3)
        world = [robot.transform(room, [x, y, 0.]) for x, y, _ in controls]
        result.append((left['time_s'], right['time_s'], bounds.fleet_box(world, dock[2], dock[2], hull)))
    return result


def _parked_arm_box(cycle, lap, groups, selected):
    """Bound the checked home pose only during the covered drive after return."""
    import building_fleet_lab3003_clearance as bounds

    arm = cycle.get('arm_motion', {})
    home = arm.get('home_deg', [])
    tool = arm.get('tool', {})
    returns = cycle.get('return_samples', [])
    tracks = arm.get('return_samples', [])
    end = cycle['steps'][-1] if cycle.get('steps') else {}
    ids = [row['id'] for row in returns]
    samples = cycle.get('samples', [])
    if (not lap.get('half_turn') or not cycle.get('docked_start') or cycle.get('arm_motion_checked') is not True
            or end.get('phase') != 'transport_ready' or end.get('transport_ready') is not True
            or end.get('arm_clear') is not True or end.get('cover_removed') is not False
            or end.get('time_s') != cycle.get('duration_s') or end.get('seated') != []
            or len(ids) != 2 or len(set(ids)) != 2 or end.get('returned') != ids
            or [row['id'] for row in tracks] != ids or [row['id'] for row in samples] != ids[::-1]
            or any(row.get('carrier_body_id') not in lap['body_ids'] for row in samples)
            or len(home) != 6 or not tool.get('bodies') or not tool.get('reference_gap_mm')):
        return None
    # checkedArm in the viewer also verifies every endpoint of the arm and jaws.
    for track in tracks:
        if (not track.get('points') or not track.get('jaw_points')
                or track['points'][-1].get('positions_rad') != list(map(math.radians, home))
                or track['jaw_points'][-1].get('positions_mm') != [tool['reference_gap_mm']]):
            return None
    transform = robot.identity()
    boxes = [selected(name) for name in groups if name.startswith('Lab3003_ArmC_')]
    for joint, angle, ref in zip(arm['joints'], home, arm['reference_deg'], strict=True):
        transform = robot.multiply(transform, bounds.rotation(joint, math.radians(angle-ref)))
        boxes.extend(bounds.transform_box(transform, selected(name)) for name in joint['body_ids'])
    # At the reference gap the tool has no additional finger translation.
    boxes.extend(bounds.transform_box(transform, selected(row['id'])) for row in tool['bodies'])
    return bounds.padded(bounds.merge_boxes(boxes))


def qualify_interactive_lab_doors(payload):
    """Check swept native leaves and fittings against every composed lab motion."""
    import building_fleet_lab3003_clearance as bounds
    from check_lab3003_cf01_transfer_freecad import _swept_box, lower_distance
    from walkthrough_mechanisms import COLD_STORAGE

    policies = read(building_walkthrough.SOURCE)['mechanisms']['equipment']
    lap = payload['tr01_lap']
    cycle = payload.get('lab3003_cf01_cycle', {})
    fixtures = [config['fixture_states'] for config in (lap, cycle.get('docked_start')) if config]
    groups = {g['id']: g for g in payload['scenes']['building']['groups']}
    proofs = {}
    blocked_intervals = {}
    lap_boxes = None
    truck = 'covered TR01 and cassette'
    arm = 'ArmC and carried tubes'
    parked = None
    envelopes = None

    def selected(ident):
        return bounds.body_box(groups[ident])

    for obj in payload['objects']:
        ident = obj['id']
        joint = obj.get('joint', {})
        cold = obj.get('asset') in COLD_STORAGE
        if (joint.get('type') != 'revolute' or obj.get('parent_object_id') or
                not all(ident in states for states in fixtures) or
                not (cold or obj.get('mechanism') == 'room_door' or
                     'Door' in joint.get('id', '') or 'Flap' in joint.get('id', ''))):
            continue
        initial = obj.get('initial_state', obj['reference_state'])
        previous = payload.get('interactive_lab_door_checks', {}).get(ident, {})
        desired = policies[obj['asset']]['initial_state'] if cold else initial
        if cold and (desired != 'closed' or desired not in obj['states']):
            raise ValueError('Cold-storage fixture differs from its source: ' + ident)
        adjust = cold and (obj['reference_state'] != desired and
                           (initial != desired or previous.get('startup_state') == desired or
                            any(states[ident] != desired for states in fixtures)))
        if adjust and not all(states[ident] == initial for states in fixtures):
            raise ValueError('Missing or inconsistent original motion fixture: ' + ident)
        if envelopes is None:
            if cycle.get('arm_motion'):
                envelopes = bounds.lab_envelopes(payload)
                parked = _parked_arm_box(cycle, lap, groups, selected)
            else:
                envelopes = {truck: bounds.covered_lap_envelope(lap, selected)}
                if cycle:
                    envelopes['CF01 and supported tubes'] = bounds.padded(bounds.merge_boxes(bounds.station_envelopes(cycle, selected)))
        ref = obj['states'][obj['reference_state']]
        sweep = bounds.padded(bounds.merge_boxes(_swept_box(selected(body), robot.identity(), {
            'type': 'revolute', 'axis': joint['axis'], 'origin': joint['origin_mm'],
            'limits': tuple(value - ref for value in joint['limits_deg'])}) for body in obj['moving_body_ids']))
        distances = {name: lower_distance(sweep, bound) for name, bound in envelopes.items()}
        required = lap['minimum_clearance_mm']
        if not math.isfinite(required) or required <= 0:
            raise ValueError('A positive laboratory clearance is required')
        if min(distances.values()) < required:
            if adjust:
                raise ValueError('Cold-storage swing lacks clearance from the displayed motion: ' + ident)
            # Only a cabinet leaf with a checked closed pose may depend on
            # TR01 time. The station must clear its entire swing.
            if (cold or obj.get('mechanism') == 'room_door' or initial != 'closed'
                    or any(states[ident] != 'closed' for states in fixtures)
                    or not any(groups[body].get('role') == 'hinged_cabinet_door' for body in obj['moving_body_ids'])
                    or any(gap < required for name, gap in distances.items() if name not in (truck, arm))):
                continue
            drive_only = distances.get(arm, math.inf) < required
            if drive_only and (parked is None or lower_distance(sweep, parked) < required):
                continue
            if lap_boxes is None:
                lap_boxes = _lap_interval_boxes(lap, selected)
            if not lap_boxes:
                continue
            blocked = []
            minimum = math.inf
            for start, end, box in lap_boxes:
                gap = lower_distance(sweep, box)
                minimum = min(minimum, gap)
                if gap < required:
                    if blocked and blocked[-1][1] == start:
                        blocked[-1][1] = end
                    else:
                        blocked.append([start, end])
            if blocked or drive_only:
                # Never turn a parked-only clearance into an all-cycle proof.
                if blocked and blocked != [[0, lap['duration_s']]]:
                    blocked_intervals[ident] = blocked
                continue
            distances[truck] = minimum
        proofs[ident] = {'reference_state': obj['reference_state'], 'startup_state': desired,
                         'required_clearance_mm': required, 'lower_bounds_mm': distances,
                         'scope': 'Entire rendered door swing against every composed laboratory motion.'}
        if adjust:
            obj['initial_state'] = desired
            for states in fixtures:
                states[ident] = desired
    payload['interactive_lab_door_checks'] = proofs
    payload['lab_door_blocked_intervals_s'] = blocked_intervals
    if proofs or blocked_intervals:
        checks_sources = (Path(__file__), Path(bounds.__file__), building_walkthrough.SOURCE,
                          ROOT/'scripts/check_lab3003_cf01_transfer_freecad.py',
                          ROOT/'scripts/tr01_floor_motion.py', ROOT/'scripts/robot_spec.py')
        # These proofs can apply to an archived, byte-bound mesh as well. Keep
        # current proof dependencies distinct from its historical input pins.
        payload['interactive_lab_door_check_sources_sha256'] = {
            file.relative_to(ROOT).as_posix(): mesh.digest(file) for file in checks_sources}


def configure_cf01_cycle(program, lab, scene, *, cycle=None, truck=None):
    """Bind the simulated station trace to the already checked native bodies."""
    cycle = lab3003_cf01_cycle.compile_cycle() if cycle is None else cycle
    truck = program['tr01_lap'] if truck is None else truck
    if mesh.project_path(lab['layout_source']['source']) != layout.SOURCE:
        raise ValueError('The CF01 sequence requires the checked L01 equipment layout')
    source = layout.load(validate_builds=False)
    item = next(entry for entry in source['instances'] if entry['id'] == 'CF01')
    devices = {device['id']: device for device in lab['device_instances']}
    device = devices[item['id']]
    provider = layout.provider(item['asset'])
    spec = layout.instance_source(source, item)
    parameters = provider.parameters(spec)
    expanded = provider.expanded(spec, parameters)
    reference = provider.pose(spec, parameters, item['pose'])
    source_joints = {joint['id']: joint for joint in expanded['joints']}
    groups = {group['id'] for group in scene['groups']}
    prefix = device['body_prefix']
    world = device['world_pose']

    def binding(name, *, additional_components=()):
        joint = source_joints[name]
        components = (joint['child'], *additional_components)
        ids = [prefix+body['id'] for body in expanded['bodies'] if body['component'] in components]
        if not ids or set(ids) - groups:
            raise ValueError('Native CF01 joint body coverage is incomplete: '+name)
        return {
            'type': 'prismatic' if joint['type'] == 'slider' else joint['type'],
            'origin_mm': robot.transform(world, joint['origin']),
            'axis': [sum(row[i]*joint['axis'][i] for i in range(3)) for row in world[:3]],
            'reference_value': reference[name],
            'body_ids': ids,
        }

    concealed_tubes = {
        prefix+body['id'] for body in expanded['bodies']
        if body['role'] in ('illustrative_tube', 'closed_cap_envelope')
    }
    if not concealed_tubes or concealed_tubes - groups or reference['TubeLift'] != 0:
        raise ValueError('The CF01 sequence starts with an empty rotor and parked tube lift')
    for sample in cycle['samples']:
        slot = f"{sample['slot']:02d}"
        carrier = devices['TR01']['body_prefix']+sample['id']
        rotor = [prefix+'Tube'+slot, prefix+'ClosedCap'+slot]
        if carrier not in truck['body_ids'] or set(rotor) - concealed_tubes:
            raise ValueError('The simulated load must map to a carried tube and a native CF01 pocket')
        sample.update(carrier_body_id=carrier, rotor_body_ids=rotor)

    stop = next(value for value in program['stops'] if value['id'] == 'lab')
    target = robot.transform(world, [0, 0, parameters['lid_z']])
    x, y, z = [row[3] for row in device['bound_pose'][:3]]
    eye = robot.transform(lab['transform'], [x+620, y+410, z+1070])
    program['stops'].append({**stop, 'id': 'cf01-zyklus', 'label': 'Labor 3.003 · CF01',
                             'eye_mm': eye, 'target_mm': target})
    joints = {
        'lid': binding('Lid'),
        'rotor': binding('Rotor', additional_components=('PresentedTube',)),
        'latches': [binding(name) for name in ('LatchLeft', 'LatchRight')],
    }
    if 'pusher_mm' in cycle['steps'][0]:
        joints['pusher'] = binding('Lift')
    if cycle.get('open_lid_indexing'):
        joints['brakes'] = [{**binding(name), 'release_mm': source_joints[name]['limits'][1]}
                            for name in ('BrakeUpper', 'BrakeLower')]
    cycle.update(scene='building', stop_id='cf01-zyklus', playback_rate=4, joints=joints,
                 empty_rotor_body_ids=sorted(concealed_tubes),
                 cutaway_body_id=prefix+'CommandLid',
                 cover_body_id=truck['cover_body_id'])
    if cycle['cutaway_body_id'] not in joints['lid']['body_ids']:
        raise ValueError('The optical cutaway requires the native command lid')
    program['source_files_sha256'] = browser.merge_pins(program['source_files_sha256'], cycle['source_files_sha256'])
    mesh.verify_pins(program['source_files_sha256'])
    program['lab3003_cf01_cycle'] = cycle


def build(baseline_dir, cert, output, *, program=None):
    baseline = read(baseline_dir/'build-report.json')
    if not baseline['passed']:
        raise ValueError('A verified native walkthrough baseline is required')
    for name, filename in (('native_mesh','native-mesh.json'), ('manifest','manifest.json')):
        if mesh.digest(baseline_dir/filename) != baseline['artifact_sha256'][name]:
            raise ValueError('Changed stock walkthrough artifact: '+filename)
    stock_ref = baseline['native_builds']['building']
    stock_report = mesh.project_path(stock_ref['report'])
    if mesh.digest(stock_report) != stock_ref['report_sha256']:
        raise ValueError('Changed native stock build report')
    stock = read(stock_report)
    # These dependencies carry the explicit Lab 3.003 delta; other native
    # building dependencies still have to match the stock scene.
    lab_delta = {
        'model/building-stack.shared.json', 'model/building-laboratories.schema.json',
        'model/building-doors.shared.json', 'model/furnishings/building-laboratories.json',
        'scripts/building_laboratories.py',
    }
    mesh.verify_pins({name: sha for name, sha in stock['source_files_sha256'].items() if name not in lab_delta})
    previous = read(baseline_dir/'manifest.json')
    proof, route, native_path = certified_route(cert, baseline)
    print('Compiling local walkthrough and fixture states', flush=True)
    if program is None:
        program = browser.add_monitor_wall(building_walkthrough.compile())
    mesh.verify_pins(program['source_files_sha256'])
    lab = next(v for v in program['laboratories'] if v['id'] == 'Lab3003')
    previous_lab = next(v for v in previous['laboratories'] if v['id'] == 'Lab3003')
    if not equivalent(lab['transform'], previous_lab['transform']):
        raise ValueError('The checked native overlay requires the same room transform')
    if not equivalent([d for d in lab['device_instances'] if d['id'] != 'TR01'],
                      [d for d in previous_lab['device_instances'] if d['id'] != 'TR01']):
        raise ValueError('Unverified changes in the stock device placement')
    device = next(v for v in lab['device_instances'] if v['id'] == 'TR01')
    tr = device['bound_pose']
    dock = [tr[0][3], tr[1][3], math.degrees(math.atan2(tr[1][0], tr[0][0]))%360]
    if not all(abs(v-w) < 1e-8 for v,w in zip(dock, proof['dock']['arrival_mm_deg'])):
        raise ValueError('Dock pose differs from the certificate')
    source = read(baseline_dir/'native-mesh.json')['scenes']['building']
    print('Tessellating certified covered TR01 against the original room geometry', flush=True)
    replacements, ids, cover_id, frame, camera_report = replacement_mesh(native_path, source, lab, proof, stock)
    scene = replace_mesh(source, replacements)
    isolated = {group['id'] for group in scene['groups'] if group.get('laboratory_id') == lab['id']}
    program['isolation']['body_ids'] = sorted(set(program['isolation']['body_ids']) | isolated)
    configuration(program, lab, proof, route, ids, cover_id)
    configure_cf01_cycle(program, lab, scene)
    camera_report.update(lab3003_tr01_camera.assign_monitor(program['camera_wall'], lab, device, frame))
    payload = {**program, 'scenes': {'building': scene}}
    qualify_interactive_lab_doors(payload)
    output.mkdir(parents=True)
    index = output/'index.html'
    index.write_text(browser.embed_html(browser.TEMPLATE.read_text(), payload), encoding='utf-8')
    report = {'passed': True, 'html_sha256': mesh.digest(index), 'baseline_mesh_sha256': baseline['artifact_sha256']['native_mesh'],
              'certificate_sha256': mesh.digest(cert), 'native_model': proof['native_model'],
              'motion_program': proof['motion_program'], 'vehicle_bodies': ids, 'cover_body': cover_id,
              'local_view': program['default_stop'], 'time_s': route['duration_s'],
              'default_playback_rate': program['tr01_lap']['default_playback_rate'],
              'autoplay': program['tr01_lap']['autoplay'],
              'onboard_camera': camera_report,
              'cf01_cycle': program['lab3003_cf01_cycle'],
              'viewer_source_sha256': {str(path.relative_to(ROOT)): mesh.digest(path) for path in
                   (Path(__file__), Path(lab3003_tr01_camera.__file__), Path(lab3003_cf01_cycle.__file__),
                    browser.TEMPLATE, browser.SEMINAR_SCRIPT, ROOT/'scripts/walkthrough_tr01_lap.js',
                    ROOT/'scripts/camera_monitor_wall.js', ROOT/'scripts/walkthrough_lab3003_cf01.js')},
              'reversal': route['reversal'],
              'scope': 'Local covered-TR01 preview with the original worktop and the checked forward and reverse PVA knots.'}
    (output/'tr01-preview-report.json').write_text(json.dumps(report, indent=2)+'\n', encoding='utf-8')
    print(index, flush=True)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('baseline', 'certificate', 'output-dir'):
        parser.add_argument('--'+name, type=mesh.project_path, required=True)
    args = parser.parse_args()
    build(args.baseline, args.certificate, args.output_dir)


if __name__ == '__main__':
    main()
