"""Build and inspect the IINTS-derived laboratory pipette in FreeCAD."""

import argparse
import math
from pathlib import Path

import FreeCAD as App
import Part

import build_tube_carrier_freecad as native
from build_iints_pipette import MOTOR, SCREWS, STROKE
from build_tube_carrier import write
import iints_pipette as model


def check_axial_passage(doc, geometry):
    """Check that the modeled centreline reaches the working face of the piston."""
    bounds = {body['body']: body['bbox'] for body in geometry}
    outlet = bounds['Outlet']
    barrel = bounds['Barrel']
    seal = bounds['PlungerSeal']
    x, z = [(outlet['min'][axis]+outlet['max'][axis])/2 for axis in (0, 2)]
    alignment_error = max(
        abs((part['min'][axis]+part['max'][axis])/2-expected)
        for part in (barrel, seal)
        for axis, expected in ((0, x), (2, z))
    )
    start = [x, outlet['min'][1]+1e-4, z]
    end = [x, seal['min'][1]-1e-4, z]
    if start[1] >= end[1]:
        raise ValueError('Outlet must precede the plunger on the working axis')
    line = Part.makeLine(App.Vector(*start), App.Vector(*end))
    blockers = {}
    for obj in native.objects(doc):
        length = native.motion.world_shape(obj).common(line).Length
        if length > 1e-7:
            blockers[obj.SourceBody] = length
    return {'passed': alignment_error < 1e-7 and not blockers,
            'start_mm': start, 'end_mm': end, 'alignment_error_mm': alignment_error,
            'blocked_lengths_mm': blockers,
            'scope': 'Modeled axial line through the outlet, adapter and syringe cavity'}


def valid_geometry(source, bodies):
    expected = {body['id'] for body in source['bodies']}
    return (len(bodies) == len(expected) and {body['body'] for body in bodies} == expected
            and all(body['valid'] and body['solid_count'] == 1
                    and math.isfinite(body['volume_mm3']) and body['volume_mm3'] > 0
                    for body in bodies))


def bind_drive(doc):
    """Leave one native input and couple each shaft to its signed rotation."""
    controller = doc.Controller
    stroke = f'max(0 mm; min(ModelParameters.workStroke; Controller.{STROKE}))'
    ratio = 'ModelParameters.motorPitchRadius / ModelParameters.screwPitchRadius'
    controller.setExpression(MOTOR, f'({stroke}) / ModelParameters.screwLead * 360 deg / ({ratio})')
    for name in SCREWS:
        controller.setExpression(name, f'-Controller.{MOTOR} * ({ratio})')
    for name in (MOTOR, *SCREWS):
        controller.setEditorMode(name, 1)
        # The portable adapter's default clamping is only for nonnegative
        # joints. The dependent angles here are bounded by the slider input.
        motion_object = doc.getObject(name+'_Motion')
        motion_object.setExpression('Placement.Rotation.Angle', f'Controller.{name}')
    doc.recompute()


def set_stroke(doc, source, values):
    model.validate_pose(source, values)
    setattr(doc.Controller, STROKE, values[STROKE])
    doc.recompute()


def check_joint_motion(doc, source, p, values):
    """Check native coordinate values and an off-axis placement witness."""
    named = set(dict(doc.Controller.ExpressionEngine))
    expressions_passed = STROKE not in named and {MOTOR, *SCREWS} <= named
    zero = model.joint_values(p, 0)
    checks = []
    for joint in source['joints']:
        name, component = joint['id'], joint['child']
        pivot = [model.evaluate(coord, p) for coord in joint['origin']]
        end = [coord+offset for coord, offset in zip(pivot, joint['reference_x'])]
        actual = getattr(doc.Controller, name).Value
        placement = doc.getObject(component).getGlobalPlacement()
        errors = [
            math.dist(tuple(placement.multVec(App.Vector(*point))),
                      model.pose_change_point(source, component, point, p, zero, values))
            for point in (pivot, end)
        ]
        value_error = abs(actual-values[name])
        position_error = max(errors)
        checks.append({'joint': name, 'native_value': actual, 'expected_value': values[name],
                       'unit': 'deg' if joint['type'] == 'revolute' else 'mm',
                       'value_error': value_error, 'maximum_witness_error_mm': position_error,
                       'passed': value_error < 1e-7 and position_error < 1e-7})
    return {'passed': expressions_passed and all(row['passed'] for row in checks),
            'dependent_expressions_present': expressions_passed, 'joints': checks}


def axial_faces(shape, plane_y, direction):
    """Find an outward axial seating face, which may be inside a stepped bore."""
    for face in shape.Faces:
        bounds = face.BoundBox
        if (not isinstance(face.Surface, Part.Plane)
                or max(abs(bounds.YMin-plane_y), abs(bounds.YMax-plane_y)) > 1e-7):
            continue
        umin, umax, vmin, vmax = face.ParameterRange
        normal = face.normalAt((umin+umax)/2, (vmin+vmax)/2)
        if direction * normal.y > 1-1e-9:
            yield face


def check_axial_contacts(doc, source, values):
    """Intersect declared opposing native faces to verify nominal seating area."""
    contract = source['interfaces']['synchronized_drive']['axial_contact_pairs']
    names = {pair[key] for pair in contract for key in ('upstream_body', 'downstream_body')}
    shapes = {obj.SourceBody: native.motion.world_shape(obj) for obj in native.objects(doc)
              if obj.SourceBody in names}
    checks = []
    for pair in contract:
        upstream = shapes[pair['upstream_body']]
        downstream = shapes[pair['downstream_body']]
        plane_y = pair['axial_plane_at_rest_mm']
        if pair['motion'] == 'carriage':
            plane_y += values[STROKE]
        ends = list(axial_faces(upstream, plane_y, 1))
        starts = list(axial_faces(downstream, plane_y, -1))
        area = sum(left.common(right).Area for left in ends for right in starts)
        checks.append({**pair, 'plane_y_mm': plane_y, 'positive_y_face_count': len(ends),
                       'negative_y_face_count': len(starts), 'contact_area_mm2': area,
                       'passed': area > 1e-7})
    return {'passed': bool(checks) and all(check['passed'] for check in checks),
            'contacts': checks,
            'scope': 'Opposed axial seating faces at the evaluated pose; nominal geometry only'}


def check_cartridge_service(doc, source):
    """Bound a vertical service lift by swept outer cylinders of the cartridge."""
    service = source['interfaces']['synchronized_drive']['cartridge_service']
    cartridge = set(service['cartridge_body_ids'])
    removable = set(service['removed_body_ids'])
    if service['lift_axis'] != [0, 0, 1] or cartridge & removable or not cartridge or not removable:
        raise ValueError('Expected a straight upward cartridge service path with named holders removed')
    shapes = {obj.SourceBody: native.motion.world_shape(obj) for obj in native.objects(doc)}
    if (cartridge | removable) - shapes.keys():
        raise ValueError('Cartridge service refers to missing native bodies')
    profiles = {op['body']: op['shape'] for op in source['operations'] if op['action'] == 'create'}
    obstacles = {name: shape for name, shape in shapes.items()
                 if name not in cartridge and name not in removable}
    lift = max(shape.BoundBox.ZMax for shape in obstacles.values()) - min(
        shapes[name].BoundBox.ZMin for name in cartridge) + 1
    hits = []
    candidates = 0
    for name in service['cartridge_body_ids']:
        if profiles[name]['kind'] != 'cylinder' or profiles[name]['axis'] != [0, 1, 0]:
            raise ValueError('Cartridge sweep requires axial cylindrical bodies: '+name)
        bounds = shapes[name].BoundBox
        if abs(bounds.XLength-bounds.ZLength) > 1e-7:
            raise ValueError('Expected cylindrical native cartridge bounds: '+name)
        radius = bounds.XLength/2
        x, y, z = bounds.Center.x, bounds.YMin, bounds.Center.z
        cylinder = Part.makeCylinder(radius, bounds.YLength, App.Vector(x, y, z), App.Vector(0, 1, 0))
        raised = cylinder.copy()
        raised.translate(App.Vector(0, 0, lift))
        bridge = Part.makeBox(2*radius, bounds.YLength, lift, App.Vector(x-radius, y, z))
        swept = cylinder.fuse([raised, bridge]).removeSplitter()
        if not swept.isValid() or len(swept.Solids) != 1:
            raise ValueError('Invalid native service sweep: '+name)
        for obstacle, shape in obstacles.items():
            if not swept.BoundBox.intersect(shape.BoundBox):
                continue
            candidates += 1
            overlap = swept.common(shape).Volume
            if overlap > 1e-5:
                hits.append({'cartridge_body': name, 'obstacle_body': obstacle,
                             'interference_mm3': overlap})
    return {**service, 'passed': not hits, 'lift_mm': lift, 'candidate_pairs_checked': candidates,
            'interferences': hits, 'installed_holder_extraction_verified': False,
            'scope': 'Continuous conservative outer-volume sweep in the released service pose'}


def build(variant, output, report_path, compare_step=None):
    case = model.case_spec(model.load(), variant)
    parameters = model.parameters(case)
    source = model.expanded(case, parameters)
    baseline_values = model.pose(case, parameters)
    native.model = model
    # The portable adapter uses a linear length compiler. Attach the dimensioned
    # volume/area formula to the native parameter once its inputs exist.
    native_parameters = {**case['parameters'], 'sweptStroke': {
        **case['parameters']['sweptStroke'], 'expression': parameters['sweptStroke']}}
    doc = native.build({**case, 'parameters': native_parameters}, parameters, output)
    expression = model.native_stroke_expression(case, 'ModelParameters.')
    doc.ModelParameters.setExpression('sweptStroke', expression)
    bind_drive(doc)
    native_stroke = doc.ModelParameters.sweptStroke.Value
    parametric_stroke_passed = math.isclose(native_stroke, parameters['sweptStroke'], abs_tol=1e-8)
    baseline = native.measurements(doc)
    originals = {body['body']: body for body in baseline}
    fixed_front = min(body['bbox']['min'][1] for body in baseline
                      if body['component'] == 'Frame' and body['body'] != 'Outlet')
    outlet = originals['Outlet']['bbox']
    exposure = {'passed': outlet['max'][1] <= fixed_front+1e-7,
                'outlet_length_mm': outlet['max'][1]-outlet['min'][1],
                'axial_exposure_to_frame_mm': fixed_front-outlet['min'][1]}
    exact = native.step_check(doc, compare_step) if compare_step is not None else None
    default_joints = check_joint_motion(doc, source, parameters, baseline_values)
    contacts = [{'pose': 'default', **check_axial_contacts(doc, source, baseline_values)}]
    service = source['interfaces']['synchronized_drive']['cartridge_service']
    set_stroke(doc, source, model.pose(case, parameters, service['pose']))
    access = check_cartridge_service(doc, source)
    comparisons = {}
    samples = []
    cache = {}
    for sample in model.samples(case, parameters):
        values = sample['joint_values']
        set_stroke(doc, source, values)
        geometry = native.measurements(doc)
        position_errors = []
        for body in geometry:
            component = body['component']
            reference = originals[body['body']]['world_center_of_mass_mm']
            expected = model.pose_change_point(source, component, reference, parameters,
                                               baseline_values, values)
            position_errors.append(math.dist(expected, body['world_center_of_mass_mm']))
        maximum_error = max(position_errors)
        joints = check_joint_motion(doc, source, parameters, values)
        interference = native.interference(doc, cache)
        passage = check_axial_passage(doc, geometry)
        if sample['id'] in ('rest', 'aspirated'):
            contacts.append({'pose': sample['id'], **check_axial_contacts(doc, source, values)})
        passed = (valid_geometry(source, geometry) and maximum_error < 1e-7
                  and interference['passed'] and not interference['within_rigid_components']
                  and passage['passed'] and joints['passed'])
        samples.append({**sample, 'passed': passed, 'maximum_pose_error_mm': maximum_error,
                        'interference': interference, 'axial_passage': passage,
                        'joint_motion': joints})
        comparisons[sample['id']] = geometry

    set_stroke(doc, source, baseline_values)
    doc.save()
    App.closeDocument(doc.Name)
    reopened = App.openDocument(str(output))
    reopened.recompute()
    reopened_geometry = native.measurements(reopened)
    reopen_ok = valid_geometry(source, reopened_geometry) and all(
        math.dist(body['world_center_of_mass_mm'],
                  originals[body['body']]['world_center_of_mass_mm']) < 1e-7
        and math.isclose(body['volume_mm3'], originals[body['body']]['volume_mm3'],
                         rel_tol=1e-10)
        for body in reopened_geometry
    )
    reopened_joints = check_joint_motion(reopened, source, parameters, baseline_values)
    # Drive a non-symmetric angle after reopen, using only the public slider.
    reopen_values = model.joint_values(parameters, parameters['screwLead']/7)
    set_stroke(reopened, source, reopen_values)
    reopened_motion = check_joint_motion(reopened, source, parameters, reopen_values)
    App.closeDocument(reopened.Name)
    reopen_ok = reopen_ok and reopened_joints['passed'] and reopened_motion['passed']
    report = {
        'passed': (valid_geometry(source, baseline) and reopen_ok and parametric_stroke_passed
                   and exposure['passed'] and default_joints['passed']
                   and access['passed'] and all(row['passed'] for row in contacts)
                   and all(sample['passed'] for sample in samples)
                   and (exact is None or all(row['passed'] for row in exact))),
        'variant': variant,
        'source_sha256': model.digest(model.SOURCE),
        'geometry': baseline,
        'sample_geometry': comparisons,
        'samples': samples,
        'default_joints': default_joints,
        'nominal_axial_seating': contacts,
        'cartridge_service': access,
        'outlet_exposure': exposure,
        'nominal_stroke': {'passed': parametric_stroke_passed, 'expression': expression,
                           'native_mm': native_stroke, 'expected_mm': parameters['sweptStroke']},
        'reopened': {'passed': reopen_ok, 'default_joints': reopened_joints,
                     'driven_joints': reopened_motion},
        'solidcraft_step_xor': exact,
        'freecad_version': App.Version(),
        'scope': 'Native solids, coupled poses, nominal axial seating and released cartridge access',
    }
    write(report_path, report)
    if not report['passed']:
        raise ValueError('FreeCAD pipette validation failed: '+str(report_path))
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('variant')
    parser.add_argument('output', type=Path)
    parser.add_argument('report', type=Path)
    parser.add_argument('--compare-step', type=Path)
    args = parser.parse_args()
    build(args.variant, args.output, args.report, args.compare_step)


if __name__ == '__main__':
    main()
