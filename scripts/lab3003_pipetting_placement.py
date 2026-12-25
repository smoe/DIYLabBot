"""Fit two pipetting workplaces into the bound Lab 3.003 presentation."""
import json
import math
from pathlib import Path

import building_fleet_l01 as fleet
from building_fleet_navigation import NativeMesh
import building_stack as stack
from build_department_monitor_wall_preview import BOX_TRIANGLES, unpack
from department_monitor_walls import _monitor_shapes
from export_building_walkthrough_freecad import MeshBuilder, digest, packed, rigid_bounds, rigid_point, verify_pins
import labware_transfer
import pipetting_station as ps01
import relative_floorplan as floor
import robot_spec as robot
import station_monitor_geometry as monitors


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'model/furnishings/lab3003-pipetting-workstations.json'
STYLE = {'mat': {'color': [.22, .42, .41], 'opacity': 1},
         'holder': {'color': [.46, .63, .67], 'opacity': 1},
         'stand': {'color': [.18, .24, .26], 'opacity': 1},
         'PS01': {'color': [.18, .55, .66], 'opacity': 1},
         'PipettingManual01': {'color': [.74, .44, .15], 'opacity': 1}}


class SceneMesh(NativeMesh):
    """Use the already verified walkthrough mesh in its initial articulations."""

    def __init__(self, payload):
        self.scene = payload['scenes']['building']
        self.positions = unpack(self.scene['positions_base64'], 'f')
        self.indices = unpack(self.scene['indices_base64'], 'I')
        objects = {row['id']: row for row in payload['objects']}
        self.transforms = {}
        for obj in objects.values():
            chain = [obj]
            while chain[-1].get('parent_object_id'):
                chain.append(objects[chain[-1]['parent_object_id']])
            self.transforms.update(dict.fromkeys(obj['moving_body_ids'], chain))


def _append(scene, added):
    if {group['id'] for group in added['groups']} & {group['id'] for group in scene['groups']}:
        raise ValueError('Pipetting placement already exists in this scene')
    result = dict(scene)
    for key, kind in (('positions_base64', 'f'), ('normals_base64', 'f'), ('indices_base64', 'I')):
        values = unpack(scene[key], kind)
        overlay = unpack(added[key], kind)
        values.extend((i+scene['vertex_count'] for i in overlay) if kind == 'I' else overlay)
        result[key] = packed(values)
    result['groups'] = [*scene['groups'], *({**group, 'index_start': group['index_start']+scene['index_count']}
                                          for group in added['groups'])]
    for key in ('vertex_count', 'index_count', 'degenerate_triangles_omitted'):
        result[key] += added[key]
    result['maximum_float32_error_mm'] = max(scene['maximum_float32_error_mm'], added['maximum_float32_error_mm'])
    result['pipetting_placement_body_count'] = len(added['groups'])
    return result


def _box(builder, identity, lower, size, matrix, style, level):
    x, y, z = lower
    width, length, height = size
    corners = [(a, b, c) for c in (z, z+height)
               for a, b in ((x, y), (x+width, y), (x+width, y+length), (x, y+length))]
    builder.add(identity, [rigid_point(matrix, point) for point in corners], BOX_TRIANGLES,
                STYLE[style], role='pipetting_workplace', level_id=level)


def _placed_ps01(builder, source, pose, level):
    def transformed(values, vector=False):
        return [rigid_point(pose, values[index:index+3], vector) for index in range(0, len(values), 3)]

    positions = transformed(unpack(source['positions_base64'], 'f'))
    normals = transformed(unpack(source['normals_base64'], 'f'), True)
    indices = unpack(source['indices_base64'], 'I')
    for group in source['groups']:
        start, end = group['index_start'], group['index_start']+group['index_count']
        order = sorted(set(indices[start:end]))
        index_map = {old: new for new, old in enumerate(order)}
        faces = [[index_map[i] for i in indices[j:j+3]] for j in range(start, end, 3)]
        builder.add('Lab3003.PS01.'+group['id'], [positions[i] for i in order], faces,
                    {'color': group['color'], 'opacity': group['opacity']}, role='pipetting_workplace',
                    level_id=level, instance_id='PS01', bbox=rigid_bounds(pose, group['bounds_mm']),
                    normals=[normals[i] for i in order])


def _host(lab, scene, placement):
    frame = next(row for row in lab['frames'] if row['source_frame_id'] == placement['host'])
    host = placement['host'].split('.')[1]
    body = next(row for row in scene['groups'] if row['id'] == f"{lab['id']}_{host}_Worktop")
    centre = robot.transform(robot.inverse(lab['transform']), frame['origin_mm'])
    return [centre[i]+placement['offset_xy_mm'][i] for i in range(2)]+[centre[2]], body['bounds_mm']


def _inside_worktop(bounds, surface):
    return all(surface['min'][axis]-1e-6 <= bounds['min'][axis] <= bounds['max'][axis]
               <= surface['max'][axis]+1e-6 for axis in (0, 1))


def _zone(identity, bench, setback, transform):
    x0, y0 = bench['min'][:2]
    x1, y1 = bench['max'][:2]
    points = [[x0-setback, y0], [x1, y0], [x1, y1], [x0-setback, y1]]
    return {'id': identity, 'local_polygon_mm': points,
            'world_polygon_mm': [list(rigid_point(transform, [*xy, 0]))[:2] for xy in points],
            'state': 'occupied_or_unknown', 'scale': 1}


def _dock(station, tray, layout, transform, zone, builder, level):
    vehicle = layout['vehicle']
    lane_x = layout['bound_lane_values_mm'][station['aisle']]
    approach_y = layout['local_points_xy_mm'][1][1]
    point = [lane_x, tray[1], 0]
    if point[1] <= approach_y:
        raise ValueError('A dock must be inside the room beyond the front connector')
    # A thin three-sided paint marking uses the reserved vehicle envelope as its size.
    half_width = vehicle['half_width_mm']+vehicle['reserve_mm']
    half_length = vehicle['half_length_mm']+vehicle['reserve_mm']
    stripe = 18
    for name, lower, size in (
            ('Left', [lane_x-half_width, point[1]-half_length, .25], [stripe, 2*half_length, .25]),
            ('Right', [lane_x+half_width-stripe, point[1]-half_length, .25], [stripe, 2*half_length, .25]),
            ('End', [lane_x-half_width, point[1]+half_length-stripe, .25], [2*half_width, stripe, .25])):
        _box(builder, f"Lab3003.{station['id']}.Dock.{name}", lower, size, transform, station['id'], level)
    start, end = [list(rigid_point(transform, value)) for value in ([lane_x, approach_y, 0], point)]
    yaw = math.atan2(end[1]-start[1], end[0]-start[0])
    return {'id': 'Lab3003.'+station['id']+'.TransportDock', 'lane': station['aisle'],
            'local_park_xyz_mm': point, 'park_xyz_mm': end, 'heading_rad': yaw, 'approach_mm': [start, end],
            'bench_zone': zone['id'], 'requires_clear_workplace_for_handover': True}


def _include_covered_vehicle(lab, scene, vehicle):
    """Use the larger envelope of the laboratory transporter and the fleet variant."""
    pose = next(row['world_pose'] for row in lab['device_instances'] if row['id'] == 'TR01')
    inverse = robot.inverse(pose)
    tr01 = [rigid_bounds(inverse, group['bounds_mm']) for group in scene['groups']
            if group['id'].startswith('Lab3003_TR01_') and group['role'] != 'viewing_cone']
    if not tr01:
        raise ValueError('A covered TR01 geometry is required for the docking proof')
    for axis, key in enumerate(('half_length_mm', 'half_width_mm', 'height_mm')):
        vehicle[key] = max(vehicle[key], max(abs(box[edge][axis]) for box in tr01 for edge in ('min', 'max')))


def _clearance(payload, layout, stations):
    mesh = SceneMesh(payload)
    for row in stations:
        dock = row['dock']
        check = fleet.ClearanceCertificate(mesh, {**layout, 'world_points_xyz_mm': dock['approach_mm']})
        proof = check.check(dock['approach_mm'])
        if not proof['passed']:
            raise ValueError(f"{dock['id']} needs a clear, supported aisle approach: {proof}")
        dock['geometric_clearance'] = proof
    # Recheck the existing connector against both newly installed workplaces.
    retained = fleet.check_geometry(mesh, layout)
    if not retained['passed']:
        raise ValueError('The installed workstations obstruct the existing BF01 connector')
    return retained


def _source_bindings(placement):
    """Resolve the base station and connector before using any overlay geometry."""
    if placement['format'] != 'solidcraftbot.lab-pipetting-placement/1':
        raise ValueError('Unknown pipetting placement format')
    setup = ps01.assembly.validate_reference(placement['robot_setup'])
    aisle = placement['aisle_source']
    path = ps01.assembly.project_path(aisle['path'])
    if path != fleet.SOURCE or digest(path) != aisle['sha256']:
        raise ValueError('The station docks need the pinned BF01 aisle source')
    connector = fleet.load(path)
    if connector['host']['laboratory'] != placement['laboratory_id']:
        raise ValueError('The connector must belong to this laboratory')
    robot_station, manual = placement['robot_station'], placement['manual_station']
    if (robot_station['id'], manual['id']) != ('PS01', 'PipettingManual01'):
        raise ValueError('The PS01 and manual placements need their own station identities')
    if (robot_station['aisle'], manual['aisle']) != (connector['route']['entry_lane'], connector['route']['exit_lane']):
        raise ValueError('Each station must be on its assigned connector lane')
    for station in (robot_station, manual):
        clearance = station['bench_zone_from_aisle_mm']
        if type(clearance) not in (int, float) or not math.isfinite(clearance) or clearance <= 0:
            raise ValueError('A positive bench exclusion is required')
    return setup, connector


def _parked_bounds(native):
    """Reject omitted, duplicated or resized equipment before checking the aisles."""
    pins = native['source_files_sha256']
    reports = [ROOT / path for path in pins if Path(path).name == 'freecad-report.json']
    if len(reports) != 1 or 'scripts/export_ps01_walkthrough_freecad.py' not in pins:
        raise ValueError('The PS01 mesh needs one checked FreeCAD report and its exporter')
    report = json.loads(reports[0].read_bytes())
    if not (report['passed'] and report['parked_pose_interference']['passed'] and report['reopened_valid']):
        raise ValueError('The parked PS01 model failed its native checks')
    expected = {key: value['bbox'] for key, value in report['bodies'].items() if 'Forecast.' not in key}
    groups = native['mesh']['groups']
    bounds = {row['id']: row['bounds_mm'] for row in groups}
    if not expected or len(bounds) != len(groups) or bounds != expected:
        raise ValueError('PS01 mesh bodies and bounds differ from the checked parked model')
    return bounds


def attach(payload, mesh_path):
    source_sha, mesh_sha = digest(SOURCE), digest(mesh_path)
    placement = json.loads(SOURCE.read_bytes())
    setup, connector = _source_bindings(placement)
    building_ref = connector['sources']['building']
    scene_ref = payload['scene_sources']['building']
    if (scene_ref['source'], scene_ref['source_sha256']) != (building_ref['path'], building_ref['sha256']):
        raise ValueError('The connector and walkthrough must use the same building')
    equipment = payload['equipment_source']
    verify_pins({equipment['source']: equipment['source_sha256']})
    native = json.loads(Path(mesh_path).read_bytes())
    if native['format'] != 'solidcraftbot.ps01-walkthrough-mesh/1' or native['passed'] is not True:
        raise ValueError('The checked PS01 parked mesh is required')
    verify_pins(native['source_files_sha256'])
    setup_name = setup.relative_to(ROOT).as_posix()
    if native['source_files_sha256'].get(setup_name) != placement['robot_setup']['source_sha256']:
        raise ValueError('PS01 mesh and placement must use the same setup')
    bounds = _parked_bounds(native)
    layout = fleet.definition(connector)
    lab = next(row for row in payload['laboratories'] if row['id'] == placement['laboratory_id'])
    transform, level = lab['transform'], lab['level_id']
    if transform != layout['transform'] or level != layout['host']['level']:
        raise ValueError('Bench and aisle coordinates must use the same rigid laboratory registration')
    scene = payload['scenes']['building']
    _include_covered_vehicle(lab, scene, layout['vehicle'])
    building = stack.load(ROOT/payload['scene_sources']['building']['source'])
    parameters = stack.parameters(building)
    shapes = _monitor_shapes(building)
    builder = MeshBuilder()

    robot_station, manual = placement['robot_station'], placement['manual_station']
    robot_origin, robot_worktop = _host(lab, scene, robot_station)
    manual_origin, manual_worktop = _host(lab, scene, manual)
    board = bounds['Bench.Surface']
    robot_origin[2] -= board['min'][2]
    machine = ps01.workspace.pose(robot_origin, robot_station['yaw_deg'])
    pose = robot.multiply(transform, machine)
    _placed_ps01(builder, native['mesh'], pose, level)
    for body in ('PS01Arm.Base_plate', 'PS01TransferArm.Base_plate'):
        if not _inside_worktop(rigid_bounds(pose, bounds[body]), robot_worktop):
            raise ValueError('A PS01 arm base would rely on the projecting worktop edge')
    board_local = rigid_bounds(machine, board)
    host_local = rigid_bounds(robot.inverse(transform), robot_worktop)
    if not (host_local['min'][1] <= board_local['min'][1] and board_local['max'][1] <= host_local['max'][1]
            and board_local['max'][0] <= host_local['max'][0] and board_local['max'][0] > host_local['min'][0]):
        raise ValueError('PS01 board lacks support along the right wall bench')
    context = ps01.compile_setup(setup)
    frame = context['handling']['frames'][robot_station['handover_port']]
    robot_tray = list(rigid_point(machine, [row[3] for row in frame[:3]]))
    robot_zone = _zone(robot_station['id'], board_local,
                       robot_station['bench_zone_from_aisle_mm'], transform)

    mat = manual['mat']
    manual_size = mat['size_mm']
    mat_origin = [manual_origin[i]+mat['offset_xy_mm'][i]-manual_size[i]/2 for i in range(2)]+[manual_origin[2]]
    _box(builder, 'Lab3003.PipettingManual01.Mat', mat_origin, manual_size, transform, 'mat', level)
    manual_tray = [manual_origin[i]+manual['handover_offset_xy_mm'][i] for i in range(2)]+[manual_origin[2]]
    dock = labware_transfer.parameters(context['handling']['source'])
    dock_size = [dock['dock_d'], dock['dock_w'], dock['dock_t']]
    dock_lower = [manual_tray[i]-dock_size[i]/2 for i in range(2)]+[manual_tray[2]]
    _box(builder, 'Lab3003.PipettingManual01.RackLanding', dock_lower, dock_size, transform, 'holder', level)
    manual_tray[2] += dock_size[2]
    stand = manual['monitor']
    stand_xy = [manual_origin[i]+stand['offset_xy_mm'][i] for i in range(2)]
    case = shapes[0]
    bottom = stand['case_bottom_above_floor_mm']
    plate_id = 'Lab3003.PipettingManual01.ScreenBack'
    _box(builder, plate_id, [stand_xy[0], stand_xy[1]-case['size'][0]/2-10, bottom-10],
         [12, case['size'][0]+20, case['size'][2]+20], transform, 'stand', level)
    _box(builder, 'Lab3003.PipettingManual01.ScreenStand', [stand_xy[0], stand_xy[1]-23, manual_origin[2]],
         [28, 46, bottom-manual_origin[2]], transform, 'stand', level)
    for group in builder.groups:
        if any(group['id'].endswith(suffix) for suffix in ('.Mat', '.RackLanding', '.ScreenStand')):
            if not _inside_worktop(group['bounds_mm'], manual_worktop):
                raise ValueError('A manual pipetting fixture extends past its supporting worktop')
    manual_zone_bounds = rigid_bounds(robot.inverse(transform), manual_worktop)
    manual_zone_bounds['min'][1], manual_zone_bounds['max'][1] = stand_xy[1]-300, stand_xy[1]+300
    manual_zone = _zone(manual['id'], manual_zone_bounds,
                        manual['bench_zone_from_aisle_mm'], transform)
    layout['work_areas'].extend((robot_zone, manual_zone))

    original = SceneMesh(payload)
    nearby = [(row['id'], original.bounds(row)) for row in scene['groups']
              if row['level_id'] in (None, level) and row['role'] != 'viewing_cone']
    for group in builder.groups:
        for body_id, envelope in nearby:
            if monitors._overlap(group['bounds_mm'], envelope):
                raise ValueError(f"{group['id']} overlaps existing body {body_id}")
        if any(floor.point_membership(corner[:2], lab['interior_polygon_mm']) < 0
               for corner in monitors._corners(group['bounds_mm'])):
            raise ValueError('Pipetting geometry exceeds the bound room: '+group['id'])

    names = {robot_station['id']: 'PS01', manual['id']: 'Manueller Pipettierplatz'}
    rows = []
    for station, tray, zone in ((robot_station, robot_tray, robot_zone), (manual, manual_tray, manual_zone)):
        identity = station['id']
        rows.append({'id': identity, 'label': names[identity], 'worktop': station['host'], 'bench_zone': zone,
                     'rack_place': {'id': f'Lab3003.{identity}.RackHandover',
                                    'xyz_mm': list(rigid_point(transform, tray))},
                     'dock': _dock(station, tray, layout, transform, zone, builder, level)})
    new_scene = _append(scene, builder.result())
    new_scene['linear_tessellation_deflection_mm'] = max(
        scene['linear_tessellation_deflection_mm'], native['deflection_mm'])
    output = {**payload, 'scenes': {**payload['scenes'], 'building': new_scene}}
    geometry = monitors._bounds_groups(output)
    robot_mount, manual_mount = (
        {**station['monitor'], 'id': station['id'], 'label': names[station['id']],
         'devices': ['PS01'] if station is robot_station else [], 'viewpoint_eye_height_mm': 1600}
        for station in (robot_station, manual))
    robot_wall = monitors.wall_mount(output, building, parameters, shapes, geometry, robot_mount, lab,
                                     rigid_point(transform, robot_origin))
    manual_face = rigid_point(transform, [*stand_xy, 0])
    front = rigid_point(transform, [-1, 0, 0], True)
    manual_wall = monitors.mount_panel(output, lab, shapes, geometry, manual_mount, plate_id, manual_face[:2], front[:2])
    for row, wall in zip(rows, (robot_wall, manual_wall)):
        wall['station_name'] = row['label']
        wall['handover'] = {'rack_place_id': row['rack_place']['id'], 'dock_id': row['dock']['id'],
                            'aisle': row['dock']['lane']}
    if any(wall['monitors'][0]['case_bounds_mm']['min'][2]-transform[2][3]
           <= layout['vehicle']['height_mm'] for wall in (robot_wall, manual_wall)):
        raise ValueError('A station monitor extends into the vehicle height envelope')
    checked_connector = _clearance(output, layout, rows)
    if digest(SOURCE) != source_sha or digest(mesh_path) != mesh_sha:
        raise ValueError('Pipetting placement or parked mesh changed during the check')
    output['pipetting_workstation_placement'] = {
        'laboratory_id': lab['id'], 'source_sha256': source_sha, 'ps01_mesh_sha256': mesh_sha,
        'static_clearance_checked': True, 'stations': rows, 'vehicle_envelope': layout['vehicle'],
        'ps01_board_aisle_projection_mm': host_local['min'][0]-board_local['min'][0],
        'bf01_connector_minimum_clearance_lower_mm': min(piece['minimum_interval_clearance_lower_mm']
                                                        for piece in checked_connector['pieces']),
        'scope': 'Parked equipment, static supported aisle approaches and the existing connector; no transport dispatch or arm motion.',
    }
    return output, [robot_wall, manual_wall]
