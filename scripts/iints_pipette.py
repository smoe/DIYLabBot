"""Shared geometry and ideal displacement for the SP03 laboratory pipette."""
import copy
import json
import math
from pathlib import Path
import sys

import iints_pipette_gears as gears
import robot_spec
from tube_cam_model import pose_change_point
import tube_carrier_model as portable

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'model/iints-pipette.shared.json'
SCHEMA = ROOT / 'model/iints-pipette.schema.json'
digest = robot_spec.digest
evaluate = robot_spec.evaluate
VARIANTS = {'insulin_syringe', 'iints_reservoir'}
JOINT = 'PlungerTravel'
MOTOR_JOINT = 'MotorRotation'
SCREW_JOINTS = ('LeftScrewRotation', 'RightScrewRotation')
seal_length_mm = 3


def finite_number(value):
    return type(value) in (float, int) and math.isfinite(value)


def check_declared_fields(value, contract, location):
    """Reject undeclared drive options without requiring a schema runtime."""
    if 'required' in contract:
        if not isinstance(value, dict) or set(value) != set(contract['required']):
            raise ValueError('Missing or undeclared SP03 fields in ' + location)
        for key, child in contract['properties'].items():
            check_declared_fields(value[key], child, f'{location}.{key}')
    elif 'const' in contract and value != contract['const']:
        raise ValueError('Unsupported SP03 value in ' + location)


def load(path=SOURCE):
    spec = json.loads(Path(path).read_text(encoding='utf-8'))
    if (spec['format'] != 'solidcraftbot.iints-pipette/2' or spec['id'] != 'SP03'
            or spec['recipe'] != 'synchronized_dual_screw_syringe_drive/1'
            or spec['units'] != {'length': 'mm', 'volume': 'uL'}
            or set(spec['variants']) != VARIANTS):
        raise ValueError('Unsupported SP03 source or variant contract')
    if spec['qualification'] != {
        'component_fit_verified': False,
        'dosing_verified': False,
        'hardware_control_implemented': False,
        'anti_racking_under_load_verified': False,
    } or any(type(value) is not bool for value in spec['qualification'].values()):
        raise ValueError('SP03 qualification must remain open')
    if type(spec['drive']['full_steps_per_revolution']) is not int or spec['drive']['full_steps_per_revolution'] < 1:
        raise ValueError('Expected a positive full-step count per revolution')
    if spec['drive']['screw_hand'] != 'right':
        raise ValueError('Both SP03 screws must use the same right-hand helix convention')
    contract = json.loads(SCHEMA.read_text(encoding='utf-8'))['properties']
    for key in ('drive', 'tolerance_budget'):
        check_declared_fields(spec[key], contract[key], key)
    example = spec['tolerance_budget']['lead_mismatch_example']
    differences = example['difference_um']
    if (not finite_number(example['reference_travel_mm']) or example['reference_travel_mm'] <= 0
            or not isinstance(differences, list) or len(differences) != 2
            or any(not finite_number(value) or value <= 0 for value in differences)
            or differences[0] > differences[1]):
        raise ValueError('Invalid illustrative spindle lead mismatch range')
    for variant in spec['variants']:
        parameters(case_spec(spec, variant))
    return spec


def case_spec(spec, variant):
    """Derive either cartridge in the same mechanism coordinate frame."""
    if variant not in spec['variants']:
        raise ValueError('Unknown SP03 cartridge: ' + str(variant))
    row = spec['variants'][variant]
    drive = spec['drive']
    gear_train = drive['gear_train']
    guide = drive['guides']
    fit = drive['fit']
    capacity = row['nominal_capacity_ul']
    if not finite_number(capacity) or capacity <= 0:
        raise ValueError('Expected a positive nominal capacity in uL')

    def dimension(expression, bounds, description, unit='mm'):
        return {'expression': expression, 'unit': unit, 'range': bounds, 'description': description}

    tooth_count = gear_train['teeth_each']
    if type(tooth_count) is not int or not 20 <= tooth_count <= 40 or tooth_count % 2:
        raise ValueError('The symmetric 1:1 gear train requires an even tooth count')

    values = {
        'barrelInnerRadius': dimension(evaluate(row['bore_mm'], {}) / 2, [1.5, 6], 'Barrel bore radius'),
        'barrelWall': dimension(row['barrel_wall_mm'], [0.5, 2], 'Illustrative barrel wall'),
        'barrelOuterRadius': dimension('barrelInnerRadius+barrelWall', [2, 8], 'Derived barrel outer radius'),
        'outletLength': dimension(row['outlet']['length_mm'], [4, 25], 'Outlet length'),
        'outletRadius': dimension(evaluate(row['outlet']['outer_diameter_mm'], {}) / 2, [0.1, 2], 'Outlet outer radius'),
        'outletBoreRadius': dimension(evaluate(row['outlet']['bore_mm'], {}) / 2, [0.03, 1], 'Outlet lumen radius'),
        'axisZ': dimension(drive['axis_height_mm'], [32, 45], 'Syringe axis height'),
        'screwLead': dimension(drive['lead_mm_per_revolution'], [0.1, 4], 'Linear travel per spindle revolution'),
        'endReserve': dimension(drive['travel_reserve_per_end_mm'], [0.5, 4], 'Reserved stroke at each end'),
        'sweptStroke': dimension(
            f'{capacity}/({math.pi}*barrelInnerRadius*barrelInnerRadius)', [10, 65], 'Nominal geometric stroke'),
        'workStroke': dimension('sweptStroke-2*endReserve', [1, 64], 'Travel between working limits'),
        'barrelLength': dimension(f'sweptStroke+{seal_length_mm}', [13, 68], 'Barrel length including piston seal'),
        'buttonY': dimension(drive['capture_home_mm'], [55, 80], 'Shared home for the plunger capture'),
        'driveTravel': dimension(drive['available_travel_mm'], [40, 65], 'Travel available in the shared drive frame'),
        'driveEndY': dimension('buttonY+driveTravel+27', [122, 172], 'Rear thrust bearing block front face'),
        'gearModule': dimension(gear_train['module_mm'], [0.8, 1.2], 'Common spur gear module'),
        'motorPitchRadius': dimension(f'{tooth_count}*gearModule/2', [8, 24], 'Motor gear pitch radius'),
        'screwPitchRadius': dimension('motorPitchRadius', [8, 24], 'Matched output gear pitch radius'),
        'gearSpacing': dimension('motorPitchRadius+screwPitchRadius', [16, 48], 'Motor to screw pitch centre distance'),
        'gearPressureAngle': dimension(gear_train['pressure_angle_deg'], [20, 20], 'Gear pressure angle', 'deg'),
        'gearBacklash': dimension(gear_train['pitch_backlash_mm'], [0.05, 0.4], 'Total pitch-circle backlash target'),
        'gearWidth': dimension(gear_train['face_width_mm'], [4, 6], 'Gear face width'),
        'railRadius': dimension(guide['rail_radius_mm'], [2.8, 3.2], 'Linear guide rail radius'),
        'guideZ': dimension('axisZ+14', [46, 59], 'Guide centre above the two screw axes'),
        'bushingLength': dimension(guide['bushing_length_mm'], [8, 12], 'Bearing length'),
        'bushingSpan': dimension(guide['bushing_center_distance_mm'], [18, 22], 'Guide bearing centre spacing'),
        'bushingClearance': dimension(guide['nominal_radial_clearance_mm'], [0.02, 0.15], 'Nominal radial clearance'),
        'guideRelief': dimension(guide['right_guide_transverse_relief_mm'], [0.05, 0.4], 'Right bushing transverse relief'),
        'rightNutClearance': dimension(drive['right_nut_transverse_clearance_per_side_mm'], [0.15, 0.5], 'Right nut transverse mounting clearance'),
        'leftNutClearance': dimension(fit['left_nut_transverse_clearance_per_side_mm'], [0.05, 0.15], 'Left nut transverse mounting clearance'),
        'nutVerticalClearance': dimension(fit['nut_vertical_clearance_per_side_mm'], [0.05, 0.15], 'Nut vertical mounting clearance'),
        'flangeShim': dimension(fit['barrel_flange_shim_mm'], [0.25, 0.75], 'Selected barrel flange clamp shim'),
        'padShim': dimension(fit['plunger_pad_shim_mm'], [0.25, 0.75], 'Selected plunger capture shim'),
        'nutShimStock': dimension(fit['nut_shim_stock_mm'], [0.5, 0.5], 'Nominal stock thickness for each nut shim'),
        'nutTrimLeft': dimension(fit['nut_trim_left_mm'], [-0.25, 0.25], 'Axial setup trim of the left nut'),
        'nutTrimRight': dimension(fit['nut_trim_right_mm'], [-0.25, 0.25], 'Axial setup trim of the right nut'),
        'rotationLimit': dimension(250000, [250000, 250000], 'CAD joint range guard', 'deg'),
    }
    return {
        'id': spec['id'], 'status': spec['status'], 'variant': variant,
        'nominal_capacity_ul': capacity, 'full_steps_per_revolution': drive['full_steps_per_revolution'],
        'outlet_kind': row['outlet']['kind'], 'parameters': values, 'gear_teeth': tooth_count,
        'screw_hand': drive['screw_hand'], 'tolerance_budget': copy.deepcopy(spec['tolerance_budget']),
    }


def parameters(case):
    for name, row in case['parameters'].items():
        if isinstance(row['expression'], str) and name not in {
            'barrelOuterRadius', 'sweptStroke', 'workStroke', 'barrelLength', 'driveEndY', 'gearSpacing',
            'motorPitchRadius', 'screwPitchRadius', 'guideZ'
        }:
            raise ValueError('Expected a numeric SP03 input: ' + name)
    p = robot_spec.parameters(case)
    for name, row in case['parameters'].items():
        if not row['range'][0] <= p[name] <= row['range'][1]:
            raise ValueError('SP03 parameter out of range: ' + name)
    if not p['outletBoreRadius'] < p['outletRadius'] < p['barrelInnerRadius']:
        raise ValueError('Outlet needs a continuous bore and positive wall thickness')
    if p['workStroke'] > p['driveTravel'] or p['buttonY'] - p['barrelLength'] < 10:
        raise ValueError('Syringe working travel or capture exceeds the common drive envelope')
    if p['gearSpacing'] < 20 or p['railRadius'] + p['bushingClearance'] + p['guideRelief'] >= 4:
        raise ValueError('Side drive or guide relief exceeds the bearing layout')
    return p


def swept_area(p):
    return math.pi * p['barrelInnerRadius'] ** 2


def drive_ratio(p):
    """Signed output rotations per motor rotation for either external mesh."""
    return -p['motorPitchRadius'] / p['screwPitchRadius']


def target_stroke(case, p, current_mm, action, volume_ul):
    """Calculate ideal axial displacement in working coordinates, with no side effects."""
    if action not in ('aspirate', 'dispense'):
        raise ValueError('Expected aspirate or dispense')
    if not finite_number(current_mm) or not 0 <= current_mm <= p['workStroke']:
        raise ValueError('Initial plunger position exceeds working travel')
    if not finite_number(volume_ul) or volume_ul <= 0:
        raise ValueError('Expected a positive laboratory volume in uL')
    travel_mm = volume_ul / swept_area(p)
    target_mm = current_mm + travel_mm if action == 'aspirate' else current_mm - travel_mm
    if not -1e-10 <= target_mm <= p['workStroke'] + 1e-10:
        raise ValueError('Requested displacement exceeds remaining working travel')
    return min(p['workStroke'], max(0.0, target_mm))


def interfaces(case, p):
    area = swept_area(p)
    span = p['bushingSpan']
    bearing_origins = [p['buttonY'] - 12, p['buttonY'] - 12 + span]
    guide_interval = [p['buttonY'] - 22, p['driveEndY'] + 6]
    screw_interval = [p['buttonY'] - 16, p['driveEndY'] - 2]
    nut_starts = [p['buttonY'] + 13 + p['nutShimStock'] + p[key]
                  for key in ('nutTrimLeft', 'nutTrimRight')]
    nut_intervals = [[start, start + 7] for start in nut_starts]
    first_nut = min(row[0] for row in nut_intervals)
    last_nut = max(row[1] for row in nut_intervals)
    gear_reversal_mm = p['screwLead'] * p['gearBacklash'] / (math.tau * p['screwPitchRadius'])
    return {
        'variant': case['variant'],
        'nominal_capacity_ul': case['nominal_capacity_ul'],
        'usable_geometric_displacement_ul': area * p['workStroke'],
        'full_step_geometric_displacement_ul': (
            area * p['screwLead'] * abs(drive_ratio(p)) / case['full_steps_per_revolution']
        ),
        'nominal_stroke_mm': p['sweptStroke'],
        'working_stroke_mm': p['workStroke'],
        'outlet': {'kind': case['outlet_kind'], 'point_mm': [0, -3-p['outletLength'], p['axisZ']],
                   'outward_axis': [0, -1, 0]},
        'verified_minimum_transfer_ul': None,
        'delivered_liquid_verified': False,
        'synchronized_drive': {
            'lead_mm_per_revolution': p['screwLead'], 'screw_hand': case['screw_hand'],
            'screw_axes_xz_mm': [[-p['gearSpacing'], p['axisZ']], [p['gearSpacing'], p['axisZ']]],
            'plunger_axis_xz_mm': [0, p['axisZ']],
            'signed_motor_to_screw_ratio': drive_ratio(p),
            'teeth_each': case['gear_teeth'], 'pitch_centre_distance_mm': p['gearSpacing'],
            'output_tooth_phase_deg_xz': 180 / case['gear_teeth'],
            'couplings': [
                {'driver': MOTOR_JOINT, 'output': joint, 'gear_body': side+'Gear',
                 'driver_teeth': case['gear_teeth'], 'output_teeth': case['gear_teeth'],
                 'screw_hand': case['screw_hand']}
                for side, joint in zip(('Left', 'Right'), SCREW_JOINTS)
            ],
            'pitch_backlash_assumption_mm': p['gearBacklash'],
            'nominal_left_right_displacement_difference_mm': 0,
            'rail_axial_interval_mm': guide_interval,
            'bearing_intervals_at_rest_mm': [[y, y + p['bushingLength']] for y in bearing_origins],
            'guide_support_margin_at_limits_mm': [
                bearing_origins[0] - guide_interval[0],
                guide_interval[1] - (bearing_origins[-1] + p['bushingLength'] + p['workStroke']),
            ],
            'modelled_threaded_zone_mm': screw_interval,
            'nut_interval_at_rest_mm': [first_nut, last_nut],
            'nut_intervals_at_rest_mm': dict(zip(('left', 'right'), nut_intervals)),
            'thread_zone_margin_at_limits_mm': [
                first_nut - screw_interval[0],
                screw_interval[1] - (last_nut + p['workStroke']),
            ],
            'guide_bearing_centre_spacing_mm': span,
            'right_guide_transverse_relief_mm': p['guideRelief'],
            'right_nut_transverse_clearance_per_side_mm': p['rightNutClearance'],
            'axial_contact_pairs': [],
            'cartridge_service': {
                'pose': 'rest', 'lift_axis': [0, 0, 1],
                'removed_body_ids': ['FrontSyringeSeat', 'FlangeFrontStop', 'FlangeRearStop', 'FlangeClampShim'],
                'cartridge_body_ids': ['Barrel', 'Nose', 'Outlet', 'BarrelFlange',
                                       'PlungerSeal', 'PlungerRod', 'PlungerButton'],
            },
            'tolerance_budget': {
                **copy.deepcopy(case['tolerance_budget']),
                'nominal_button_free_travel_mm': 0,
                'nominal_flange_free_travel_mm': 0,
                'ideal_pitch_backlash_only_mm': gear_reversal_mm,
                'ideal_pitch_backlash_only_ul': gear_reversal_mm * area,
                'one_tooth_assembly_index_mm': p['screwLead'] / case['gear_teeth'],
                'total_axial_reversal_mm': None,
                'total_differential_skew_mm': None,
            },
            'tilt_under_load_measured': False,
        },
    }


def expanded(case, p):
    """Build the same axial drive, syringe retention and piston capture in both variants."""
    source = {
        'id': case['id'], 'status': case['status'],
        'components': [{'id': 'Frame', 'grounded': True}, {'id': 'Carriage', 'grounded': False},
                       {'id': 'MotorRotor', 'grounded': False}, {'id': 'LeftSpindle', 'grounded': False},
                       {'id': 'RightSpindle', 'grounded': False}],
        'bodies': [], 'operations': [],
        'joints': [{'id': JOINT, 'type': 'slider', 'parent': 'Frame', 'child': 'Carriage',
                    'axis': [0, 1, 0], 'origin': [0, 'buttonY', 'axisZ'], 'reference_x': [1, 0, 0],
                    'limit_parameter': 'workStroke', 'limits_mm': [0, p['workStroke']]}],
        'interfaces': interfaces(case, p),
        'parameter_values': p,
    }
    for name, child, x in ((MOTOR_JOINT, 'MotorRotor', 0),
                           (SCREW_JOINTS[0], 'LeftSpindle', '-gearSpacing'),
                           (SCREW_JOINTS[1], 'RightSpindle', 'gearSpacing')):
        source['joints'].append({
            'id': name, 'type': 'revolute', 'parent': 'Frame', 'child': child,
            'axis': [0, 1, 0], 'origin': [x, 'driveEndY', 'axisZ'], 'reference_x': [1, 0, 0],
            'limit_parameter': 'rotationLimit', 'limits_deg': [-p['rotationLimit'], p['rotationLimit']],
        })
    metal, base, drive, piston = '#a8b7bf', '#253e50', '#356980', '#eb9b49'

    def shape(name, kind, origin, color=metal, component='Frame', role='mechanical_envelope',
              opacity=1, **dimensions):
        source['bodies'].append({'id': name, 'component': component, 'role': role,
                                 'appearance': {'color': color, 'opacity': opacity}})
        geometry = {'kind': kind, **dimensions}
        if origin is not None:
            geometry['origin'] = origin
        source['operations'].append({'id': name, 'body': name, 'action': 'create',
                                     'shape': geometry})

    def cut(name, target, kind, origin, **dimensions):
        source['operations'].append({'id': name, 'body': target, 'action': 'cut',
                                     'shape': {'kind': kind, 'origin': origin, **dimensions}})

    def box(name, origin, size, **kwargs):
        shape(name, 'box', origin, size=size, **kwargs)

    def cyl(name, origin, radius, length, **kwargs):
        shape(name, 'cylinder', origin, radius=radius, height=length, axis=[0, 1, 0], **kwargs)

    def bore(name, target, origin, radius, length):
        cut(name, target, 'cylinder', origin, radius=radius, height=length, axis=[0, 1, 0])

    def ring(name, origin, outer, inner, length, **kwargs):
        cyl(name, origin, outer, length, **kwargs)
        x, y, z = origin
        bore(name + 'Bore', name, [x, f'({y})-0.1', z], inner, f'({length})+0.2')

    def axial_contact(a, b, y, motion='fixed'):
        source['interfaces']['synchronized_drive']['axial_contact_pairs'].append({
            'upstream_body': a, 'downstream_body': b,
            'axial_plane_at_rest_mm': evaluate(y, p), 'motion': motion,
        })

    box('BasePlate', ['-gearSpacing-16', 0, 0], ['2*gearSpacing+32', 'driveEndY+48', 5], color=base)
    ring('Barrel', [0, 0, 'axisZ'], 'barrelOuterRadius', 'barrelInnerRadius', 'barrelLength',
         color='#b6dce5', opacity=0.38, role='syringe_barrel')
    ring('Nose', [0, -3, 'axisZ'], 'barrelOuterRadius', 'outletBoreRadius', 3,
         role='wetted_outlet_transition')
    ring('Outlet', [0, '-3-outletLength', 'axisZ'], 'outletRadius', 'outletBoreRadius', 'outletLength',
         role=case['outlet_kind'])
    ring('BarrelFlange', [0, 'barrelLength-3', 'axisZ'], 'barrelOuterRadius+2.5',
         'barrelOuterRadius', 3, role='fixed_syringe_flange')
    # The removable rear clamp and selected shim seat the flange against a
    # frame datum. Axial preload and fastener design remain open.
    for name, y in (('FrontSyringeSeat', 3), ('FlangeFrontStop', 'barrelLength-6'),
                    ('FlangeRearStop', 'barrelLength+flangeShim')):
        box(name, [-12, y, 5], [24, 3, 'axisZ+barrelOuterRadius-2'], color=base,
            role='syringe_retention')
        bore(name + 'Opening', name, [0, f'({y})-0.1', 'axisZ'], 'barrelOuterRadius+0.2', 3.2)
    ring('FlangeClampShim', [0, 'barrelLength', 'axisZ'], 'barrelOuterRadius+2.5',
         'barrelOuterRadius+0.2', 'flangeShim', role='selective_axial_flange_clamp_shim')
    axial_contact('FlangeFrontStop', 'BarrelFlange', 'barrelLength-3')
    axial_contact('BarrelFlange', 'FlangeClampShim', 'barrelLength')
    axial_contact('FlangeClampShim', 'FlangeRearStop', 'barrelLength+flangeShim')

    cyl('PlungerSeal', [0, 'endReserve', 'axisZ'], 'barrelInnerRadius-0.04', seal_length_mm,
        color=piston, component='Carriage', role='illustrative_piston_seal')
    cyl('PlungerRod', [0, f'endReserve+{seal_length_mm}', 'axisZ'], 1.15,
        f'buttonY-endReserve-{seal_length_mm}', component='Carriage')
    cyl('PlungerButton', [0, 'buttonY', 'axisZ'], 6, 3, color=piston, component='Carriage')

    # The slot opens upward for service access. Identical cheeks carry tension
    # to the front jaw. The separate rear pressure pad seats against the button.
    box('FrontJaw', [-12, 'buttonY-3', 'axisZ-8'], [24, 3, 16], color=drive,
        component='Carriage', role='pulls_plunger_during_aspiration')
    cut('FrontJawRodSlot', 'FrontJaw', 'box', [-1.6, 'buttonY-3.1', 'axisZ-1.6'],
        size=[3.2, 3.2, 9.7])
    box('RearJaw', ['-gearSpacing-8', 'buttonY+5', 'axisZ-10'],
        ['2*gearSpacing+16', 8, 'guideZ-axisZ+4.5'], color=drive,
        component='Carriage', role='centred_thrust_crosshead')
    cyl('PlungerPadShim', [0, 'buttonY+3', 'axisZ'], 6, 'padShim', color=metal,
        component='Carriage', role='selective_capture_shim')
    cyl('PlungerPressurePad', [0, 'buttonY+3+padShim', 'axisZ'], 6, '2-padShim', color=piston,
        component='Carriage', role='pressure_pad_envelope')
    axial_contact('FrontJaw', 'PlungerButton', 'buttonY', 'carriage')
    axial_contact('PlungerButton', 'PlungerPadShim', 'buttonY+3', 'carriage')
    axial_contact('PlungerPadShim', 'PlungerPressurePad', 'buttonY+3+padShim', 'carriage')
    axial_contact('PlungerPressurePad', 'RearJaw', 'buttonY+5', 'carriage')
    for side, cheek_x in (('Left', -12), ('Right', 9)):
        cheek = 'JawBridge' + side
        box(cheek, [cheek_x, 'buttonY', 'axisZ-6'], [3, 5, 12], color=drive,
            component='Carriage', role='symmetric_aspiration_force_path')
        axial_contact('FrontJaw', cheek, 'buttonY', 'carriage')
        axial_contact(cheek, 'RearJaw', 'buttonY+5', 'carriage')

    for side, x in (('Left', '-gearSpacing'), ('Right', 'gearSpacing')):
        spindle = side + 'Spindle'
        guide_housing = 'GuideHousing' + side
        sleeve_y = 'buttonY-12'
        end_sleeve_y = sleeve_y + '+bushingSpan'
        cyl('GuideRail' + side, [x, 'buttonY-22', 'guideZ'], 'railRadius', 'driveTravel+55',
            role='fixed_linear_guide')
        box(guide_housing, [x+'-5.5', sleeve_y, 'guideZ-5.5'],
            [11, 'bushingSpan+bushingLength', 11], color=drive, component='Carriage')
        bore(guide_housing+'Through', guide_housing, [x, sleeve_y+'-0.1', 'guideZ'],
             'railRadius+bushingClearance+guideRelief+0.15', 'bushingSpan+bushingLength+0.2')
        for end, y in (('Front', sleeve_y), ('Rear', end_sleeve_y)):
            sleeve = 'GuideBushing' + end + side
            bore(guide_housing+end+'Seat', guide_housing, [x, y, 'guideZ'], 4.4, 'bushingLength')
            cyl(sleeve, [x, y, 'guideZ'], 4.4, 'bushingLength', component='Carriage',
                role='reference_guide_bushing' if side == 'Left' else 'transversely_relieved_guide_bushing')
            offsets = ('',) if side == 'Left' else ('-guideRelief', '+guideRelief')
            for i, offset in enumerate(offsets):
                bore(sleeve+'Bore'+str(i), sleeve, [x+offset, y+'-0.1', 'guideZ'],
                     'railRadius+bushingClearance', 'bushingLength+0.2')
            retainer = sleeve + 'Retainer'
            outside_y = y + '-1' if end == 'Front' else y + '+bushingLength'
            ring(retainer, [x, outside_y, 'guideZ'], 5.2, 'railRadius+bushingClearance+guideRelief+0.15', 1,
                 component='Carriage', role='guide_bushing_end_retainer')
            if end == 'Front':
                axial_contact(retainer, sleeve, y, 'carriage')
                axial_contact(sleeve, guide_housing, y+'+bushingLength', 'carriage')
            else:
                axial_contact(guide_housing, sleeve, y, 'carriage')
                axial_contact(sleeve, retainer, y+'+bushingLength', 'carriage')

        for end, y in (('Front', 'buttonY-22'), ('Rear', 'driveEndY')):
            block = end + 'RailSupport' + side
            box(block, [x+'-7', y, 5], [14, 6, 'guideZ+3'], color=base)
            bore(block+'GuideSeat', block, [x, y+'-0.1', 'guideZ'], 'railRadius+0.08', 6.2)
            bore(block+'ScrewPassage', block, [x, y+'-0.1', 'axisZ'], 4.2, 6.2)
            if end == 'Front':
                ring('FrontScrewBearing'+side, [x, y, 'axisZ'], 4.1, 2.08, 6,
                     role='floating_end_radial_bearing')
            else:
                bore(block+'OuterRaceSeat', block, [x, y+'+1', 'axisZ'], 5.5, 5.1)
                ring('RearScrewBearing'+side, [x, y+'+1', 'axisZ'], 5.4, 4.4, 5,
                     role='axially_retained_stationary_outer_race')
                ring('RearScrewInnerRace'+side, [x, y+'+1', 'axisZ'], 3.65, 2, 5, component=spindle,
                     role='rotating_inner_race_envelope')
                ring('RearScrewRetainer'+side, [x, y+'+6', 'axisZ'], 6.5, 4.2, 2,
                     role='outer_race_retainer_attached_to_frame')
                axial_contact(block, 'RearScrewBearing'+side, y+'+1')
                axial_contact('RearScrewBearing'+side, 'RearScrewRetainer'+side, y+'+6')
                axial_contact(block, 'RearScrewRetainer'+side, y+'+6')

        cyl('Spindle'+side, [x, 'buttonY-23', 'axisZ'], 2, 'driveTravel+66+gearWidth',
            component=spindle, role='same_hand_lead_screw_envelope')
        for name, y in (('InnerThrustCollar', 'driveEndY-1'), ('OuterThrustCollar', 'driveEndY+6')):
            ring(name+side, [x, y, 'axisZ'], 3.8, 2, 2, component=spindle,
                 role='axial_shoulder_for_bidirectional_thrust')
        axial_contact('InnerThrustCollar'+side, 'RearScrewInnerRace'+side, 'driveEndY+1')
        axial_contact('RearScrewInnerRace'+side, 'OuterThrustCollar'+side, 'driveEndY+6')

        bore('RearJawSpindle'+side, 'RearJaw', [x, 'buttonY+4.9', 'axisZ'], 2.7, 8.2)
        nut, cage, keeper = ('LeadNut'+side, 'NutCage'+side, 'NutKeeper'+side)
        nut_clearance = 'rightNutClearance' if side == 'Right' else 'leftNutClearance'
        front_stock = 'nutShimStock+nutTrim'+side
        rear_stock = 'nutShimStock-nutTrim'+side
        cage_start = 'buttonY+13'
        nut_start = cage_start + '+' + front_stock
        nut_end = nut_start + '+7'
        cage_end = cage_start + '+7+2*nutShimStock'
        box(nut, [x+'-4.5', nut_start, 'axisZ-4.5'], [9, 7, 9], color=piston,
            component='Carriage', role='captured_lead_nut_envelope')
        bore(nut+'Bore', nut, [x, nut_start+'-0.1', 'axisZ'], 2.08, 7.2)
        box(cage, [x+'-7', cage_start, 'axisZ-6.5'], [14, '7+2*nutShimStock', 13], color=drive,
            component='Carriage', role='nonrotating_nut_cage')
        cut(cage+'Pocket', cage, 'box',
            [x+'-4.5-'+nut_clearance, cage_start+'-0.1', 'axisZ-4.5-nutVerticalClearance'],
            size=['9+2*'+nut_clearance, '7.2+2*nutShimStock', '9+2*nutVerticalClearance'])
        front_shim, rear_shim = ('NutFrontShim'+side, 'NutRearShim'+side)
        for shim, y, stock in ((front_shim, cage_start, front_stock), (rear_shim, nut_end, rear_stock)):
            box(shim, [x+'-4.5', y, 'axisZ-4.5'], [9, '('+stock+')', 9],
                component='Carriage', role='selective_nut_phase_shim')
            bore(shim+'Bore', shim, [x, y+'-0.1', 'axisZ'], 2.7, '('+stock+')+0.2')
        box(keeper, [x+'-7', cage_end, 'axisZ-6.5'], [14, 3, 13], color=drive,
            component='Carriage', role='axial_nut_retention')
        bore(keeper+'ScrewClearance', keeper, [x, cage_end+'-0.1', 'axisZ'], 2.7, 3.2)
        axial_contact('RearJaw', front_shim, cage_start, 'carriage')
        axial_contact(front_shim, nut, nut_start, 'carriage')
        axial_contact(nut, rear_shim, nut_end, 'carriage')
        axial_contact(rear_shim, keeper, cage_end, 'carriage')

    # The two outer gears have identical phase and are driven by one external
    # mesh per screw. The installed hubs are indexed at the aligned home datum.
    half_tooth = 180 / case['gear_teeth']
    for name, x, phase, component in (
        ('MotorGear', 0, 0, 'MotorRotor'), ('LeftGear', '-gearSpacing', half_tooth, 'LeftSpindle'),
        ('RightGear', 'gearSpacing', half_tooth, 'RightSpindle'),
    ):
        outline = gears.gear_outline(case['gear_teeth'], p['gearModule'], p['gearPressureAngle'],
                                     p['gearBacklash'], phase_deg=phase)
        center_x = evaluate(x, p)
        shape(name, 'polygon_prism', None, color=piston if name == 'MotorGear' else metal,
              component=component, role='external_involute_spur_gear',
              plane='XZ', offset='driveEndY+8.5', depth='gearWidth', fixed=True,
              points=[[center_x + xx, p['axisZ'] + zz] for xx, zz in outline])
        bore(name+'HubBore', name, [x, 'driveEndY+8.4', 'axisZ'], 2, 'gearWidth+0.2')
    cyl('MotorShaft', [0, 'driveEndY+8', 'axisZ'], 2, 'gearWidth+4',
        component='MotorRotor', role='motor_output_shaft_envelope')
    box('Motor', [-13, 'driveEndY+gearWidth+12', 'axisZ-12'], [26, 28, 24], color=drive,
        role='single_stepper_motor_envelope')
    box('MotorFoot', [-12, 'driveEndY+gearWidth+14', 5], [24, 24, 'axisZ-17'], color=base)
    return source


def assembly_checks(source):
    """Audit the derived drive and the declared seating planes before CAD."""
    p = source['parameter_values']
    drive = source['interfaces']['synchronized_drive']
    joints = {joint['id']: joint for joint in source['joints']}
    bodies = {body['id']: body for body in source['bodies']}
    primitives = {op['body']: op['shape'] for op in source['operations'] if op['action'] == 'create'}
    required_pairs = {
        ('FlangeFrontStop', 'BarrelFlange'), ('BarrelFlange', 'FlangeClampShim'),
        ('FlangeClampShim', 'FlangeRearStop'), ('FrontJaw', 'PlungerButton'),
        ('PlungerButton', 'PlungerPadShim'), ('PlungerPadShim', 'PlungerPressurePad'),
        ('PlungerPressurePad', 'RearJaw'),
    }
    for side in ('Left', 'Right'):
        required_pairs.update({
            ('FrontJaw', 'JawBridge'+side), ('JawBridge'+side, 'RearJaw'),
            ('RearJaw', 'NutFrontShim'+side), ('NutFrontShim'+side, 'LeadNut'+side),
            ('LeadNut'+side, 'NutRearShim'+side), ('NutRearShim'+side, 'NutKeeper'+side),
            ('RearRailSupport'+side, 'RearScrewBearing'+side),
            ('RearScrewBearing'+side, 'RearScrewRetainer'+side),
            ('RearRailSupport'+side, 'RearScrewRetainer'+side),
            ('InnerThrustCollar'+side, 'RearScrewInnerRace'+side),
            ('RearScrewInnerRace'+side, 'OuterThrustCollar'+side),
        })

    def spans_plane(name, plane, motion):
        body = bodies.get(name)
        shape = primitives.get(name)
        if body is None or shape is None:
            return False
        if (body['component'] == 'Carriage') != (motion == 'carriage'):
            return False
        start = evaluate(shape['origin'][1], p)
        length = evaluate(shape['size'][1] if shape['kind'] == 'box' else shape['height'], p)
        return start - 1e-8 <= plane <= start + length + 1e-8

    contacts = drive['axial_contact_pairs']
    pairs = {(row['upstream_body'], row['downstream_body']) for row in contacts}
    bad_pairs = [
        [row['upstream_body'], row['downstream_body']]
        for row in contacts
        if not all(spans_plane(row[key], row['axial_plane_at_rest_mm'], row['motion'])
                   for key in ('upstream_body', 'downstream_body'))
    ]
    teeth = drive['teeth_each']
    expected_couplings = [
        {'driver': MOTOR_JOINT, 'output': name, 'gear_body': side+'Gear',
         'driver_teeth': teeth, 'output_teeth': teeth, 'screw_hand': 'right'}
        for side, name in zip(('Left', 'Right'), SCREW_JOINTS)
    ]
    gear_centres = (0, -p['gearSpacing'], p['gearSpacing'])
    gear_roles = ('MotorRotor', 'LeftSpindle', 'RightSpindle')
    gear_bodies = ('MotorGear', 'LeftGear', 'RightGear')
    gear_passed = (
        drive['couplings'] == expected_couplings
        and drive['screw_hand'] == 'right' and drive['signed_motor_to_screw_ratio'] == drive_ratio(p) == -1
        and drive['output_tooth_phase_deg_xz'] == 180 / teeth
        and math.isclose(p['gearSpacing'], p['gearModule'] * teeth, abs_tol=1e-8)
    )
    for name, body_id, x, component in zip((MOTOR_JOINT, *SCREW_JOINTS), gear_bodies, gear_centres, gear_roles):
        joint = joints.get(name, {})
        body = bodies.get(body_id, {})
        profile = primitives.get(body_id, {})
        expected_outline = gears.gear_outline(teeth, p['gearModule'], p['gearPressureAngle'], p['gearBacklash'],
                                              phase_deg=0 if x == 0 else drive['output_tooth_phase_deg_xz'])
        gear_passed = (
            gear_passed and joint.get('axis') == [0, 1, 0] and joint.get('parent') == 'Frame'
            and joint.get('child') == body.get('component') == component
            and [evaluate(value, p) for value in joint.get('origin', [])] == [x, p['driveEndY'], p['axisZ']]
            and profile.get('points') == [[x + dx, p['axisZ'] + dz] for dx, dz in expected_outline]
        )
    retention_passed = required_pairs <= pairs and len(pairs) == len(contacts) and not bad_pairs
    supports_passed = min(*drive['guide_support_margin_at_limits_mm'],
                          *drive['thread_zone_margin_at_limits_mm']) > 0
    return {
        'passed': gear_passed and retention_passed and supports_passed,
        'drive_topology_passed': gear_passed, 'retention_planes_passed': retention_passed,
        'stroke_support_passed': supports_passed, 'declared_contact_pair_count': len(contacts),
        'missing_required_pairs': [list(pair) for pair in sorted(required_pairs - pairs)],
        'bad_contact_planes': bad_pairs,
        'scope': 'Declared assembly topology and axial spans. Native planar contact is checked separately.',
    }


def joint_values(p, travel_mm):
    """Derive both same-hand screw rotations from one axial command."""
    ratio = drive_ratio(p)
    motor_angle = -360 * travel_mm / (p['screwLead'] * ratio)
    screw_angle = ratio * motor_angle
    return {JOINT: travel_mm, MOTOR_JOINT: motor_angle,
            SCREW_JOINTS[0]: screw_angle, SCREW_JOINTS[1]: screw_angle}


def pose(case, p, name=None):
    fractions = {'rest': 0, 'half': 0.5, 'aspirated': 1}
    return joint_values(p, fractions[name or 'half'] * p['workStroke'])


def samples(case, p):
    result = [
        {'id': name, 'joint_values': joint_values(p, fraction * p['workStroke'])}
        for name, fraction in (('rest', 0), ('quarter', .25), ('half', .5),
                               ('three_quarters', .75), ('aspirated', 1))
    ]
    # Inspect one whole tooth period while returning from the upper stroke limit.
    pitch_travel = p['screwLead'] / case['gear_teeth']
    phase_start = math.floor(p['workStroke'] / (2 * pitch_travel)) * pitch_travel
    result.extend({'id': 'return_mesh_phase_' + str(index),
                   'joint_values': joint_values(p, phase_start + index * pitch_travel / 8)}
                  for index in range(8, -1, -1))
    result.append({'id': 'dispensed', 'joint_values': joint_values(p, 0)})
    return result


def validate_pose(source, values):
    if set(values) != {JOINT, MOTOR_JOINT, *SCREW_JOINTS} or any(
        not finite_number(value) for value in values.values()
    ):
        raise ValueError('Expected a finite SP03 stroke and three gear angles')
    p = source['parameter_values']
    if not 0 <= values[JOINT] <= p['workStroke']:
        raise ValueError('SP03 stroke is outside cartridge working travel')
    expected = joint_values(p, values[JOINT])
    if any(not math.isclose(values[name], expected[name], abs_tol=1e-8, rel_tol=0)
           for name in (MOTOR_JOINT, *SCREW_JOINTS)):
        raise ValueError('SP03 shaft angles must follow the common external gear train')


def displacement(source, component, values):
    return [0, values[JOINT], 0] if component == 'Carriage' else [0, 0, 0]


def gear_mesh(case, p):
    return gears.check_mesh(case['gear_teeth'], p['gearModule'], p['gearPressureAngle'], p['gearBacklash'])


def drive_commands(case, p, values):
    validate_pose({'parameter_values': p}, values)
    return [{'command': 'joint.drive', 'params': {'joint': JOINT, 'value': values[JOINT], 'quiet': True}}]


def native_stroke_expression(case, prefix=''):
    """Keep the shared stroke formula, with explicit volume units for native CAD."""
    volume, area = case['parameters']['sweptStroke']['expression'].split('/', 1)
    return f"{volume} mm^3 / {area.replace('barrelInnerRadius', prefix+'barrelInnerRadius')}"


def solidcraft_commands(case, p):
    commands = portable.solidcraft_commands(case, p, provider=sys.modules[__name__])
    for row in commands:
        if row['command'] == 'parameters.add' and row['params']['name'] == 'sweptStroke':
            row['params']['expression'] = native_stroke_expression(case)
    return commands
