"""Derive browser-only department displays from a building wall and monitor type."""
import json
from pathlib import Path

import building_furnishings as furniture
import building_doors as doors
import building_stack as building
import foyer_monitor_wall as foyer
import relative_floorplan as floor
from wall_worktops import wall_frame
from work_order_sources import ROOT


SOURCE = ROOT / 'model/department-monitor-walls.json'
FORMAT = 'solidcraftbot.department-monitor-walls/1'
ROLES = ('orders', 'new_order', 'routines')
WALKTHROUGH_SOURCE = ROOT / 'model/building-walkthrough.shared.json'


def _dot(a, b):
    return sum(x*y for x, y in zip(a, b))


def _projection(a, b, direction):
    return _dot((x-y for x, y in zip(a, b)), direction)


def _monitor_shapes(stack):
    source = foyer.validate(furniture.read(stack['sources']['monitor_wall']))
    catalog = furniture.read(source['catalog'])
    catalog['types']['wall_monitor'] = source['monitor_type']
    shapes = {part['body']: part['shape'] for part in furniture.parts_for(catalog, 'wall_monitor')}
    if set(shapes) != {'MonitorCase', 'MonitorScreen', 'WallMount'} or any(
            shape['kind'] != 'box' for shape in shapes.values()):
        raise ValueError('Department screens require the inherited wall monitor boxes')
    case, screen = shapes['MonitorCase'], shapes['MonitorScreen']
    if case['origin'][1] != 0 or screen['origin'][1] != case['size'][1]:
        raise ValueError('The inherited screen must face the monitor local +Y axis')
    return case, screen, source['anchor']['back_gap_mm'], source['grid']


def _opposite_frontage(plan, area, room_id, parameters, centre, front, horizontal, half_width):
    opposite = next((row for row in plan['areas'] if row['id'] == room_id), None)
    if opposite is None or opposite['id'] == area['id']:
        raise ValueError('An opposite source room is required')
    shared = {edge['wall'] for edge in opposite['boundary']} & {edge['wall'] for edge in area['boundary']}
    candidates = []
    for wall in plan['walls']:
        if wall['id'] not in shared or wall['kind'] != 'wall':
            continue
        origin, tangent, side, span = wall_frame(plan, area, wall['id'], parameters)
        distance = _projection(origin, centre, front)
        along = _projection(centre, origin, tangent)
        if abs(_dot(horizontal, tangent)) >= 1-1e-10 and _dot(front, side) < 0 and distance > 0:
            if half_width <= along <= span-half_width:
                candidates.append((wall['id'], origin, tangent, span, distance))
    if len(candidates) != 1:
        raise ValueError('The monitor array must face one solid opposite room frontage')
    return candidates[0]


def _screen(id_prefix, role, centre, front, right, bottom, case, screen, back_gap):
    local_right = [-v for v in right]
    case_z = bottom-case['origin'][2]
    def point(x, y, z):
        return [centre[i]+local_right[i]*x+front[i]*(y+back_gap) for i in (0, 1)]+[case_z+z]

    x, y, z = case['origin']
    w, d, h = case['size']
    vertices = [point(px, py, pz) for pz in (z, z+h)
                for px, py in ((x, y), (x+w, y), (x+w, y+d), (x, y+d))]
    x, y, z = screen['origin']
    w, d, h = screen['size']
    monitor_id = id_prefix+'.'+role
    return {'id': monitor_id, 'role': role, 'case_body_id': monitor_id+'.Case',
            'screen_body_id': monitor_id+'.Screen', 'case_vertices_mm': vertices,
            'case_bounds_mm': {'min': [min(axis) for axis in zip(*vertices)],
                               'max': [max(axis) for axis in zip(*vertices)]},
            'screen_frame': {'origin_mm': point(x+w/2, y+d, z+h/2),
                             'x_axis': [*right, 0], 'y_axis': [0, 0, 1],
                             'normal': [*front, 0], 'width_mm': w, 'height_mm': h}}


def _compile_mount(mount, department, stack, parameters, monitor_shapes, *, prefix=None):
    level, area_id, wall_id = (mount[k] for k in ('level_id', 'area_id', 'wall_id'))
    plan = building.level_plan(stack, level)
    area = next((row for row in plan['areas'] if row['id'] == area_id
                and row['kind'] in ('corridor', 'room')), None)
    wall = next((row for row in plan['walls'] if row['id'] == wall_id and row['kind'] == 'wall'), None)
    if area is None or wall is None or any(row['wall'] == wall_id for row in plan['openings']):
        raise ValueError('Department display requires a solid unbroken building wall facing an interior area')
    origin, tangent, front, length = wall_frame(plan, area, wall_id, parameters)
    right = [-front[1], front[0]]
    case, screen, back_gap, grid = monitor_shapes
    spacing = case['size'][0]+grid['horizontal_gap_mm']
    roles = mount['monitor_roles']
    width = len(roles)*spacing-grid['horizontal_gap_mm']
    along = length*foyer.number(mount['fraction'], 0, 1, 'department wall mounting fraction')
    margin = min(along-width/2, length-along-width/2)
    if margin < 100:
        raise ValueError('Department display leaves insufficient solid wall-end margin')
    position = [origin[i]+tangent[i]*along for i in (0, 1)]
    level_index = next(i for i, row in enumerate(stack['levels']) if row['id'] == level)
    floor_z = (level_index-1)*parameters['floor_pitch_mm']
    bottom = floor_z+grid['case_bottom_mm']
    thickness = parameters['display_thickness']
    face = [position[i]+front[i]*thickness/2 for i in (0, 1)]
    if bottom+case['size'][2] > floor_z+parameters['clear_height_mm']:
        raise ValueError('Department display exceeds the source storey clear height')
    id_prefix = prefix or 'DepartmentWall.'+department['id']
    monitors = [_screen(id_prefix, role,
                        [face[i]+right[i]*(index-(len(roles)-1)/2)*spacing for i in (0, 1)],
                        front, right, bottom, case, screen, back_gap)
                for index, role in enumerate(roles)]
    target = monitors[len(roles)//2]['screen_frame']['origin_mm']
    setback = foyer.number(mount['viewpoint_setback_mm'], 300, 2500, 'department wall eye setback')
    eye_height = foyer.number(mount['viewpoint_eye_height_mm'], 1200, 2000, 'department wall eye height')
    eye = [target[i]+front[i]*setback for i in (0, 1)]+[floor_z+eye_height]
    polygon = [[coordinate*parameters['display_scale'] for coordinate in point]
               for point in floor.outline(plan, area)]
    if floor.point_membership(eye[:2], polygon) != 1 or any(
            floor.point_membership(point[:2], polygon) != 1
            for monitor in monitors for point in monitor['case_vertices_mm']):
        raise ValueError('The department display and viewpoint must remain inside the selected interior area')
    placement = {'wall_length_mm': length, 'wall_end_margin_mm': margin,
                 'monitor_protrusion_mm': _projection(target, face, front),
                 'scope': 'browser_presentation_floorplan_clearance'}
    if mount['opposite_room_id'] is not None:
        placement.update(_opposite_clearance(mount, stack, plan, area, parameters, position, front, right,
                                             width, placement['monitor_protrusion_mm'], eye, setback))
    return {'id': id_prefix, 'department_id': department['id'], 'label': department['label'],
            'level_id': level, 'area_id': area_id, 'wall_id': wall_id, 'wall_body_id': level+'__Wall_'+wall_id,
            'wall_face_mm': [*face, bottom], 'monitors': monitors, 'viewpoint': {'eye_mm': eye, 'target_mm': target},
            'placement': placement}


def _opposite_clearance(mount, stack, plan, area, parameters, position, front, right, width, depth, eye, setback):
    opposite_wall, opposite_origin, opposite_tangent, opposite_length, opposite_distance = _opposite_frontage(
        plan, area, mount['opposite_room_id'], parameters, position, front, right, width/2)
    clear_width = opposite_distance-parameters['display_thickness']
    _, door_catalog = doors.load(stack['exterior']['doors'])
    leaf_depth = max(row.get('thickness_mm', 0) for row in door_catalog['materials'].values())
    leaf_depth = max(leaf_depth, stack['exterior']['door_leaf_mm'])
    side_reach = leaf_depth+door_catalog.get('handle', {}).get('projection_mm', 0)
    nav = json.loads(WALKTHROUGH_SOURCE.read_bytes())['navigation']
    viewpoint_clearance = nav['camera_radius_mm']+nav['contact_margin_mm']
    openings = [row for row in plan['openings'] if row['wall'] == opposite_wall and row['kind'] == 'door']
    door_reach = max(((row['interval'][1]-row['interval'][0])*opposite_length+side_reach
                      for row in openings), default=0)
    clearance = clear_width-depth-door_reach
    eye_along = _projection(eye, opposite_origin, opposite_tangent)
    eye_margin = side_reach+viewpoint_clearance
    if clearance <= 0 or (setback+viewpoint_clearance >= clearance and any(
            lo*opposite_length-eye_margin <= eye_along <= hi*opposite_length+eye_margin
            for lo, hi in (row['interval'] for row in openings))):
        raise ValueError('An opposing door sweep can reach the display or its visitor viewpoint')
    return {'opposite_room_id': mount['opposite_room_id'], 'opposite_wall_id': opposite_wall,
            'opposite_door_ids': [row['id'] for row in openings],
            'corridor_wall_clearance_mm': clear_width, 'opposing_door_clearance_mm': clearance}


def compile_walls(definition, building_source=None, *, source=SOURCE):
    """Use an explicit site profile to place walls for assigned departments only."""
    profile = json.loads(Path(source).read_text(encoding='utf-8'))
    foyer.exact(profile, 'format site_id mountings', 'department wall source')
    if (profile['format'] != FORMAT or not isinstance(profile['site_id'], str)
            or not profile['site_id'] or not isinstance(profile['mountings'], list)):
        raise ValueError('A valid department wall site profile is required')
    departments = {row['id']: row for row in definition['departments']}
    seen_departments, seen_walls, results = set(), set(), []
    stack_path = building.SOURCE if building_source is None else Path(building_source)
    # Validate only the presentation parameters and referenced floorplan. The
    # walkthrough separately verifies its already-built native scene.
    stack = json.loads(stack_path.read_text(encoding='utf-8'))
    if stack.get('format') != building.FORMAT:
        raise ValueError('The department wall requires a building stack source')
    parameters, shapes = building.parameters(stack), _monitor_shapes(stack)
    for mount in profile['mountings']:
        foyer.exact(mount, 'department_id level_id area_id wall_id opposite_room_id fraction '
                    'viewpoint_setback_mm viewpoint_eye_height_mm monitor_roles', 'department wall mounting')
        for key in ('department_id', 'level_id', 'area_id', 'wall_id'):
            if not isinstance(mount[key], str) or not mount[key]:
                raise ValueError('Department mountings require explicit source identifiers')
        opposite = mount['opposite_room_id']
        if opposite is not None and (not isinstance(opposite, str) or not opposite):
            raise ValueError('An optional opposite room must use a source identifier')
        department_id = mount['department_id']
        department = departments.get(department_id)
        if (department is None or department['kind'] != 'department' or department['status'] != 'confirmed'
                or department['location']['site_id'] != profile['site_id']):
            raise ValueError('Department wall requires an assigned department at the profile site')
        if not isinstance(mount['monitor_roles'], list) or tuple(mount['monitor_roles']) != ROLES:
            raise ValueError('A department wall requires the three distinct display roles')
        wall_key = (mount['level_id'], mount['wall_id'])
        if department_id in seen_departments or wall_key in seen_walls:
            raise ValueError('A department and a building wall may each have only one mounting')
        compiled = _compile_mount(mount, department, stack, parameters, shapes)
        seen_departments.add(department_id)
        seen_walls.add(wall_key)
        results.append(compiled)
    if definition.get('stations') and definition['station_site_id'] == profile['site_id']:
        for station in definition['stations'].values():
            mount = {**station['display'], 'level_id': station['level_id'], 'area_id': station['area_id'],
                     'opposite_room_id': None, 'monitor_roles': ['human_station']}
            department = departments[station['department_id']]
            wall_key = (mount['level_id'], mount['wall_id'])
            if wall_key in seen_walls:
                raise ValueError('A building wall may have only one mounting')
            seen_walls.add(wall_key)
            compiled = _compile_mount(mount, department, stack, parameters, shapes, prefix='HumanStation.'+station['id'])
            results.append({**compiled, 'station_id': station['id'], 'label': station['label']})
    return results
