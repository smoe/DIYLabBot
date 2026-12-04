"""Generate and validate the two IINTS-derived laboratory pipette variants."""

import argparse
import json
import math
from pathlib import Path
import subprocess
import sys

from build_extraction_kit_station import check_solidcraft_interference
from build_instrument_concepts import freecad_environment
from build_tube_carrier import compare, write
import iints_pipette as model
import tool_paths


VARIANTS = ('insulin_syringe', 'iints_reservoir')
STROKE = 'PlungerTravel'
MOTOR = 'MotorRotation'
SCREWS = ('LeftScrewRotation', 'RightScrewRotation')


def read(path):
    return Path(path).read_text(encoding='utf-8')


def relative(path):
    return Path(path).resolve().relative_to(model.ROOT.resolve()).as_posix()


def source_pins():
    paths = [model.SOURCE, model.SCHEMA, Path(__file__)]
    paths += [model.ROOT/'scripts'/name for name in (
        'iints_pipette.py', 'iints_pipette_gears.py', 'build_iints_pipette_freecad.py', 'tool_paths.py',
        'build_tube_carrier.py', 'build_tube_carrier_freecad.py', 'tube_carrier_model.py',
        'build_neutral_freecad.py', 'build_instrument_concepts.py',
        'build_extraction_kit_station.py', 'robot_spec.py', 'robot_cameras.py', 'tube_cam_model.py',
        'freecad/solidcraftbot_freecad.py', 'freecad/persist_station_view.py',
        'freecad/persist_view.py')]
    return {relative(path): model.digest(path) for path in paths}


def drive(values):
    return [{'command': 'joint.drive', 'params': {'joint': STROKE, 'value': values[STROKE],
                                                 'quiet': True}},
            {'command': 'joint.solve', 'params': {}}]


def solidcraft_assembly_commands(case, p, source):
    """Set signed limits and couple the three rotations before moving the slider."""
    joints = {joint['id']: joint for joint in source['joints']}
    commands = model.solidcraft_commands(case, p)
    for row in commands:
        if row['command'] == 'joint.create':
            joint = joints[row['params']['name']]
            if joint['type'] == 'revolute':
                row['params']['limits'] = [joint['limits_deg']]
        if row['command'] == 'joint.drive' and row['params']['joint'] != STROKE:
            raise ValueError('Only the SP03 slider may be directly driven')
    start = next(index for index, row in enumerate(commands)
                 if row['command'] in ('joint.drive', 'joint.solve'))
    commands[start:start] = [
        {'command': 'joint.motion_link', 'params': {
            'a': STROKE, 'b': MOTOR, 'ratio': -360/(p['screwLead']*model.drive_ratio(p))}},
        *[{'command': 'joint.gear', 'params': {
            'a': MOTOR, 'b': screw, 'ra': p['motorPitchRadius'], 'rb': p['screwPitchRadius']}}
          for screw in SCREWS],
    ]
    return commands


def solidcraft_body_motion(source, p, geometry, baseline, baseline_values, values):
    """Check volume and centroid without predicting rotated bounding boxes."""
    components = {body['id']: body['component'] for body in source['bodies']}
    reference = {body['name']: body for body in baseline['bodies']}
    actual = geometry['bodies']
    if len(actual) != len(reference) or {body['name'] for body in actual} != set(reference):
        raise ValueError('SolidCraft pose has missing or duplicate bodies')
    checks = []
    for body in actual:
        name = body['name']
        previous = reference[name]
        expected = model.pose_change_point(source, components[name], previous['center_of_mass'],
                                           p, baseline_values, values)
        position_error = math.dist(expected, body['center_of_mass'])
        volume_error = abs(body['volume_mm3']/previous['volume_mm3']-1)
        checks.append({'body': name, 'com_error_mm': position_error,
                       'relative_volume_error': volume_error,
                       'passed': body['closed'] and position_error < 0.01 and volume_error < 0.001})
    return checks


def solidcraft_joint_motion(source, p, values, drive_result, solve_result, inspected):
    """Compare unwrapped values and actual world joint frames from the native solve."""
    joints = {joint['id']: joint for joint in source['joints']}
    observations = {row['name']: row for row in inspected['joints']}
    if set(observations) != set(joints) or len(inspected['joints']) != len(joints):
        raise ValueError('SolidCraft joint inspection does not cover every SP03 joint')
    zero = model.joint_values(p, 0)
    checks = []
    for name, joint in joints.items():
        row = observations[name]
        if len(row['values']) != 1 or not row['a']['resolves'] or not row['b']['resolves']:
            raise ValueError('Missing SolidCraft coordinate or origin for '+name)
        angular = joint['type'] == 'revolute'
        unit = 'deg' if angular else 'mm'
        limits = joint['limits_deg' if angular else 'limits_mm']
        value = row['values'][0]
        a = row['a']['frame']
        b = row['b']['frame']
        pivot = a['origin']
        origin = model.pose_change_point(source, joint['child'], pivot, p, zero, values)
        end = model.pose_change_point(
            source, joint['child'], [coord+offset for coord, offset in zip(pivot, a['x'])], p,
            zero, values)
        expected_x = [coord-base for coord, base in zip(end, origin)]
        position_error = math.dist(origin, b['origin'])
        direction_error = math.dist(expected_x, b['x'])
        axis_error = math.dist(a['z'], b['z'])
        value_error = abs(value['value']-values[name])
        passed = (value['unit'] == unit
                  and math.dist(value['limits'], limits) < 1e-7
                  and max(value_error, position_error, direction_error, axis_error) < 1e-7
                  and not row['errors'] and not row['conflicts'])
        checks.append({'joint': name, 'unit': unit, 'native_value': value['value'],
                       'expected_value': values[name], 'value_error': value_error,
                       'origin_error_mm': position_error, 'x_axis_error': direction_error,
                       'z_axis_error': axis_error,
                       'links': row['links'], 'passed': passed})
    passed = (not drive_result.get('held') and not drive_result.get('stopped_by_loop')
              and not solve_result['errors'] and not solve_result['conflicts']
              and all(row['passed'] for row in checks))
    return {'passed': passed, 'joints': checks}


def build_solidcraft(args, case, p, source, paths, render_path=None):
    """Build directly from the shared recipe and examine its saved coupled drive."""
    commands_path = paths['solidcraft_commands']
    native_path = paths['solidcraft']
    raw_path = paths['solidcraft_measurements']
    write(commands_path, {'source_sha256': model.digest(model.SOURCE),
                          'commands': solidcraft_assembly_commands(case, p, source)})
    subprocess.run([args.solidcraft_cli, 'run', str(commands_path), '--save', str(native_path),
                    '--out', str(paths['step']), '--json-out', str(raw_path), '--quiet'],
                   check=True, cwd=model.ROOT)
    baseline = json.loads(read(raw_path))
    bodies = [body['id'] for body in source['bodies']]
    geometries = baseline['bodies']
    if (len(geometries) != len(bodies) or {body['name'] for body in geometries} != set(bodies)
            or not all(body['closed'] and math.isfinite(body['volume_mm3'])
                       and body['volume_mm3'] > 0 for body in geometries)):
        raise ValueError('SolidCraft model has missing or invalid native bodies')

    def evaluate(commands, name, *, results=False):
        script = raw_path.with_name(raw_path.stem+'.'+name+'.commands.json')
        report = script.with_name(raw_path.stem+'.'+name+'.json')
        write(script, {'commands': commands})
        command = [args.solidcraft_cli, 'run', str(script), '--in', str(native_path),
                   '--json-out', str(report), '--quiet']
        if results:
            command.append('--results')
        subprocess.run(command, check=True, cwd=model.ROOT, stdout=subprocess.DEVNULL)
        paths['solidcraft_'+name+'_commands'] = script
        paths['solidcraft_'+name] = report
        return json.loads(read(report))

    baseline_values = model.pose(case, p)
    samples = model.samples(case, p)
    interference_command = {'command': 'inspect.interference', 'params': {'bodies': bodies}}
    joint_command = {'command': 'joint.inspect', 'params': {}}
    probe_commands = [command for sample in samples
                      for command in drive(sample['joint_values'])+[joint_command, interference_command]]
    raw_results = evaluate(probe_commands, 'interference', results=True)
    if not isinstance(raw_results, list) or len(raw_results) != len(probe_commands):
        raise ValueError('Every SolidCraft sample needs a native solve and interference result')
    sample_geometry, sample_checks = {}, []
    for sample, driven, solved, joints, collisions in zip(
            samples, raw_results[0::4], raw_results[1::4], raw_results[2::4], raw_results[3::4]):
        name, values = sample['id'], sample['joint_values']
        geometry = evaluate(drive(values), name)
        motion = solidcraft_body_motion(source, p, geometry, baseline, baseline_values, values)
        joint_check = solidcraft_joint_motion(source, p, values, driven, solved, joints)
        interference = check_solidcraft_interference([collisions], len(bodies))
        sample_geometry[name] = geometry
        sample_checks.append({**sample, 'passed': interference['passed'] and joint_check['passed']
                              and all(row['passed'] for row in motion),
                              'body_motion': motion, 'joint_motion': joint_check,
                              'interference': interference})

    if render_path is not None:
        script = render_path.with_suffix('.commands.json')
        write(script, {'commands': drive(baseline_values)})
        subprocess.run([args.solidcraft_cli, 'snapshot', str(script), '--in', str(native_path),
                        '--out', str(render_path), '--width', '1400', '--height', '950',
                        '--view', 'iso', '--quality', 'fine', '--no-grid', '--no-axes'],
                       check=True, cwd=model.ROOT)
        paths.update(render=render_path, render_commands=script)
    return {'passed': all(row['passed'] for row in sample_checks), 'geometry': baseline,
            'samples': sample_checks, 'sample_geometry': sample_geometry}


def build_variant(args, spec, variant, cad, out, renders, persist):
    case = model.case_spec(spec, variant)
    p = model.parameters(case)
    source = model.expanded(case, p)
    assembly = model.assembly_checks(source)
    if not assembly['passed']:
        raise ValueError('Declared assembly geometry fails its source checks')
    mesh = model.gear_mesh(case, p)
    if not mesh['passed']:
        raise ValueError('Declared gear profiles do not clear throughout a tooth period')
    paths = {}
    solidcraft = freecad = presentation = None
    cross = []
    if args.backend in ('both', 'solidcraft'):
        paths.update(solidcraft=cad/(variant+'.sc'), step=out/(variant+'.step'),
                     solidcraft_commands=out/(variant+'.commands.json'),
                     solidcraft_measurements=out/(variant+'.solidcraft.json'))
        render_path = renders/(variant+'.png') if renders is not None else None
        solidcraft = build_solidcraft(args, case, p, source, paths, render_path)
    if args.backend in ('both', 'freecad'):
        paths.update(freecad=cad/(variant+'.FCStd'), freecad_validation=out/(variant+'.freecad.json'))
        command = [args.freecad_python, str(model.ROOT/'scripts/build_iints_pipette_freecad.py'),
                   variant, str(paths['freecad']), str(paths['freecad_validation'])]
        if solidcraft is not None:
            command += ['--compare-step', str(paths['step'])]
        subprocess.run(command, check=True, cwd=model.ROOT,
                       env=freecad_environment(args.freecad_python))
        freecad = json.loads(read(paths['freecad_validation']))
        presentation = persist(paths['freecad'], source, freecad['geometry'])
    if solidcraft is not None and freecad is not None:
        cross = [{'id': 'default', 'bodies': compare(solidcraft['geometry'], freecad['geometry'])}]
        for sample in model.samples(case, p):
            name = sample['id']
            cross.append({'id': name, 'bodies': compare(solidcraft['sample_geometry'][name],
                                                       freecad['sample_geometry'][name])})
    return {
        'id': variant,
        'passed': all(check['passed'] for check in (solidcraft, freecad, presentation)
                      if check is not None)
                  and all(body['passed'] for pose in cross for body in pose['bodies']),
        'parameters': p,
        'interfaces': source['interfaces'],
        'nominal_assembly': assembly,
        'nominal_gear_mesh': mesh,
        'freecad_axial_seating': freecad['nominal_axial_seating'] if freecad else None,
        'freecad_cartridge_service': freecad['cartridge_service'] if freecad else None,
        'body_count': len(source['bodies']),
        'freecad_presentation': presentation,
        'freecad_pose_count': len(freecad['samples']) if freecad else None,
        'solidcraft_samples': solidcraft['samples'] if solidcraft else None,
        'cross_cad_geometry': cross if solidcraft and freecad else None,
        'files': {key: relative(path) for key, path in paths.items()},
        'artifact_sha256': {key: model.digest(path) for key, path in paths.items()},
    }


def build(args):
    spec = model.load()
    pins = source_pins()
    source_sha = pins[relative(model.SOURCE)]
    stem = 'iints-pipette-'+source_sha[:12]
    revision = stem
    sequence = 1
    while (model.ROOT/'cad/generated'/revision).exists():
        sequence += 1
        revision = stem+'-r'+str(sequence)
    cad = model.ROOT/'cad/generated'/revision
    out = model.ROOT/'exports/generated'/revision
    renders = model.ROOT/'renders'/revision if args.backend != 'freecad' and not args.no_render else None
    for directory in (cad, out, renders):
        if directory is not None:
            directory.mkdir(parents=True)
    sys.path.insert(0, str(model.ROOT/'scripts/freecad'))
    from persist_station_view import persist

    results = []
    for variant in VARIANTS:
        if args.variant and variant not in args.variant:
            continue
        print('IINTS pipette: '+variant, flush=True)
        results.append(build_variant(args, spec, variant, cad, out, renders, persist))
    if pins != source_pins():
        raise ValueError('Source files changed during the CAD build')
    report = {
        'format': 'solidcraftbot.iints-pipette-build/1',
        'passed': all(result['passed'] for result in results),
        'revision': revision,
        'source': relative(model.SOURCE),
        'source_sha256': source_sha,
        'source_files_sha256': pins,
        'backend': args.backend,
        'cross_cad_checked': args.backend == 'both',
        'variants': results,
        'scope': 'Shared-source native geometry, synchronized drive poses and geometric clearance',
        'limitations': ['No physical liquid delivery, seal, drive force or dosing measurement.',
                        'Interference checks cover discrete poses within CAD tolerances.',
                        'FreeCAD checks nominal axial mating area and a straight service lift after holder removal.',
                        'Threads, rolling elements and assembly fasteners remain abstract.',
                        'STEP comparison checks the saved default pose only.'],
    }
    report_path = out/'build-report.json'
    write(report_path, report)
    if not report['passed']:
        raise ValueError('IINTS pipette CAD validation failed: '+str(report_path))
    if args.backend == 'both' and len(results) == len(VARIANTS):
        latest = model.ROOT/'cad/iints-pipette'
        latest.mkdir(parents=True, exist_ok=True)
        write(latest/'shared-build-report.json', report)
    print('IINTS pipette CAD checks passed: '+str(report_path), flush=True)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--backend', choices=('both', 'freecad', 'solidcraft'), default='both')
    parser.add_argument('--variant', action='append', choices=VARIANTS)
    parser.add_argument('--no-render', action='store_true')
    tool_paths.add_tool_arguments(parser)
    args = parser.parse_args()
    needed = {'freecad_python', 'solidcraft_cli'} if args.backend == 'both' else {
        'freecad_python' if args.backend == 'freecad' else 'solidcraft_cli'}
    tool_paths.resolve_tool_arguments(parser, args, required=needed)
    build(args)


if __name__ == '__main__':
    main()
