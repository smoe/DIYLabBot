"""Shared geometry and ideal displacement for the SP03 laboratory pipette."""
import copy
import json
import math
from pathlib import Path
import sys

import robot_spec
import tube_carrier_model as portable

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'model/iints-pipette.shared.json'
SCHEMA = ROOT / 'model/iints-pipette.schema.json'
digest = robot_spec.digest
evaluate = robot_spec.evaluate
VARIANTS = {'insulin_syringe', 'iints_reservoir'}
JOINT = 'PlungerTravel'
seal_length_mm = 3


def finite_number(value):
    return type(value) in (float, int) and math.isfinite(value)


def load(path=SOURCE):
    spec = json.loads(Path(path).read_text(encoding='utf-8'))
    if (spec['format'] != 'solidcraftbot.iints-pipette/1' or spec['id'] != 'SP03'
            or spec['recipe'] != 'bidirectional_syringe_drive/1'
            or spec['units'] != {'length': 'mm', 'volume': 'uL'}
            or set(spec['variants']) != VARIANTS):
        raise ValueError('Unsupported SP03 source or variant contract')
    if spec['qualification'] != {
        'component_fit_verified': False,
        'dosing_verified': False,
        'hardware_control_implemented': False,
    } or any(type(value) is not bool for value in spec['qualification'].values()):
        raise ValueError('SP03 qualification must remain open')
    if type(spec['drive']['full_steps_per_revolution']) is not int or spec['drive']['full_steps_per_revolution'] < 1:
        raise ValueError('Expected a positive full-step count per revolution')
    for variant in spec['variants']:
        parameters(case_spec(spec, variant))
    return spec


def case_spec(spec, variant):
    """Derive either cartridge in the same mechanism coordinate frame."""
    if variant not in spec['variants']:
        raise ValueError('Unknown SP03 cartridge: ' + str(variant))
    row = spec['variants'][variant]
    drive = spec['drive']
    capacity = row['nominal_capacity_ul']
    if not finite_number(capacity) or capacity <= 0:
        raise ValueError('Expected a positive nominal capacity in uL')

    def dimension(expression, bounds, description):
        return {'expression': expression, 'unit': 'mm', 'range': bounds, 'description': description}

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
        'driveEndY': dimension('buttonY+driveTravel+21', [116, 166], 'Motor and rear rail support interface'),
    }
    return {
        'id': spec['id'], 'status': spec['status'], 'variant': variant,
        'nominal_capacity_ul': capacity, 'full_steps_per_revolution': drive['full_steps_per_revolution'],
        'outlet_kind': row['outlet']['kind'], 'parameters': values,
    }


def parameters(case):
    for name, row in case['parameters'].items():
        if isinstance(row['expression'], str) and name not in {
            'barrelOuterRadius', 'sweptStroke', 'workStroke', 'barrelLength', 'driveEndY'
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
    return p


def swept_area(p):
    return math.pi * p['barrelInnerRadius'] ** 2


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
    return {
        'variant': case['variant'],
        'nominal_capacity_ul': case['nominal_capacity_ul'],
        'usable_geometric_displacement_ul': area * p['workStroke'],
        'full_step_geometric_displacement_ul': area * p['screwLead'] / case['full_steps_per_revolution'],
        'nominal_stroke_mm': p['sweptStroke'],
        'working_stroke_mm': p['workStroke'],
        'outlet': {'kind': case['outlet_kind'], 'point_mm': [0, -3-p['outletLength'], p['axisZ']],
                   'outward_axis': [0, -1, 0]},
        'verified_minimum_transfer_ul': None,
        'delivered_liquid_verified': False,
    }


def expanded(case, p):
    """Build the same axial drive, syringe retention and piston capture in both variants."""
    source = {
        'id': case['id'], 'status': case['status'],
        'components': [{'id': 'Frame', 'grounded': True}, {'id': 'Carriage', 'grounded': False}],
        'bodies': [], 'operations': [],
        'joints': [{'id': JOINT, 'type': 'slider', 'parent': 'Frame', 'child': 'Carriage',
                    'axis': [0, 1, 0], 'origin': [0, 'buttonY', 'axisZ'], 'reference_x': [1, 0, 0],
                    'limit_parameter': 'workStroke', 'limits_mm': [0, p['workStroke']]}],
        'interfaces': interfaces(case, p),
    }
    metal, base, drive, piston = '#a8b7bf', '#253e50', '#356980', '#eb9b49'

    def shape(name, kind, origin, color=metal, component='Frame', role='mechanical_envelope',
              opacity=1, **dimensions):
        source['bodies'].append({'id': name, 'component': component, 'role': role,
                                 'appearance': {'color': color, 'opacity': opacity}})
        source['operations'].append({'id': name, 'body': name, 'action': 'create',
                                     'shape': {'kind': kind, 'origin': origin, **dimensions}})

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

    box('BasePlate', [-29, 0, 0], [58, 'driveEndY+35', 5], color=base)
    ring('Barrel', [0, 0, 'axisZ'], 'barrelOuterRadius', 'barrelInnerRadius', 'barrelLength',
         color='#b6dce5', opacity=0.38, role='syringe_barrel')
    ring('Nose', [0, -3, 'axisZ'], 'barrelOuterRadius', 'outletBoreRadius', 3,
         role='wetted_outlet_transition')
    ring('Outlet', [0, '-3-outletLength', 'axisZ'], 'outletRadius', 'outletBoreRadius', 'outletLength',
         role=case['outlet_kind'])
    ring('BarrelFlange', [0, 'barrelLength-3', 'axisZ'], 'barrelOuterRadius+2.5',
         'barrelOuterRadius', 3, role='fixed_syringe_flange')
    # The rear flange sits between two fixed faces. The piston can pass through
    # their apertures, but the flange cannot slide out in either axial direction.
    for name, y in (('FrontSyringeSeat', 3), ('FlangeFrontStop', 'barrelLength-6.2'),
                    ('FlangeRearStop', 'barrelLength+0.2')):
        box(name, [-12, y, 5], [24, 3, 'axisZ+barrelOuterRadius-2'], color=base,
            role='syringe_retention')
        bore(name + 'Opening', name, [0, f'({y})-0.1', 'axisZ'], 'barrelOuterRadius+0.2', 3.2)

    cyl('PlungerSeal', [0, 'endReserve', 'axisZ'], 'barrelInnerRadius-0.04', seal_length_mm,
        color=piston, component='Carriage', role='illustrative_piston_seal')
    cyl('PlungerRod', [0, f'endReserve+{seal_length_mm}', 'axisZ'], 1.15,
        f'buttonY-endReserve-{seal_length_mm}', component='Carriage')
    cyl('PlungerButton', [0, 'buttonY', 'axisZ'], 6, 3, color=piston, component='Carriage')

    box('FrontJaw', [-12, 'buttonY-3.1', 'axisZ-8'], [24, 3, 16], color=drive,
        component='Carriage', role='pulls_plunger_during_aspiration')
    cut('FrontJawRodSlot', 'FrontJaw', 'box', [-12.1, 'buttonY-3.2', 'axisZ-1.6'], size=[13.7, 3.2, 3.2])
    box('RearJaw', [-23, 'buttonY+3.1', 'axisZ-8'], [46, 3, 35], color=drive,
        component='Carriage', role='pushes_plunger_during_dispense')
    box('JawBridge', [9, 'buttonY-0.1', 'axisZ-6'], [3, 3.2, 12], color=drive, component='Carriage')

    for suffix, x in (('Left', -17), ('Right', 17)):
        cyl('GuideRail' + suffix, [x, 'buttonY-14', 'axisZ+9'], 2, 'driveTravel+35',
            role='carriage_linear_guide')
        bore('RearJawGuide' + suffix, 'RearJaw', [x, 'buttonY+3', 'axisZ+9'], 2.2, 3.2)
        for end, y in (('Front', 'buttonY-17'), ('Rear', 'driveEndY')):
            box(end + 'RailSupport' + suffix, [x-4, y, 5], [8, 3, 'axisZ+8'], color=base)

    cyl('Spindle', [0, 'buttonY-7', 'axisZ+21'], 2, 'driveTravel+28', role='lead_screw_envelope')
    bore('RearJawSpindle', 'RearJaw', [0, 'buttonY+3', 'axisZ+21'], 2.2, 3.2)
    ring('LeadNut', [0, 'buttonY+6.1', 'axisZ+21'], 4.5, 2.15, 7,
         color=piston, component='Carriage', role='unresolved_thread_interface')
    box('Motor', [-13, 'driveEndY', 'axisZ+9'], [26, 28, 24], color=drive,
        role='stepper_motor_envelope')
    box('MotorFoot', [-12, 'driveEndY+5', 5], [24, 18, 'axisZ+4'], color=base)
    return source


def pose(case, p, name=None):
    fractions = {'rest': 0, 'half': 0.5, 'aspirated': 1}
    return {JOINT: fractions[name or 'half'] * p['workStroke']}


def samples(case, p):
    return [
        {'id': name, 'values_mm': {JOINT: fraction * p['workStroke']}}
        for name, fraction in (('rest', 0), ('quarter', .25), ('half', .5),
                               ('three_quarters', .75), ('aspirated', 1))
    ]


def validate_pose(source, values):
    if any(not finite_number(value) for value in values.values()):
        raise ValueError('SP03 slider positions must be finite numbers in mm')
    portable.validate_pose(source, values)


displacement = portable.displacement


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
