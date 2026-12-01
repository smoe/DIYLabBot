"""Fit the delivery room's open shelving to the registered wall faces."""

import math

import basic_laboratories as planar
import furniture_model as furniture
import relative_floorplan as floor
import wall_worktops


def opening_center(plan, room, opening_id, scale, *, exterior):
    opening = next(item for item in plan['openings'] if item['id'] == opening_id)
    wall = next(item for item in plan['walls'] if item['id'] == opening['wall'])
    adjacent = [area for area in plan['areas'] if any(edge['wall'] == wall['id'] for edge in area['boundary'])]
    if (opening['kind'] != 'door' or room not in adjacent
            or exterior != (len(adjacent) == 1)
            or not exterior and not any(area['kind'] == 'corridor' for area in adjacent)):
        raise ValueError('Delivery shelving requires the room entrance and its exterior doorway')
    a, b = [plan['vertices'][wall[key]] for key in ('start', 'end')]
    fraction = math.fsum(opening['interval']) / 2
    return [scale * (x + fraction * (y - x)) for x, y in zip(a, b)]


def compile(source, catalog, plan, p, z):
    level = source['level_id']
    room = next(area for area in plan['areas'] if area['id'] == source['area_id'])
    wall_id = source['wall_id']
    wall_vertices = {item['id']: {item['start'], item['end']} for item in plan['walls']}
    wall = next(item for item in plan['walls'] if item['id'] == wall_id)
    if (level != 'EG' or room['kind'] != 'room' or wall['kind'] != 'wall'
            or any(item['wall'] == wall_id for item in plan['openings'])):
        raise ValueError('Delivery shelving requires an uninterrupted ground-floor room wall')
    depth, height, panel, maximum_bay, gap = (source[key] for key in (
        'depth_mm', 'height_mm', 'panel_mm', 'maximum_bay_length_mm', 'mounting_gap_mm'))
    shelf_count = source.get('interior_shelf_count', 1)
    if (any(type(value) not in (int, float) or not math.isfinite(value) or value <= 0
            for value in (depth, height, panel, maximum_bay, gap))
            or height >= p['display_height'] or 2 * panel >= min(depth, height, maximum_bay)
            or type(shelf_count) is not int or shelf_count < 1 or (shelf_count + 1) * 2 * panel >= height):
        raise ValueError('Positive delivery shelf dimensions must leave open compartments and headroom')
    profile = source.get('depth_profile')
    fitted_depth = depth
    if profile is not None:
        fitted_depth, door_run, depot_run, inset = (profile[key] for key in (
            'reduced_depth_mm', 'door_clearance_run_mm', 'floor_depth_change_mm', 'facade_end_inset_mm'))
        if (not all(type(v) in (int, float) and math.isfinite(v) for v in (fitted_depth, door_run, depot_run, inset))
                or not 2 * panel < fitted_depth < depth or not 0 < door_run < depot_run
                or inset < 0 or shelf_count % 2 != 1):
            raise ValueError('Stepped shelf depth requires ordered sections and a middle shelf')

    entrance = opening_center(plan, room, source['entrance_opening_id'], p['display_scale'], exterior=False)
    outside = opening_center(plan, room, source['facade_opening_id'], p['display_scale'], exterior=True)
    direction = planar.add(outside, entrance, -1)
    left = [-direction[1], direction[0]]
    centre, tangent, inward, length = wall_worktops.wall_frame(plan, room, wall_id, p)
    if planar.dot(inward, left) >= 0:
        raise ValueError('Delivery shelving must follow the left wall when looking outside')
    if inward[0] * tangent[1] - inward[1] * tangent[0] < 0:
        centre = planar.add(centre, tangent, length)
        tangent = [-value for value in tangent]
    margin = p['display_thickness'] / 2 + gap
    base = planar.add(centre, inward, margin)
    adjacent_walls = [name for name in (item['wall'] for item in room['boundary'])
                      if name != wall_id and wall_vertices[name] & wall_vertices[wall_id]]
    if len(adjacent_walls) != 2:
        raise ValueError('Delivery shelving must terminate at two source wall corners')
    low, high = 0., length
    for adjacent in adjacent_walls:
        corner, _, normal, _ = wall_worktops.wall_frame(plan, room, adjacent, p)
        rate = planar.dot(tangent, normal)
        if abs(rate) < 1e-8:
            raise ValueError('Ambiguous delivery shelf end wall')
        back_distance = planar.dot(planar.add(base, corner, -1), normal)
        front_distance = back_distance + fitted_depth * planar.dot(inward, normal)
        limit = (margin - min(back_distance, front_distance)) / rate
        if rate > 0:
            low = max(low, limit)
        else:
            high = min(high, limit)
    start = planar.add(base, tangent, low)
    usable = high - low
    if profile is not None:
        usable -= inset
        if not depot_run < usable:
            raise ValueError('The depth changes must lie within the fitted shelf span')
        runs = [(0., door_run, fitted_depth, fitted_depth),
                (door_run, depot_run, depth, fitted_depth), (depot_run, usable, depth, depth)]
    else:
        runs = [(0., usable, depth, depth)]
    outline = [[value * p['display_scale'] for value in point] for point in floor.outline(plan, room)]
    floor_footprints, footprint, bays = [], [], []
    for index, (first, last, full_depth, base_depth) in enumerate(runs):
        segment_start = planar.add(start, tangent, first)
        run = last - first
        corners = planar.rectangle(segment_start, inward, tangent, full_depth, run)
        if run <= 0 or not planar.fits(corners, outline, margin):
            raise ValueError('Delivery shelf must fit completely inside the registered inner walls')
        floor_footprints.append(planar.rectangle(segment_start, inward, tangent, base_depth, run))
        if index == 0 or full_depth != runs[index - 1][2]:
            footprint.append(corners[1])
        footprint.append(corners[2])
        count = math.ceil(run / maximum_bay)
        bay_length = run / count
        if bay_length <= 2 * panel:
            raise ValueError('Delivery shelf bays must retain an open interior')
        bays.extend((first + index * bay_length, bay_length, full_depth, base_depth) for index in range(count))
    footprint = [start, *footprint, planar.add(start, tangent, usable)]

    catalog = furniture.validate_catalog(catalog)
    type_id = source['type']
    if catalog['types'][type_id]['recipe'] != 'open_shelving':
        raise ValueError('Delivery shelf requires the shared open shelving type')
    component = source['id'] + '_Furniture'
    yaw = math.degrees(math.atan2(inward[1], inward[0]))
    result = {'components': [{'id': component, 'grounded': True}], 'bodies': [], 'operations': []}
    for index, (distance, bay_length, full_depth, base_depth) in enumerate(bays, 1):
        bay_start = planar.add(start, tangent, distance)
        instance = {'id': f'{source["id"]}_Bay{index:02}', 'type': type_id, 'component': component,
                    'bindings': {'width': full_depth, 'length': bay_length, 'height': height, 'panel_t': panel},
                    'xyz': bay_start + [z], 'yaw_deg': yaw,
                    'front': 'positive_x', 'role': 'open_delivery_storage'}
        compiled = furniture.instantiate(catalog, instance, {})
        result['bodies'].extend({**body, 'level_id': level} for body in compiled['bodies'])
        first_operation = len(result['operations'])
        for operation in compiled['operations']:
            shape = planar.numeric_shape(operation['shape'], {})
            result['operations'].append({**operation, 'shape': {**shape, 'fixed': True}})
        shelf_id = instance['id'] + '_Shelf'
        if shelf_count != 1:
            shelf = result['bodies'].pop()
            board = result['operations'].pop()
            if shelf['id'] != shelf_id or board['body'] != shelf_id:
                raise ValueError('Open shelving must supply one reusable shelf board')
            for position in range(1, shelf_count + 1):
                offset = height * (position / (shelf_count + 1) - 0.5)
                board_id = shelf_id if offset == 0 else shelf_id + str(position)
                board_shape = dict(board['shape'])
                if board_shape['kind'] == 'polygon_prism':
                    board_shape['offset'] += offset
                else:
                    x, y, z0 = board_shape['origin']
                    board_shape['origin'] = [x, y, z0 + offset]
                result['bodies'].append({**shelf, 'id': board_id})
                result['operations'].append({**board, 'id': board_id, 'body': board_id, 'shape': board_shape})
        if base_depth < full_depth:
            cut_origin = planar.add(planar.add(bay_start, inward, base_depth), tangent, -1.)
            cut_points = planar.rectangle(cut_origin, inward, tangent, full_depth - base_depth + 1., bay_length + 2.)
            cutter = {'kind': 'polygon_prism', 'plane': 'XY', 'points': cut_points,
                      'offset': z - 1., 'depth': height / 2 + 1., 'fixed': True}
            for operation in result['operations'][first_operation:]:
                shape = operation['shape']
                bottom = shape['offset'] if shape['kind'] == 'polygon_prism' else shape['origin'][2]
                if operation['action'] == 'create' and bottom < z + height / 2:
                    body = operation['body']
                    result['operations'].append({'id': body + '_DepotClearance', 'body': body,
                                                 'action': 'cut', 'shape': cutter})
    body_ids = [body['id'] for body in result['bodies']]
    result['room'] = {'id': source['id'], 'room': room['label'], 'level': level, 'template_areas': [room['id']],
                      'body_ids': body_ids, 'presentation_scale': 1, 'origin_mm': start + [z],
                      'easter_egg_body_ids': [], 'fridge_door_body_ids': [], 'placement_qualified': False,
                      'layout_basis': source['basis'],
                      'wall_shelving': {'wall_id': wall_id, 'length_mm': usable, 'depth_mm': depth, 'height_mm': height,
                                        'footprint_mm': footprint, 'floor_footprints_mm': floor_footprints,
                                        'bay_count': len(bays), 'bay_lengths_mm': [bay[1] for bay in bays],
                                        'interior_shelf_count': shelf_count,
                                        'mounting_gap_mm': gap, 'dimensions_measured': False}}
    return result
