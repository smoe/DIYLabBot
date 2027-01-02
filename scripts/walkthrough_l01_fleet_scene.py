"""Bind the checked L01 workcell to one presentation variant of the Lab 3.003 mesh."""
import base64
import gzip
from itertools import product
import math
import struct

from build_lab3003_tr01_walkthrough import replace_mesh, unpack
from export_building_walkthrough_freecad import MeshBuilder
from lab3003_orders import load_fleet_protocol
import lab_layout_model as layout
from robot_spec import identity, inverse, multiply, transform


LAB = 'Lab3003'
COLORS = {'TR01': '#008787', 'TR02': '#da781c', 'TR03': '#7663bc'}


def _translation(xyz):
    result = identity()
    for i, value in enumerate(xyz):
        result[i][3] = value
    return result


def _frame(lab, lap, preview, offset):
    """Reject a wrong lab, reflection, tilt or rescaling of the verified tracks."""
    matrix = lab['transform']
    if (lab['area'] != 'R3_003' or lab['level_id'] != 'OG3' or lap['laboratory_id'] != LAB
            or lap['room_to_world'] != matrix or lab['layout_source'] != preview['definition']['layout']
            or matrix[2][:3] != [0, 0, 1] or matrix[3] != [0, 0, 0, 1]
            or abs(matrix[0][0]*matrix[1][1] - matrix[0][1]*matrix[1][0] - 1) > 1e-8
            or any(not math.isclose(value, expected, abs_tol=1e-8)
                   for row, reference in zip(multiply(inverse(matrix), matrix), identity())
                   for value, expected in zip(row, reference))):
        raise ValueError('The fleet requires the same rigid, upright 3.003 frame and L01 equipment')
    return multiply(matrix, _translation(offset))


def _parts(encoded):
    """Read the workcell export's link-local quarter-mm triangles, omitting its room shell."""
    raw = gzip.decompress(base64.b64decode(encoded, validate=True))
    if len(raw) < 8:
        raise ValueError('Missing L01 workcell mesh header')
    count, groups = struct.unpack_from('<II', raw)
    offset = 8 + count*6
    vertices = [[x/4 for x in point] for point in struct.iter_unpack('<hhh', raw[8:offset])]
    parts = {}
    for _ in range(groups):
        if offset+8 > len(raw):
            raise ValueError('Missing L01 workcell mesh group')
        kind, length = struct.unpack_from('<II', raw, offset)
        offset += 8
        if length % 3 or offset+4*length > len(raw):
            raise ValueError('Incomplete L01 workcell triangles')
        triangles = list(struct.iter_unpack('<III', raw[offset:offset+4*length]))
        offset += 4*length
        if kind < 6:
            continue
        if kind in parts or not triangles:
            raise ValueError('Duplicate or empty L01 link mesh')
        index = dict.fromkeys(i for face in triangles for i in face)
        if max(index) >= count:
            raise ValueError('Out-of-range L01 mesh index')
        mapping = {original: i for i, original in enumerate(index)}
        parts[kind] = ([vertices[i] for i in index],
                       [[mapping[i] for i in face] for face in triangles])
    if offset != len(raw):
        raise ValueError('Invalid L01 workcell mesh length')
    return parts


def _add(mesh, name, geometry, color, opacity=1, *, frame=None, role='fleet_visual'):
    points, faces = geometry
    if frame is not None:
        points = [transform(frame, p) for p in points]
    if isinstance(color, str):
        color = [v/255 for v in bytes.fromhex(color[1:])]
    key = LAB + '_L01_' + name
    mesh.add(key, points, faces, {'color': color, 'opacity': opacity}, role=role,
             level_id='OG3', instance_id='L01.' + name)
    mesh.groups[-1]['laboratory_id'] = LAB
    return key


def _person(traffic):
    """Display a simple human marker inside the recorded obstacle envelope."""
    radius = traffic['settings']['person']['radius_mm']
    height = traffic['person_full_envelope']['max'][2]
    points, faces = [], []
    # The marker faces the right worktop, with feet on the aisle side.
    for dx, dy, z, rx, ry, rz, lean in (
            (-.64, -.32, .25, .19, .2, .25, 0), (-.64, .32, .25, .19, .2, .25, 0),
            (-.51, 0, .63, .35, .65, .21, .29), (-.13, 0, .91, .44, .42, .08, 0),
            (-.29, -.69, .66, .18, .16, .15, 0), (-.29, .69, .66, .18, .16, .15, 0)):
        for i in range(9):
            lat = math.pi*(i/8-.5)
            for j in range(12):
                lon = math.tau*j/12
                a = len(points)
                points.append([(dx+lean*math.sin(lat)+rx*math.cos(lat)*math.cos(lon))*radius,
                               (dy+ry*math.cos(lat)*math.sin(lon))*radius,
                               (z+rz*math.sin(lat))*height])
                if i:
                    b = a+1 if j < 11 else a-11
                    faces.extend(((a-12, b-12, a), (b-12, b, a)))
    return points, faces


def _moving_parts(mesh, parts, preview, program):
    bodies = {}
    for index, mission in enumerate(program['missions']):
        vehicle = mission['id']
        for kind, label, color in ((7, 'Chassis', COLORS[vehicle]), (8, 'Cover', '#92d8e0'),
                                    (9, 'Cargo', '#f34c53')):
            name = _add(mesh, vehicle + '_' + label, parts[kind], color, .24 if kind == 8 else 1)
            bodies[name] = kind + (200 + index*20 if index else 0)
    for actor, definition in preview['actors'].items():
        for i, label in enumerate([*definition['links'], 'Tool', 'FingerLeft', 'FingerRight']):
            kind = definition['kind'] + i
            color = '#3e5364' if i in (0, 3, 5, 7) else '#e6b246' if i >= 8 else '#769fb9'
            bodies[_add(mesh, actor + '_' + label, parts[kind], color)] = kind
    bodies[_add(mesh, 'Person', _person(program['traffic']), '#c87358', role='person_marker')] = 300
    return bodies


def _mount(recipe):
    """Use the layout's open-riser recipe also for the additional arm and raised ArmC."""
    outer, inner = recipe['ops']
    if [(op['kind'], op['action']) for op in (outer, inner)] != [('box', 'create'), ('box', 'cut')]:
        raise ValueError('Unsupported L01 arm riser recipe')
    vertices, faces = [], []
    for box in (outer, inner):
        x, y = box['origin'][:2]
        w, d = box['size'][:2]
        for z in (-outer['size'][2], 0):
            vertices.extend(((x, y, z), (x+w, y, z), (x+w, y+d, z), (x, y+d, z)))
    for i in range(4):
        j = (i+1) % 4
        for a, b, c, d in ((i, j, j+4, i+4), (i+8, i+12, j+12, j+8),
                           (i+4, j+4, j+12, i+12), (i, i+8, j+8, j)):
            faces.extend(((a, b, c), (a, c, d)))
    return vertices, faces


def _additional_racks(mesh, scene, equipment, devices, preview, world):
    """Instance the original racks, leaving their first tube slot for the dynamic cargo."""
    xyz = unpack(scene['positions_base64'], 'f')
    indices = unpack(scene['indices_base64'], 'I')
    for rack in preview['definition']['additional_racks']:
        source = devices[rack['source_instance']]
        base = source['standalone_pose']
        delta = [v-base[i][3] for i, v in enumerate(rack['xyz_mm'])]
        frame = multiply(multiply(world, _translation(delta)), inverse(source['transform']))
        for g in equipment[source['id']]:
            label = g['id'].removeprefix(source['body_prefix'])
            if label == 'Tube01':
                continue
            start = g['index_start']
            local = indices[start:start+g['index_count']]
            mapping = {v: i for i, v in enumerate(dict.fromkeys(local))}
            points = [xyz[v*3:v*3+3] for v in mapping]
            faces = [[mapping[v] for v in local[i:i+3]] for i in range(0, len(local), 3)]
            _add(mesh, rack['id'] + '_' + label, (points, faces), g['color'], g['opacity'], frame=frame)


def _display_checks(lab, offset, parts, program, groups):
    """Sample the two limiting ends of this shorter room, separately from the native proof."""
    local = inverse(lab['transform'])

    def room_points(group):
        bounds = group['bounds_mm']
        return [transform(local, p) for p in product(*zip(bounds['min'], bounds['max']))]

    fridge = room_points(groups[LAB + '_Fridge01_OuterDoor'])
    left, rear = min(p[0] for p in fridge), max(p[1] for p in fridge)
    stool = min(p[1] for name, g in groups.items() if name.startswith(LAB + '_Stool') for p in room_points(g))
    car = parts[7][0]
    corners = [(x, y) for x in (min(p[0] for p in car), max(p[0] for p in car))
               for y in (min(p[1] for p in car), max(p[1] for p in car))]
    front = entrance = cold = stools = math.inf
    count = 0
    for trajectory in program['traffic']['trajectories']:
        for _, (x, y, yaw), *_ in trajectory['points']:
            c, s = math.cos(yaw), math.sin(yaw)
            count += 1
            for u, v in corners:
                px, py = x+offset[0]+u*c-v*s, y+offset[1]+u*s+v*c
                front = min(front, layout.room.window_front(lab['evaluated_parameters_mm'], px) - py)
                entrance = min(entrance, py)
                cold = min(cold, max(left-px, py-rear))
                stools = min(stools, stool-py)
    if not count or min(front, entrance, cold, stools) <= 0:
        raise ValueError('L01 display overlaps the 3.003 perimeter at a vehicle knot')
    return {'vehicle_knots': count, 'window_front_y_gap_mm': front, 'entrance_y_gap_mm': entrance,
            'fridge_open_leaf_corner_gap_mm': cold, 'stools_y_gap_mm': stools,
            'native_building_clearance_checked': False}


def scene_binding(payload, preview, program):
    """Append the alternative meshes once. All original bodies remain available after playback."""
    lab, = (r for r in payload['laboratories'] if r['id'] == LAB)
    scene = payload['scenes']['building']
    groups = {g['id']: g for g in scene['groups']}
    offset = load_fleet_protocol()['display_offset_mm']
    world = _frame(lab, payload['tr01_lap'], preview, offset)
    devices = {d['id']: d for d in lab['device_instances']}
    equipment = {}
    for g in scene['groups']:
        if g.get('laboratory_id') == LAB:
            equipment.setdefault(g['instance_id'], []).append(g)
    parts = _parts(preview['mesh'])
    checks = _display_checks(lab, offset, parts, program, groups)
    mesh = MeshBuilder()
    bodies = _moving_parts(mesh, parts, preview, program)
    _add(mesh, 'ParkedArmB', parts[6], '#70828f', frame=world)
    recipes = {d['id']: d for d in layout.primitives(layout.load(validate_builds=False))}
    for actor, template in (('ArmDNA', 'MountArmA'), ('ArmC', 'MountArmC')):
        recipe = recipes[template]
        _add(mesh, 'Mount'+actor, _mount(recipe), recipe['color'],
             frame=multiply(world, preview['actors'][actor]['base']))
    _additional_racks(mesh, scene, equipment, devices, preview, world)

    # Move the common island as a unit, including its original interactive door leaves.
    island = multiply(world, inverse(devices['ArmB']['transform']))
    transforms = {name: island for name in lab['furniture_body_ids'] if name.startswith(LAB+'_Island')}
    replaced = {g['id'] for name in ('TR01', 'ArmA', 'ArmB', 'ArmC') for g in equipment[name]}
    for name, device in devices.items():
        if device['host'] not in ('LeftBench', 'IslandLeft', 'IslandRight') or device['asset'] == 'arm':
            continue
        delta = multiply(world, inverse(device['transform']))
        for g in equipment[name]:
            if name in ('RackManual', 'RackPair') and g['id'] == device['body_prefix']+'Tube01':
                replaced.add(g['id'])
            else:
                transforms[g['id']] = delta
    for actor in ('ArmA', 'ArmB'):
        target = preview['actors'][actor]['base'] if actor == 'ArmA' else devices[actor]['standalone_pose']
        for g in equipment['Mount'+actor]:
            transforms[g['id']] = multiply(multiply(world, target), inverse(devices[actor]['world_pose']))
    added = {g['id'] for g in mesh.groups}
    if (added & groups.keys() or replaced & transforms.keys()
            or (replaced | transforms.keys()) - set(payload['isolation']['body_ids'])
            or not set(payload['tr01_lap']['body_ids']) <= replaced):
        raise ValueError('Missing or duplicate Lab 3.003 fleet bodies')
    payload['scenes']['building'] = replace_mesh(scene, mesh.result())
    payload['scenes']['building']['scope'] = scene['scope'] + ' Optional rigid L01 presentation variant.'
    payload['isolation']['body_ids'].extend(sorted(added))
    # Show the pedestrian marker only inside the aisle. The wider standalone
    # room's off-aisle waiting point is behind this room's worktop edge.
    right = groups[LAB + '_RightBench_Worktop']['bounds_mm']
    edge = min(transform(inverse(world), point)[0] for point in product(*zip(right['min'], right['max'])))
    return {'room_to_world': world, 'island_transform': island, 'device_transforms': transforms,
            'person_limit_x_mm': edge,
            'bodies': bodies, 'replaced_body_ids': sorted(replaced), 'static_body_ids': sorted(added - bodies.keys()),
            'vehicle_colors': COLORS, 'display_checks': checks}
