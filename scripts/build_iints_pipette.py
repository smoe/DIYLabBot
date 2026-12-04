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


def read(path):
    return Path(path).read_text(encoding='utf-8')


def relative(path):
    return Path(path).resolve().relative_to(model.ROOT.resolve()).as_posix()


def source_pins():
    paths = [model.SOURCE, model.SCHEMA, Path(__file__)]
    paths += [model.ROOT/'scripts'/name for name in (
        'iints_pipette.py', 'build_iints_pipette_freecad.py', 'tool_paths.py',
        'build_tube_carrier.py', 'build_tube_carrier_freecad.py', 'tube_carrier_model.py',
        'build_neutral_freecad.py', 'build_instrument_concepts.py',
        'build_extraction_kit_station.py', 'robot_spec.py', 'robot_cameras.py',
        'freecad/solidcraftbot_freecad.py', 'freecad/persist_station_view.py',
        'freecad/persist_view.py')]
    return {relative(path): model.digest(path) for path in paths}


def drive(values):
    return [{'command': 'joint.drive', 'params': {'joint': joint, 'value': value, 'quiet': True}}
            for joint, value in values.items()]+[{'command': 'joint.solve', 'params': {}}]


def expected_motion(source, raw_baseline, baseline_values, values):
    """Translate the measured default shapes by the shared slider motion."""
    components = {body['id']: body['component'] for body in source['bodies']}
    result = []
    for body in raw_baseline['bodies']:
        component = components[body['name']]
        before = model.displacement(source, component, baseline_values)
        after = model.displacement(source, component, values)
        delta = [new-old for old, new in zip(before, after)]
        result.append({
            'body': body['name'],
            'volume_mm3': body['volume_mm3'],
            'world_center_of_mass_mm': [a+b for a, b in zip(body['center_of_mass'], delta)],
            'bbox': {key: [a+b for a, b in zip(body['bbox'][key], delta)]
                     for key in ('min', 'max')},
        })
    return result


def build_solidcraft(args, case, p, source, paths, render_path=None):
    """Build directly from the shared recipe and examine its saved slider."""
    commands_path = paths['solidcraft_commands']
    native_path = paths['solidcraft']
    raw_path = paths['solidcraft_measurements']
    write(commands_path, {'source_sha256': model.digest(model.SOURCE),
                          'commands': model.solidcraft_commands(case, p)})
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
    inspection = {'command': 'inspect.interference', 'params': {'bodies': bodies}}
    probe_commands = [command for sample in samples
                      for command in drive(sample['values_mm'])+[inspection]]
    raw_results = evaluate(probe_commands, 'interference', results=True)
    if not isinstance(raw_results, list) or len(raw_results) != len(probe_commands):
        raise ValueError('Every SolidCraft slider pose needs one interference result')
    checks = raw_results[2::3]
    sample_geometry, sample_checks = {}, []
    for sample, interference_raw in zip(samples, checks):
        name, values = sample['id'], sample['values_mm']
        geometry = evaluate(drive(values), name)
        expected = expected_motion(source, baseline, baseline_values, values)
        motion = compare(geometry, expected)
        interference = check_solidcraft_interference([interference_raw], len(bodies))
        sample_geometry[name] = geometry
        sample_checks.append({**sample, 'passed': interference['passed']
                              and all(row['passed'] for row in motion),
                              'body_motion': motion, 'interference': interference})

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
        'scope': 'Shared-source native geometry, sampled slider motion and geometric clearance',
        'limitations': ['No physical liquid delivery, seal, drive force or dosing measurement.',
                        'Interference checks cover discrete poses within CAD tolerances.',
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
