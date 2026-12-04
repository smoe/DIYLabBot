"""Build and inspect the IINTS-derived laboratory pipette in FreeCAD."""

import argparse
import math
from pathlib import Path

import FreeCAD as App
import Part

import build_tube_carrier_freecad as native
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
    doc.recompute()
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
    comparisons = {}
    samples = []
    cache = {}
    for sample in model.samples(case, parameters):
        values = sample['values_mm']
        native.set_pose(doc, source, values)
        geometry = native.measurements(doc)
        position_errors = []
        for body in geometry:
            component = body['component']
            before = model.displacement(source, component, baseline_values)
            after = model.displacement(source, component, values)
            expected = [center + new - old for center, new, old in zip(
                originals[body['body']]['world_center_of_mass_mm'], after, before)]
            position_errors.append(math.dist(expected, body['world_center_of_mass_mm']))
        maximum_error = max(position_errors)
        interference = native.interference(doc, cache)
        passage = check_axial_passage(doc, geometry)
        passed = (valid_geometry(source, geometry) and maximum_error < 1e-7
                  and interference['passed'] and not interference['within_rigid_components']
                  and passage['passed'])
        samples.append({**sample, 'passed': passed, 'maximum_pose_error_mm': maximum_error,
                        'interference': interference, 'axial_passage': passage})
        comparisons[sample['id']] = geometry

    native.set_pose(doc, source, baseline_values)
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
    App.closeDocument(reopened.Name)
    report = {
        'passed': (valid_geometry(source, baseline) and reopen_ok and parametric_stroke_passed
                   and exposure['passed']
                   and all(sample['passed'] for sample in samples)
                   and (exact is None or all(row['passed'] for row in exact))),
        'variant': variant,
        'source_sha256': model.digest(model.SOURCE),
        'geometry': baseline,
        'sample_geometry': comparisons,
        'samples': samples,
        'outlet_exposure': exposure,
        'nominal_stroke': {'passed': parametric_stroke_passed, 'expression': expression,
                           'native_mm': native_stroke, 'expected_mm': parameters['sweptStroke']},
        'reopened': {'passed': reopen_ok},
        'solidcraft_step_xor': exact,
        'freecad_version': App.Version(),
        'scope': 'Independently built native solids, axial passage and discrete slider poses',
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
