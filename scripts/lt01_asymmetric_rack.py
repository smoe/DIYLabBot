"""Portable split-undergrip rack concept and conditional static support audit."""
import itertools

import labware_transfer as handling
import pipetting_station as ps
import ps01_logistics_geometry as logistics
import sample_transport_model as vehicle
from centrifuge_robot_pickup import rack_geometry, tool_target


SOURCE = ps.ROOT / 'model/lt01-asymmetric-rack.shared.json'
FORMAT = 'solidcraftbot.lt01-asymmetric-rack/1'
RECIPE = {
    'pad_centres': 'outer_rack_columns',
    'pad_length': 'half_inherited_finger_depth',
    'bridge_thickness': 'inherited_finger_thickness',
}
REQUIREMENTS = (
    'positive_upper_capture', 'positive_longitudinal_capture', 'rack_to_carrier_lock', 'tube_retention',
    'vehicle_holding_and_bay_release_after_confirmed_grip', 'destination_support_before_grip_release',
)
TOLERANCE_MM = 1e-8


def load(source=SOURCE):
    spec = ps.read(source)
    ps.exact(spec, 'format id mode sources split_geometry required_functions', 'split undergrip source')
    ps.require(spec['format'] == FORMAT and spec['id'] == 'LT01.SplitUndergripRack'
               and spec['mode'] == 'static_concept' and spec['split_geometry'] == RECIPE
               and spec['required_functions'] == list(REQUIREMENTS), 'Static split undergrip concept required')
    refs = spec['sources']
    ps.exact(refs, 'handling vehicle_nest', 'split undergrip references')
    handling_source, nest = ps.bound(refs['handling']), ps.bound(refs['vehicle_nest'])
    ps.require(nest['sources']['handling'] == refs['handling'], 'Vehicle nest must match the pinned LT01 carrier')
    rack = ps.bound(handling_source['sources']['rack'])
    tr01 = vehicle.load(ps.assembly.validate_reference(nest['sources']['vehicle']))
    return spec, handling_source, rack, tr01, nest['adapter']


def _split_jaws(source, gap, pad_centres, pad_length, bridge_thickness):
    inherited = {part['id']: part for part in handling.gripper_parts(source, gap)}
    jaws = [inherited['Mount'], inherited['ActuatorEnvelope']]
    for side in ('Left', 'Right'):
        stem, lip = (inherited[side+name]['shape'] for name in ('Finger', 'SupportLip'))
        span_min = min(pad_centres)-pad_length/2
        span_max = max(pad_centres)+pad_length/2
        bridge = ps.box([stem['origin'][0], span_min, stem['origin'][2]],
                        [stem['size'][0], span_max-span_min, bridge_thickness])
        additions = []
        for centre in pad_centres:
            for shape in (stem, lip):
                x, _, z = shape['origin']
                width, _, height = shape['size']
                additions.append(ps.box([x, centre-pad_length/2, z], [width, pad_length, height]))
        jaws.append({**ps.part(side+'SplitJaw', bridge, '#839ca8', role='split_undergrip_jaw'),
                     'additions': additions})
    return jaws


def _bounds(points):
    return {'min': [min(axis) for axis in zip(*points)], 'max': [max(axis) for axis in zip(*points)]}


def _world_bounds(shape, frame):
    local = logistics.part_bounds({'shape': shape, 'additions': []})
    return _bounds([ps.robot.transform(frame, point)
                    for point in itertools.product(*zip(local['min'], local['max']))])


def _tool_parts(parts, frame):
    return {(part['id'], i): _world_bounds(shape, frame)
            for part in parts
            for i, shape in enumerate([part['shape'], *part.get('additions', [])])}


def _overlap(a, b):
    return all(min(upper_a, upper_b) - max(lower_a, lower_b) > TOLERANCE_MM
               for lower_a, upper_a, lower_b, upper_b in zip(a['min'], a['max'], b['min'], b['max']))


def _fixed_clearance(sweep, parts, label):
    obstacles = {part['id']: logistics.part_bounds(part) for part in parts}
    for jaw, swept in sweep.items():
        for obstacle, bounds in obstacles.items():
            ps.require(not _overlap(swept, bounds), f'{label}: {jaw} interferes with {obstacle}')
    return sorted(obstacles)


def _translated(parts, offset):
    return [logistics.translated_part(part, offset) for part in parts]


def _projection(slots, legacy, split):
    coordinates = [slot['tube_bottom_mm'][:2] for slot in slots]
    shape = _bounds(coordinates)

    def margin(hull):
        return min(min(a-b for a, b in zip(shape['min'], hull['min'])),
                   min(a-b for a, b in zip(hull['max'], shape['max'])))

    return {'slots': [slot['place_id'] for slot in slots], 'tube_centre_bounds_xy_mm': shape,
            'legacy_slot_margin_mm': margin(legacy), 'split_slot_margin_mm': margin(split)}


def _occupancies(slots, rack):
    last_row, last_column = rack['rows']-1, rack['columns']-1
    edge = [slot for slot in slots if slot['row'] in (0, last_row) or slot['column'] in (0, last_column)]
    cases = {'full': slots, 'perimeter': edge}
    for key, count in (('row', rack['rows']), ('column', rack['columns'])):
        for index in range(count):
            cases[f'{key}_{index+1}'] = [slot for slot in slots if slot[key] == index]
    cases.update({slot['place_id']+'_corner': [slot]
                  for slot in slots if slot['row'] in (0, last_row) and slot['column'] in (0, last_column)})
    return cases


def compile_concept(source=SOURCE):
    spec, handling_source, rack, tr01, adapter = load(source)
    p = handling.parameters(handling_source)
    vehicle_parts, cover, nest_origin, expanded = logistics.vehicle_parts(tr01, handling_source, adapter)
    native_parts = {part['id']: part for part in logistics.lowered_parts(expanded)}
    neighboring_bay = 2 if adapter['bay_index'] == 0 else 1
    tube = native_parts[f'B{neighboring_bay}_Tube01']
    template = tube['shape']
    model = rack_geometry({'rack': {**rack, 'selected_slot': 1, 'position_mm': [0, 0, 0], 'yaw_deg': 0},
                           'transport_requirement': {'position_target_mm': 0}},
                          {'tube_radius': template['radius'], 'tube_length': template['height']})
    slots = model['slots']
    seat_height = handling.seat_height(handling_source)
    carrier = handling.carrier_parts(handling_source, rack['size_mm'])
    rack_parts = _translated(model['parts'], [0, 0, seat_height])
    tube_parts = []
    for slot in slots:
        point = slot['tube_bottom_mm']
        desired = [point[0], point[1], point[2]+seat_height]
        movement = [a-b for a, b in zip(desired, template['origin'])]
        tube_parts.append(logistics.translated_part({**tube, 'id': slot['place_id']+'.TubeEnvelope'}, movement))

    # The existing tool frame maps its split direction to the rack's long axis.
    frame = tool_target([0, 0, p['foot_h']], 0, 90)
    centres = [min(s['tube_bottom_mm'][0] for s in slots), max(s['tube_bottom_mm'][0] for s in slots)]
    pad_length = p['finger_d']/2
    ps.require(centres[1]-centres[0] > pad_length, 'Distinct support pad regions required')
    closed = _split_jaws(handling_source, p['carrier_d'], centres, pad_length, p['finger_t'])
    opened = _split_jaws(handling_source, p['open_gap'], centres, pad_length, p['finger_t'])
    closed_geometry, open_geometry = (_tool_parts(parts, frame) for parts in (closed, opened))
    sweep = {key: _bounds([closed_geometry[key]['min'], closed_geometry[key]['max'],
                           open_geometry[key]['min'], open_geometry[key]['max']])
             for key in closed_geometry}

    # The only intended lip-to-carrier contact is the coplanar underside.
    contacts = []
    for pad in closed_geometry.values():
        if abs(pad['max'][2]-p['foot_h']) > TOLERANCE_MM:
            continue
        low = [max(pad['min'][0], -p['carrier_w']/2), max(pad['min'][1], -p['carrier_d']/2)]
        high = [min(pad['max'][0], p['carrier_w']/2), min(pad['max'][1], p['carrier_d']/2)]
        if all(a < b for a, b in zip(low, high)):
            contacts.append({'min': low, 'max': high})
    ps.require(len(contacts) == 4, 'Four underside pads must reach the carrier')
    split_hull = _bounds([corner for rect in contacts
                          for corner in itertools.product(*zip(rect['min'], rect['max']))])
    legacy_hull = {'min': [-p['finger_d']/2, -p['carrier_d']/2],
                   'max': [p['finger_d']/2, p['carrier_d']/2]}
    cases = {name: _projection(items, legacy_hull, split_hull)
             for name, items in _occupancies(slots, rack).items()}
    ps.require(all(row['split_slot_margin_mm'] > 0 for row in cases.values()),
               'Split support hull must cover every occupied rack case')

    carrier_clear = _fixed_clearance(sweep, [*carrier, *rack_parts, *tube_parts], 'Loaded carrier')
    shifted = _translated(vehicle_parts, [-v for v in nest_origin])
    nest_clear = _fixed_clearance(sweep, shifted, 'TR01 nest with opposite bay')
    overhang = handling.grip_interface_report(handling_source)
    return {
        'format': FORMAT, 'id': spec['id'], 'mode': spec['mode'],
        'source_references': spec['sources'],
        'rack': {'source': handling_source['sources']['rack'], 'slot_ids': [slot['place_id'] for slot in slots]},
        'support': {
            'pad_centres_x_mm': centres, 'pad_length_mm': pad_length, 'closed_contact_rectangles_xy_mm': contacts,
            'legacy_support_hull_xy_mm': legacy_hull, 'split_support_hull_xy_mm': split_hull,
            'occupancy_cases': cases,
            'empty_assembly_com_xy_mm': None,
            'conditions': ['Upright stationary carrier and coplanar engaged support pads.',
                           'Measured empty carrier, rack and keeper centre of mass projects inside the support hull.',
                           'Tube masses are nonnegative and their centres of mass project onto their nominal slot axes.'],
            'physical_static_load_verified': False,
        },
        'clearance': {
            'parked_jaw_sweep_passed': True,
            'known_open_lip_clearance_per_side_mm': overhang['open_lip_clearance_per_side_mm'],
            'known_lip_to_dock_plane_clearance_mm': overhang['lip_to_dock_clearance_mm'],
            'known_support_overlap_per_side_mm': overhang['support_overlap_per_side_mm'],
            'carrier_and_sample_checked_bodies': carrier_clear, 'uncovered_vehicle_checked_bodies': nest_clear,
            'vehicle_cassette_interface': tr01['cassette_interface']['id'],
            'vehicle_pin_pattern_mm': tr01['cassette_interface']['pin_pattern_mm'],
            'vehicle_nest_origin_mm': nest_origin, 'cover_must_be_removed': True,
        },
        'geometry': {
            'length_unit': 'mm', 'carrier_frame': 'centre of support plane at parked LT01 carrier',
            'carrier_parts': carrier, 'guided_rack_parts': rack_parts, 'full_occupancy_tube_envelopes': tube_parts,
            'tool_to_carrier': frame, 'gripper_open_parts': opened, 'gripper_closed_parts': closed,
            'vehicle_nest_parts_tr01_frame': [part for part in vehicle_parts if part['id'].startswith('LT01')],
            'cover_envelope_tr01_frame': cover,
        },
        'requirements_open': spec['required_functions'],
        'qualification': {'geometry_model_only': True, 'masses_measured': False,
                          'load_capacity_kg': None, 'contact_forces_verified': False,
                          'retention_verified': False, 'motion_verified': False, 'hardware_verified': False},
    }
