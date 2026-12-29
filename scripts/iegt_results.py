"""Synthetic IEGT results. The opt-in plate variant books tips separately from the result."""
from base64 import b64decode, b64encode
from collections import Counter
import copy
from functools import lru_cache
from pathlib import Path

import assembly_model
import iegt_plate_demand as demand
from async_transport_domain import _json, exact, hashed, ident, require
from manual_tasks import TaskError, digest, encoded
import nanodrop_csv
import pipetting_protocol
import qubit_csv


ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / 'model/iegt-report-fixtures.json'
IDS = ('MeasurementReport', 'PreparePlate')
STEPS = {
    'MeasurementReport': [('import_report', 'Testdatei abgleichen'), ('review_report', 'Bericht freigeben')],
    'PreparePlate': [('record_plate', 'Belegung und Verbrauch prüfen'), ('receive_plate', 'Platte annehmen')],
}


def _fixtures():
    data = _json(FIXTURES.read_bytes())
    require(data['format'] == 'solidcraftbot.iegt-report-fixtures/1' and data['mode'] == 'synthetic_only',
            'Synthetic report fixtures required')
    exact(data['instruments'], 'NanoDrop Qubit', 'report instruments')
    return data['instruments']


def source_pins():
    """Bind the example files, expected IDs and decoders to the journal revision."""
    paths = {FIXTURES, pipetting_protocol.SOURCE, *pipetting_protocol.station.source_paths()}
    collector = pipetting_protocol.station.tips.collector.SOURCE
    paths.add(assembly_model.project_path(_json(collector.read_bytes())['marking_asset']))
    paths.update(ROOT / 'scripts' / name for name in ('iegt_results.py', 'nanodrop_csv.py', 'qubit_csv.py',
                 'labware_transfer.py', 'tip_supply_model.py', 'tip_collector_model.py',
                 'manual_results.py', 'pipetting_protocol.py', 'pipetting_station.py'))
    for instrument, spec in _fixtures().items():
        profile_path = assembly_model.validate_reference(spec['profile'])
        profile = _json(profile_path.read_bytes())
        protocol_path = assembly_model.validate_reference(profile['protocol'])
        protocol = _json(protocol_path.read_bytes())
        file = assembly_model.project_path(spec['file'])
        require(file.is_relative_to(ROOT / 'tests/fixtures') and file.suffix == '.csv'
                and digest(file.read_bytes()) == spec['file_sha256'], 'Report fixture changed')
        paths.update((profile_path, protocol_path, file))
        standards = protocol['assay']['standards'] if instrument == 'Qubit' else []
        for field, targets in [('samples', profile['samples']), ('standards', standards)]:
            require(sorted(spec[field].values()) == sorted(row['id'] for row in targets),
                    'Incomplete or ambiguous fixture identities')
        require(not spec['samples'].keys() & spec['standards'].keys(), 'Repeated fixture measurement')
    return {path.relative_to(ROOT).as_posix(): digest(path.read_bytes()) for path in sorted(paths)}


def plans():
    example = _json(pipetting_protocol.SOURCE.read_bytes())
    return [{'routine_id': routine, 'label': routine + '/1',
             'fields': [{'name': field, 'label': label, 'options': [{'id': key, 'label': key} for key in options]}]}
            for routine, field, label, options in [
                ('MeasurementReport', 'instrument_id', 'Gerät', _fixtures()),
                ('PreparePlate', 'map_id', 'Belegungsplan', [example['id']])]]


def _report(parameters, evidence):
    instrument = parameters['instrument_id']
    fixture = _fixtures()[instrument]
    if evidence is None:
        content = (ROOT / fixture['file']).read_bytes()
    else:
        exact(evidence, 'file_base64', 'synthetic report')
        try:
            content = b64decode(evidence['file_base64'], validate=True)
        except (TypeError, ValueError):
            raise TaskError('Invalid report encoding') from None
    issues = []
    if digest(content) != fixture['file_sha256']:
        issues.append('unexpected_fixture_bytes')
    try:
        parser = nanodrop_csv if instrument == 'NanoDrop' else qubit_csv
        rows = parser.parse_report(content)['rows']
    except TaskError:
        rows = []
        issues.append('invalid_report')
    samples, standards = fixture['samples'], fixture['standards']
    ids = [row['measurement_id'] for row in rows]
    if len(set(ids)) != len(ids):
        issues.append('duplicate_measurement')
    if set(samples) | set(standards) != set(ids):
        issues.append('measurement_identity_mismatch')
    if any(row.get('record_type', 'sample') != ('standard' if row['measurement_id'] in standards else 'sample')
           for row in rows):
        issues.append('record_type_mismatch')
    results = {}
    if not issues:
        for row in rows:
            key = row['measurement_id']
            if key in samples:
                results[samples[key]] = row
    return {'file': fixture['file'], 'file_sha256': digest(content),
            'file_base64': b64encode(content).decode('ascii'), 'results': results, 'issues': issues}


@lru_cache(maxsize=1)
def _matrix(revision):
    """Project the plan and replay its transfer records independently of the final well table."""
    context = pipetting_protocol.station.compile_setup(inventory_only=True)
    plan = pipetting_protocol.compile_protocol(context=context)
    plate = _json(pipetting_protocol.SOURCE.read_bytes())['expectations']['target_labware']
    expected = {key.split('.')[1]: row['components_ul'] for key, row in plan['final_wells'].items()
                if key.startswith(plate + '.')}
    observed = {well: {} for well in expected}
    for row in plan['transfers']:
        well = observed[row['target'].split('.')[1]]
        for name, amount in row['components_ul'].items():
            well[name] = well.get(name, 0) + amount
    picks = Counter(action['variant'] for action in plan['planned_actions'] if action['operation'] == 'pick_tip')
    usage = {variant: totals['used'] for variant, totals in plan['tip_usage'].items()}
    return expected, observed, usage, {variant: picks[variant] for variant in usage}


def _plate(order, revision, evidence):
    expected, observed, usage, picks = _matrix(revision)
    mapping = order['parameters']['submitted_map']
    plate_id = order['parameters']['plate_id']
    wanted = {well: expected[key] for well, key in mapping.items()}
    if evidence is None:
        evidence = {'plate_id': plate_id, 'wells': {well: observed[key] for well, key in mapping.items()},
                    'tips_used': picks}
    exact(evidence, 'plate_id wells tips_used', 'synthetic plate')
    issues = []
    if evidence['plate_id'] != plate_id:
        issues.append('wrong_plate')
    if encoded(evidence['wells']) != encoded(wanted):
        issues.append('well_map_mismatch')
    if encoded(evidence['tips_used']) != encoded(usage):
        issues.append('consumables_mismatch')
    return {**copy.deepcopy(evidence), 'requested_wells': copy.deepcopy(wanted), 'issues': issues,
            'mode': 'synthetic_plan_replay', 'stock_booked': False}


def _new_order(state, args, principal, request_id):
    order_id, routine = ident(args.get('order_id')), ident(args.get('routine_id'))
    require(routine in IDS and state['transport']['admitted'], 'An admitted IEGT result routine is required')
    require(principal == state['definition']['transport_definition']['owner_principal'], 'Owner principal required')
    services = state['definition'].get('services', {}).get('plans', [])
    binding = next((row for row in services if row['id'] == routine), None)
    require(binding and (binding['version'] == 1 or (routine == 'PreparePlate' and binding['version'] == 2)),
            'Result routine not enabled')
    if routine == 'MeasurementReport':
        exact(args, 'order_id routine_id instrument_id', 'report request')
        require(ident(args['instrument_id']) in _fixtures(), 'Unsupported instrument')
        parameters = {'instrument_id': args['instrument_id']}
    else:
        fields = 'order_id routine_id map_id'
        exact(args, fields + (' submitted_map' if 'submitted_map' in args else ''), 'plate request')
        require(args['map_id'] == _json(pipetting_protocol.SOURCE.read_bytes())['id'], 'Unknown plate map')
        wells = _matrix(hashed(state['definition']['source_files_sha256']))[0]
        mapping = args.get('submitted_map', {well: well for well in wells})
        exact(mapping, wells, 'target wells')
        require({ident(value) for value in mapping.values()} == wells.keys(), 'Expected one assignment per reference well')
        plate_id = 'Plate.' + hashed([state['run_id'], order_id])[:16]
        parameters = {'map_id': args['map_id'], 'submitted_map': mapping, 'plate_id': plate_id}
    steps = STEPS[routine]
    if binding['version'] == 2:
        parameters['station_id'] = demand.STATION
        steps = demand.STEPS + steps
    plan = {'kind': 'result', **binding,
            'steps': [{'id': step, 'label': label, 'routine_id': routine, 'routine_version': binding['version']}
                      for step, label in steps]}
    return {'order_id': order_id, 'definition_id': state['definition']['id'], 'requested_by': principal,
            'request_id': request_id, 'parameters': parameters, 'plan': plan, 'job_id': None,
            'status': 'requested', 'events': [], 'discrepancies': [],
            'steps': {step: {'status': 'pending', 'output': None} for step, _ in steps}}


def request(state, args, principal, request_id):
    order = _new_order(state, args, principal, request_id)
    require(order['order_id'] not in state['orders'], 'Order identity already exists')
    state['orders'][order['order_id']] = order


def _apply(state, order, args, principal, request_id, *, writing=False):
    fields = 'order_id step'
    exact(args, fields + (' evidence' if 'evidence' in args else ''), 'result action')
    require(principal == order['requested_by'] and args['order_id'] == order['order_id'],
            'Wrong result order or principal')
    routine = order['plan']['id']
    (record, _), (accept, _) = STEPS[routine]
    step = ident(args['step'])
    managed = demand.is_plate(order)
    if managed and writing:
        demand.execute(state, order, args)
    if managed and demand.transition(state, order, args, request_id):
        return
    if step == record or step == 'reconcile_result':
        expected = ('consumed' if managed else 'requested') if step == record else 'reconciliation_required'
        require(order['status'] == expected, 'Unexpected result submission')
        evidence = args.get('evidence')
        require('evidence' not in args or isinstance(evidence, dict), 'Explicit synthetic evidence required')
        if routine == 'MeasurementReport':
            output = _report(order['parameters'], evidence)
        else:
            output = _plate(order, hashed(state['definition']['source_files_sha256']), evidence)
        if output['issues']:
            order['discrepancies'].append({'request_id': request_id, 'issues': output['issues'],
                                           'result_sha256': hashed(output), 'resolved_by': None})
        elif step == 'reconcile_result':
            for discrepancy in order['discrepancies']:
                discrepancy['resolved_by'] = request_id
        order['steps'][record] = {'status': 'held' if output['issues'] else 'completed', 'output': output}
        order['status'] = 'reconciliation_required' if output['issues'] else 'awaiting_review'
    else:
        require(step == accept and order['status'] == 'awaiting_review', 'Verified result required before approval')
        receipt = {'order_id': order['order_id'], 'principal': principal, 'decision': 'accepted',
                   'evidence': 'synthetic_confirmation', 'result_sha256': hashed(order['steps'][record]['output'])}
        require(encoded(args.get('evidence', receipt)) == encoded(receipt), 'Result approval differs from evidence')
        order['steps'][accept] = {'status': 'completed', 'output': receipt}
        order['status'] = 'completed'
    order['events'].append(request_id)


def advance(state, args, principal, request_id):
    order = state['orders'].get(ident(args.get('order_id')))
    require(order and order['plan']['kind'] == 'result', 'Unknown result order')
    _apply(state, order, args, principal, request_id, writing=True)


def audit(state, order):
    """Rebuild the order from the original request and every subsequent observation."""
    requests = state['requests']
    start = requests.get(order['request_id'])
    require(start and start['operation'] == 'request', 'Missing result request')
    rebuilt = _new_order(state, start['arguments'], start['principal'], order['request_id'])
    last = start['committed_revision']
    actions = {key for key, row in requests.items()
               if row['operation'] == 'result_step' and row['arguments']['order_id'] == order['order_id']}
    require(actions == set(order['events']), 'Result action missing from journal projection')
    for request_id in order['events']:
        action = requests.get(request_id)
        require(action and action['operation'] == 'result_step' and last < action['committed_revision'],
                'Missing or out-of-sequence result action')
        _apply(state, rebuilt, action['arguments'], action['principal'], request_id)
        last = action['committed_revision']
    require(encoded(order) == encoded(rebuilt), 'Result order differs from journal evidence')
    if demand.is_plate(order):
        demand.audit(state, order)


def summary(order):
    routine = order['plan']['id']
    first, last = order['plan']['steps']
    status = order['status']
    actions = []
    if status == 'reconciliation_required':
        actions.append({'id': 'reconcile_result', 'label': 'Mit Testdaten abgleichen'})
    elif status != 'completed':
        step = first if status == 'requested' else last
        actions.append({'id': step['id'], 'label': step['label']})
    detail = order['parameters'].get('instrument_id') or order['parameters']['map_id']
    output = order['steps'][first['id']]['output']
    if output:
        if output['issues']:
            detail += ' · Abgleich erforderlich · ' + ', '.join(output['issues'])
        elif routine == 'MeasurementReport':
            detail += f" · {len(output['results'])} Proben · {output['file_sha256'][:10]}"
        else:
            detail += f" · {len(output['wells'])} Wells · {sum(output['tips_used'].values())} Spitzen (Plan)"
    result = {}
    if output:
        result = {key: value for key, value in output.items() if key != 'file_base64'}
        result['discrepancies'] = order['discrepancies']
        result['acceptance'] = order['steps'][last['id']]['output']
    return {'order_id': order['order_id'], 'plan_label': order['plan']['label'] + '/1', 'status': status,
            'detail': detail, 'actions': actions, 'next_step': actions[0]['id'] if actions else None,
            'result': result or None,
            'steps': [{**step, 'status': order['steps'][step['id']]['status']} for step in (first, last)]}
