"""Source-bound synthetic station display placement for the browser walkthrough."""
import itertools
import json
import math
from pathlib import Path

import building_stack as stack
from department_monitor_walls import _monitor_shapes, _screen
import foyer_monitor_wall as foyer
import relative_floorplan as floor
import robot_spec as robot
from sample_motion import motion
from wall_worktops import wall_frame


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'model/station-monitors.json'
FORMAT = 'solidcraftbot.station-monitors/1'
TOLERANCE_MM = 1e-6


def registry(source=SOURCE):
    definition = json.loads(Path(source).read_bytes())
    foyer.exact(definition, 'format mountings pending', 'station monitor source')
    if definition['format'] != FORMAT or not all(isinstance(definition[key], list)
                                                 for key in ('mountings', 'pending')):
        raise ValueError('Unsupported station monitor source')
    entries = [*definition['mountings'], *definition['pending']]
    ids = {row['id'] for row in entries}
    if len(ids) != len(entries):
        raise ValueError('Station monitor identities must be unique')
    return definition


def _bounds_groups(payload):
    rows = payload['scenes']['building']['groups']
    groups = {row['id']: row['bounds_mm'] for row in rows if row.get('bounds_mm') is not None}
    if len(groups) != sum(bool(row.get('bounds_mm')) for row in rows):
        raise ValueError('Station checks need unique scene geometry groups')
    return groups


def _corners(bounds):
    return itertools.product(*zip(bounds['min'], bounds['max']))


def _overlap(a, b):
    return all(min(a['max'][i], b['max'][i])-max(a['min'][i], b['min'][i]) > TOLERANCE_MM for i in range(3))


def _occludes(eye, target, bounds):
    entry, exit_ = 0., 1.
    for i, (start, end) in enumerate(zip(eye, target)):
        delta = end-start
        low, high = bounds['min'][i], bounds['max'][i]
        if abs(delta) < TOLERANCE_MM:
            if not low <= start <= high:
                return False
            continue
        a, b = sorted(((low-start)/delta, (high-start)/delta))
        entry, exit_ = max(entry, a), min(exit_, b)
        if entry > exit_:
            return False
    return entry < 1 and exit_ > 0


def _radius(bounds, centre):
    return max(math.dist(point, centre) for point in _corners(bounds))


def _lid_top(cycle, groups):
    lid = cycle['joints']['lid']
    axis = lid['axis']
    if not math.isclose(math.hypot(*axis), 1.) or not lid['body_ids']:
        raise ValueError('A bound native CF01 lid axis is required')
    centre = lid['origin_mm']
    vertical_norm = math.hypot(*axis[:2])
    def top(point):
        delta = [p-o for p, o in zip(point, centre)]
        along = sum(a*b for a, b in zip(delta, axis))
        radius = math.hypot(*(x-along*v for x, v in zip(delta, axis)))
        return centre[2]+along*axis[2]+radius*vertical_norm
    return max(top(point) for body in lid['body_ids'] for point in _corners(groups[body]))


def _jaw_displacement(arm):
    reference = arm['tool']['reference_gap_mm']
    extent = 0.
    for track in [*arm['samples'], *arm.get('return_samples', [])]:
        knots = [{'time_s': p['time_s'], 'positions_rad': p['positions_mm'],
                  'velocities_rad_s': p['velocities_mm_s'], 'accelerations_rad_s2': p['accelerations_mm_s2']}
                 for p in track['jaw_points']]
        for before, after in zip(knots, knots[1:]):
            polynomial, = motion.coefficients(before, after)
            # Absolute coefficient sum bounds a polynomial on the whole unit interval.
            displacement = abs(polynomial[0]-reference)+sum(map(abs, polynomial[1:]))
            extent = max(extent, displacement)
    return extent


def _cycle_clearance(cycle, groups, bottom):
    if cycle is None:
        return {'cf01_cycle_bound': False}
    if cycle.get('arm_motion_checked') is not True:
        raise ValueError('A running CF01 monitor needs the checked ArmC geometry binding')
    arm = cycle['arm_motion']
    joints = arm['joints']
    if len(joints) != 6 or not arm['tool']['bodies']:
        raise ValueError('Six native ArmC joints and its attached tool are required')
    chain_length, tops = 0., []
    base_z = joints[0]['origin_mm'][2]
    for index, joint in enumerate(joints):
        pivot = joint['origin_mm']
        if index:
            chain_length += math.dist(pivot, joints[index-1]['origin_mm'])
        top = base_z+chain_length+max(_radius(groups[body], pivot) for body in joint['body_ids'])
        tops.append(top)
    gap_extent = _jaw_displacement(arm)
    for tool in arm['tool']['bodies']:
        radius = _radius(groups[tool['id']], joints[-1]['origin_mm'])
        tops.append(base_z+chain_length+radius+math.hypot(*tool['gap_axis'])*gap_extent)
    lid_top, arm_top = _lid_top(cycle, groups), max(tops)
    if max(lid_top, arm_top) >= bottom-TOLERANCE_MM:
        raise ValueError('Monitor intersects the conservative CF01 lid or ArmC reach enclosure')
    return {'cf01_cycle_bound': True,
            'lid_all_angle_upper_z_mm': lid_top, 'arm_all_joint_upper_z_mm': arm_top,
            'minimum_vertical_clearance_mm': bottom-max(lid_top, arm_top),
            'arm_program_sha256': arm['program_sha256'],
            'arm_native_report_sha256': arm['native_report_sha256'],
            'motion_scope': 'CF01 lid, all ArmC links and gripper at any joint angle with the bound jaw track'}


def wall_mount(payload, building, parameters, shapes, bounds, mount, lab, origin):
    level, area_id, wall_id = lab['level_id'], lab['area'], mount['wall_id']
    plan = stack.level_plan(building, level)
    room = next(row for row in plan['areas'] if row['id'] == area_id)
    wall = next((row for row in plan['walls'] if row['id'] == wall_id), None)
    if wall is None or wall['kind'] != 'wall' or any(row['wall'] == wall_id for row in plan['openings']):
        raise ValueError('Station monitor needs a continuous solid wall')
    start, along, front, span = wall_frame(plan, room, wall_id, parameters)
    projected = sum((origin[i]-start[i])*along[i] for i in (0, 1))
    case = shapes[0]
    if not case['size'][0]/2 < projected < span-case['size'][0]/2:
        raise ValueError('Monitor does not fit the wall span opposite the station')
    half_wall = parameters['display_thickness']/2
    face = [start[i]+projected*along[i]+half_wall*front[i] for i in (0, 1)]
    return mount_panel(payload, lab, shapes, bounds, mount, level+'__Wall_'+wall_id, face, front)


def mount_panel(payload, lab, shapes, bounds, mount, support_id, face, front):
    case, screen, gap, _ = shapes
    floor_z = lab['transform'][2][3]
    bottom = floor_z+foyer.number(mount['case_bottom_above_floor_mm'], 0,
                                  lab['evaluated_parameters_mm']['room_height'], 'case bottom')
    if bottom+case['size'][2] > floor_z+lab['evaluated_parameters_mm']['room_height']:
        raise ValueError('Station monitor exceeds the modeled room height')
    identity = 'StationMonitor.'+mount['id']
    panel = _screen(identity, 'occupancy', face, front, [-front[1], front[0]], bottom, case, screen, gap)
    target = panel['screen_frame']['origin_mm']
    setback = foyer.number(mount['viewpoint_setback_mm'], 300, 2500, 'station eye setback')
    height = foyer.number(mount['viewpoint_eye_height_mm'], 1200, 2000, 'station eye height')
    eye = [target[i]+front[i]*setback for i in (0, 1)]+[floor_z+height]
    if floor.point_membership(eye[:2], lab['interior_polygon_mm']) != 1:
        raise ValueError('Station viewpoint must be inside the laboratory')
    if support_id not in bounds:
        raise ValueError('Mounted monitor needs its matching exported support')
    # The mesh assembler independently checks the panel projection on support triangles.
    panel_bounds = panel['case_bounds_mm']
    screen_depth = sum((target[i]-face[i])*front[i] for i in (0, 1))
    occupied = {'min': [min(panel_bounds['min'][i], face[i], target[i]) for i in (0, 1)]+[panel_bounds['min'][2]],
                'max': [max(panel_bounds['max'][i], face[i], target[i]) for i in (0, 1)]+[panel_bounds['max'][2]]}
    for group, geometry in bounds.items():
        if group != support_id and _overlap(occupied, geometry):
            raise ValueError('Station monitor overlaps exported body geometry: '+group)
        if _occludes(eye, target, geometry):
            raise ValueError('Station monitor viewpoint is obstructed by '+group)
    cycle = payload.get('lab3003_cf01_cycle') if mount['id'] == 'CF01' else None
    cycle_clearance = _cycle_clearance(cycle, bounds, bottom)
    return {'id': identity, 'station_id': mount['id'], 'label': mount['label'],
            'level_id': lab['level_id'], 'area_id': lab['area'],
            'laboratory_id': lab['id'], 'devices': mount['devices'],
            'wall_id': mount.get('wall_id'), 'wall_body_id': support_id,
            'wall_face_mm': [*face, bottom], 'viewpoint': {'eye_mm': eye, 'target_mm': target}, 'monitors': [panel],
            'placement': {'scope': 'browser_presentation_only', 'screen_front_depth_from_wall_mm': screen_depth,
                          'static_group_bounds_clear': True, 'view_line_clear': True,
                          'hardware_qualified': False, **cycle_clearance}}


def _mount(payload, building, parameters, shapes, bounds, mount):
    foyer.exact(mount, 'id label laboratory_id devices wall_id case_bottom_above_floor_mm '
                'viewpoint_setback_mm viewpoint_eye_height_mm', 'station monitor mounting')
    lab = next((row for row in payload['laboratories'] if row['id'] == mount['laboratory_id']), None)
    if lab is None:
        raise ValueError('Station monitor needs its named laboratory')
    devices = {row['id']: row for row in lab['device_instances']}
    if not mount['devices'] or any(key not in devices for key in mount['devices']):
        raise ValueError('Station monitor needs its named device instances')
    if mount['id'] == 'CF01' and mount['devices'] != ['CF01', 'ArmC']:
        raise ValueError('The CF01 monitor needs the bound CF01 and ArmC device instances')
    origin = [row[3] for row in devices[mount['devices'][0]]['world_pose'][:3]]
    return wall_mount(payload, building, parameters, shapes, bounds, mount, lab, origin)


def compile_monitors(payload, *, source=SOURCE):
    definition = registry(source)
    reference = payload['scene_sources']['building']
    path = (ROOT / reference['source']).resolve()
    if not path.is_relative_to(ROOT / 'model'):
        raise ValueError('A source-bound building stack is required')
    building = json.loads(path.read_bytes())
    if building.get('format') != stack.FORMAT:
        raise ValueError('Station monitors need the shared building stack')
    template = building['sources']['floorplan']
    if payload['source_files_sha256'].get(template['source']) != template['source_sha256']:
        raise ValueError('Station monitors require the exact scene floorplan')
    parameters, shapes, bounds = stack.parameters(building), _monitor_shapes(building), _bounds_groups(payload)
    return [_mount(payload, building, parameters, shapes, bounds, mount) for mount in definition['mountings']]
