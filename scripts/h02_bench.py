"""Record an offline, single-vessel H02 dry trial. Never commands a device."""
import argparse
import json
import math
import sqlite3
from pathlib import Path
from statistics import median

import bench_measurements as measurements
import h02_bench_sheet
import h02_optics
import h02_rack_transfer as transfer
from build_extraction_kit_station import verify_pins
from build_h02_arm_pickup import sources
from manual_tasks import Journal, digest, encoded
from manual_workflow_cli import output_path

DEFAULT_STORE = transfer.ROOT / 'exports/h02-bench/trials.sqlite3'
PLAN = 'solidcraftbot.h02-dry/1'
START = {'holder': 'occupied', 'rack': 'empty'}
END = {'holder': 'empty', 'rack': 'occupied'}
SETUP = ('evidence', 'mode', 'operator', 'vessel_id', 'fixture_id', 'camera_id',
         'measurement_reference', 'empty_and_closed', 'holder_neighbors', 'rack_neighbors',
         'tube_diameter_mm', 'guide_diameter_mm', 'offset_x_mm', 'offset_y_mm',
         'at_holder', 'at_rack')
RESULT = ('trial_id', 'observed_vessel_id', 'observed_place_id', 'seated',
          'neighbors_undisturbed', 'undamaged', 'elapsed_s', 'attention_s',
          'interventions', 'grip_force_n', 'slipped', 'dropped', 'jammed', 'min_neighbor_gap_mm')


def software_pins():
    files = (__file__, measurements.__file__, h02_optics.__file__, h02_bench_sheet.__file__)
    return {Path(f).name: digest(Path(f).read_bytes()) for f in files}


def binding(program, variant):
    if variant not in program.local_scene['variants']:
        raise ValueError('Unknown H02 variant')
    rack = program.transfer['rack_instance']
    return dict(format=PLAN, variant=variant,
                software_sha256=software_pins(),
                transfer_sha256=digest(transfer.SOURCE.read_bytes()),
                robot_revision_sha256=program.definition['robot_revision_sha256'],
                target=program.rack['slots'][rack['selected_slot'] - 1]['id'],
                holder_neighbors=len(program.local_scene['neighbor_offsets']),
                rack_neighbors=len(rack['occupied_slots']))


def template(program, variant, path):
    config = dict(plan=binding(program, variant), setup=dict.fromkeys(SETUP),
                  optics=dict.fromkeys((*h02_optics.SITES, 'max_rms_gray')))
    path = output_path(path)
    if path.suffix != '.json':
        raise ValueError('Expected .json output path')
    outputs = {path: config, path.with_name(path.stem + '-result.json'): dict.fromkeys(RESULT),
               path.with_suffix('.svg'): h02_bench_sheet.sheet(program, variant)}
    if any(p.exists() for p in outputs):
        raise ValueError('Template or companion file already exists')
    for p, data in outputs.items():
        with p.open('x', encoding='utf-8') as stream:
            stream.write(data if isinstance(data, str) else json.dumps(data, indent=2) + '\n')
    return [str(p) for p in outputs]


def require_text(*values):
    if any(not isinstance(v, str) or not v.strip() or v != v.strip() for v in values):
        raise ValueError('Explicit, non-blank identifiers and references required')


def finite(*values):
    for v in values:
        measurements.numeric(v, 'H02')


def fit(setup, plan):
    require_text(*(setup[k] for k in ('operator', 'vessel_id', 'fixture_id', 'camera_id',
                                      'measurement_reference', 'at_holder', 'at_rack')))
    if setup['evidence'] not in ('synthetic', 'operator_recorded') or setup['mode'] not in ('manual', 'gripper_fixture'):
        raise ValueError('Declare evidence and trial mode')
    if setup['vessel_id'].casefold() == 'unknown':
        raise ValueError('Identify the original vessel')
    if setup['empty_and_closed'] is not True:
        raise ValueError('Only empty, closed fixtures are admissible')
    for field in ('holder_neighbors', 'rack_neighbors'):
        if type(setup[field]) is not int or setup[field] != plan[field]:
            raise ValueError('Check neighboring positions: ' + field)
    tube, guide = setup['tube_diameter_mm'], setup['guide_diameter_mm']
    x, y = setup['offset_x_mm'], setup['offset_y_mm']
    finite(tube, guide, x, y)
    radial = (guide - tube) / 2
    residual = radial - math.hypot(x, y)
    # A nominal line contact can round to a small positive difference.
    if tube <= 0 or residual <= math.ulp(max(tube, guide)):
        raise ValueError('No positive radial clearance after measured eccentricity')
    return dict(radial_mm=radial, residual_mm=residual)


def check_new_frame(journal, trial, observation):
    # Re-encoding the same image must not count as another independent observation.
    for (other,) in journal.connection.execute('SELECT id FROM runs WHERE id != ?', (trial,)):
        state, _ = journal.state(other)
        if state['status'] != 'created' and any(
                state.get(key, {}).get('pixels_sha256') == observation['pixels_sha256']
                for key in ('before', 'after')):
            raise ValueError('Observation already used by ' + other)


def begin(journal, trial, program, path, frame):
    require_text(trial)
    raw = path.read_bytes()
    config = measurements.read_record(raw)
    if (set(config) != {'plan', 'setup', 'optics'} or set(config['setup']) != set(SETUP)
            or set(config['optics']) != {*h02_optics.SITES, 'max_rms_gray'}):
        raise ValueError('Incomplete or unexpected setup fields')
    setup, plan = config['setup'], config['plan']
    if encoded(plan) != encoded(binding(program, plan['variant'])):
        raise ValueError('Stale or changed H02 setup')
    clearance = fit(setup, plan)
    refs = [(path.parent / setup[key]).read_bytes() for key in ('at_holder', 'at_rack')]
    before = h02_optics.observe(config['optics'], *refs, frame)
    if before['occupancy'] != START:
        raise ValueError('Expected occupied holder and empty destination')
    definition = dict(config=config, setup_sha256=digest(raw), reference_sha256=list(map(digest, refs)),
                      source_files_sha256=sources(program))
    state = dict(definition=definition, resources=[], status='created', clearance=clearance, before=before)
    owner = journal.owners().get('bench:H02')
    if owner is not None:
        raise ValueError('Trial still open: ' + owner)
    check_new_frame(journal, trial, before)
    if journal.connection.execute('SELECT 1 FROM runs WHERE id=?', (trial,)).fetchone():
        # A crash before the reservation has no physical effect. Only the exact intent can resume.
        previous, revision, _, _ = read_trial(journal, trial)
        if revision != 1 or previous != state:
            raise ValueError('Trial already recorded or intent changed')
    else:
        journal.create(trial, state, immutable_definition=True,
                       initial_artifacts={digest(b): b for b in (raw, *refs, frame)})
    state.update(status='pending', resources=['bench:H02', 'vessel:' + setup['vessel_id'], 'slot:' + plan['target']])
    journal.append(trial, 1, 'trial_started', {}, state)
    return dict(trial=trial, status=state['status'], target=plan['target'], clearance=clearance)


def read_trial(journal, trial):
    state, revision = journal.state(trial)
    definition = state['definition']
    config = definition['config']
    if config['plan']['format'] != PLAN or json.loads(journal.artifact(definition['setup_sha256'])) != config:
        raise ValueError('Wrong trial definition')
    refs = [journal.artifact(key) for key in definition['reference_sha256']]
    for key in ('before', 'after'):
        if key in state:
            frame = journal.artifact(state[key]['frame_sha256'])
            if h02_optics.observe(config['optics'], *refs, frame) != state[key]:
                raise ValueError('Inconsistent optical evidence')
    if 'result_text' in state and digest(state['result_text'].encode()) != state['result_sha256']:
        raise ValueError('Inconsistent result bytes')
    return state, revision, config, refs


def issues_for(trial, config, result, after):
    setup = config['setup']
    if set(result) != set(RESULT) or result['trial_id'] != trial:
        raise ValueError('Result belongs to another trial')
    require_text(result['observed_vessel_id'], result['observed_place_id'])
    elapsed, attention, interventions = (result[k] for k in ('elapsed_s', 'attention_s', 'interventions'))
    finite(elapsed, attention)
    if elapsed <= 0 or not 0 <= attention <= elapsed or type(interventions) is not int or interventions < 0:
        raise ValueError('Invalid duration, attention or intervention count')
    checks = dict(observed_vessel_id=setup['vessel_id'], observed_place_id=config['plan']['target'],
                  seated=True, neighbors_undisturbed=True, undamaged=True, dropped=False, jammed=False)
    if setup['mode'] == 'gripper_fixture':
        finite(result['grip_force_n'], result['min_neighbor_gap_mm'])
        if result['grip_force_n'] < 0:
            raise ValueError('Negative grip force')
        checks['slipped'] = False
    elif any(result[key] is not None for key in ('grip_force_n', 'slipped', 'min_neighbor_gap_mm')):
        raise ValueError('Manual comparison cannot supply gripper measurements')
    issues = [key for key, value in checks.items()
              if type(result[key]) is not type(value) or result[key] != value]
    if setup['mode'] == 'gripper_fixture' and result['grip_force_n'] == 0:
        issues.append('no_measured_grip')
    if setup['mode'] == 'gripper_fixture' and result['min_neighbor_gap_mm'] <= 0:
        issues.append('neighbor_clearance')
    if after['occupancy'] != END:
        issues.append('optical_disagreement')
    return issues


def finish(journal, trial, raw, frame):
    state, revision, config, refs = read_trial(journal, trial)
    if state['status'] != 'pending':
        raise ValueError('Only a pending attempt can be recorded')
    verify_pins(state['definition']['source_files_sha256'])
    if config['plan']['software_sha256'] != software_pins():
        raise ValueError('Source changed during trial, reconcile explicitly')
    after = h02_optics.observe(config['optics'], *refs, frame)
    if after['pixels_sha256'] == state['before']['pixels_sha256']:
        raise ValueError('Before frame reused')
    check_new_frame(journal, trial, after)
    issues = issues_for(trial, config, measurements.read_record(raw), after)
    state.update(after=after, issues=issues, result_text=raw.decode(), result_sha256=digest(raw),
                 status='reconciliation_required' if issues else 'completed')
    if not issues:
        state['resources'] = []
    journal.append(trial, revision, 'trial_observed', {}, state, artifact=frame)
    return dict(trial=trial, status=state['status'], issues=issues, occupancy=after['occupancy'])


def reconcile(journal, trial, operator, vessel, location, reason):
    state, revision, config, _ = read_trial(journal, trial)
    require_text(operator, vessel, location, reason)
    if (state['status'] not in ('pending', 'reconciliation_required') or location.casefold() == 'unknown'
            or vessel != config['setup']['vessel_id']):
        raise ValueError('Open trial and original vessel identification required')
    state.update(status='aborted', resources=[], reconciliation=dict(
        operator=operator, vessel_id=vessel, observed_location=location, reason=reason))
    journal.append(trial, revision, 'operator_reconciled', {}, state)
    return dict(trial=trial, status=state['status'])


def report(journal, trials):
    if len(set(trials)) != len(trials):
        raise ValueError('Duplicate trial')
    groups = {}
    records = []
    for trial in trials:
        state, _, config, _ = read_trial(journal, trial)
        setup = config['setup']
        result = json.loads(state['result_text']) if 'result_text' in state else None
        record = dict(trial=trial, result=result, **{k: v for k, v in state.items() if k != 'result_text'})
        records.append(record)
        context = dict(variant=config['plan']['variant'], transfer_sha256=config['plan']['transfer_sha256'],
                       **{k: setup[k] for k in ('evidence', 'fixture_id', 'operator', 'camera_id', 'mode')})
        groups.setdefault(encoded(context), []).append(record)
    series = []
    for key, rows in groups.items():
        attempted = [r for r in rows if r['status'] != 'created']
        complete = [r['result'] for r in attempted if r['status'] == 'completed']
        series.append(dict(**json.loads(key),
                           completed_unassisted=sum(r['interventions'] == 0 for r in complete),
                           flagged=sum(bool(r.get('issues')) for r in attempted),
                           started=len(attempted), completed=len(complete),
                           aborted=sum(r['status'] == 'aborted' for r in attempted),
                           unresolved=sum(bool(r['resources']) for r in attempted),
                           successful_medians={k: median(r[k] for r in complete) if complete else None
                                               for k in ('elapsed_s', 'attention_s', 'interventions')}))
    return dict(trials=records, series=series, hardware_qualified=False, physical_execution_verified=False)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--store', default=DEFAULT_STORE)
    sub = parser.add_subparsers(dest='operation', required=True)
    generate = sub.add_parser('template')
    generate.add_argument('variant', choices=('V15', 'V20'))
    generate.add_argument('path')
    for command, name in [('begin', 'setup'), ('finish', 'result')]:
        action = sub.add_parser(command)
        action.add_argument('trial')
        action.add_argument(name, type=Path)
        action.add_argument('frame', type=Path)
    abort = sub.add_parser('reconcile')
    for key in ('trial', 'operator', 'vessel', 'location', 'reason'):
        abort.add_argument(key)
    summary = sub.add_parser('report')
    summary.add_argument('trials', nargs='+')
    summary.add_argument('--out')
    args = parser.parse_args(argv)
    try:
        if args.operation == 'template':
            data = template(transfer.Program(), args.variant, args.path)
        else:
            with Journal(output_path(args.store)) as journal:
                if args.operation == 'begin':
                    data = begin(journal, args.trial, transfer.Program(), args.setup, args.frame.read_bytes())
                elif args.operation == 'finish':
                    data = finish(journal, args.trial, args.result.read_bytes(), args.frame.read_bytes())
                elif args.operation == 'reconcile':
                    data = reconcile(journal, args.trial, args.operator, args.vessel, args.location, args.reason)
                else:
                    data = report(journal, args.trials)
                    if args.out:
                        with output_path(args.out).open('x', encoding='utf-8') as stream:
                            stream.write(encoded(data) + '\n')
                        data = data['series']
        print(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False))
        return 1 if isinstance(data, dict) and data.get('issues') else 0
    except (ValueError, KeyError, TypeError, OSError, OverflowError, sqlite3.Error) as error:
        parser.error(str(error))


if __name__ == '__main__':
    raise SystemExit(main())
