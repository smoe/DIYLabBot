"""Local synthetic work orders over the existing T1 inventory and journal."""
import copy
from pathlib import Path
import uuid
import logging
import sqlite3

import iegt_plate_demand as demand

import async_transport_domain as transport
import iegt_rack_orders as returns
import iegt_results as results
import iegt_tip_orders as tips
import ps01_logistics as ps
from manual_tasks import TaskError
from work_order_sources import ROOT, load_definition, verify_sources


STATE_FORMAT = 'solidcraftbot.work-order-state/1'
REPORT_FORMAT = 'solidcraftbot.work-order-report/1'
FINISHED = {'completed', 'completed_after_reconciliation', 'cancelled_reconciled', 'cancelled', 'rejected'}
RECOVERY_ROLES = set(transport.ROLES[:3])
STATION_ACTIONS = {
    'station_receive': 'awaiting_station_receipt',
    'station_start': 'waiting_for_processing',
    'station_finish': 'processing',
}
ORDER_OPERATIONS = {
    **returns.OPERATIONS,
    'release': 'order_id',
    'dispatch': 'order_id',
    'worker_claim': 'order_id claim',
    'observe': 'order_id observation',
    'hold': 'order_id reason',
    'reconcile': 'order_id outcome location manifest reason',
    'accept': 'order_id endpoint_id rack_id manifest',
    'dispatch_pickup': 'order_id',
    **dict.fromkeys(STATION_ACTIONS, 'order_id station_id rack_id manifest_sha256'),
}


def _domain(state):
    return {**state['transport'], 'definition': state['definition']['transport_definition']}


def _apply(state, operation, args, principal):
    result = transport.apply(_domain(state), operation, args, principal)
    result.pop('definition')
    state['transport'] = result
    state['resources'] = list(result['resources'])


def _by_id(definition, field, identifier):
    value = next((row for row in definition[field] if row['id'] == identifier), None)
    transport.require(value is not None, 'Unknown ' + field + ' identity: ' + identifier)
    return value


def _routine(definition, step):
    ref = next(row for row in definition['workflow']['steps'] if row['id'] == step)
    binding = ref['routine_id'], ref['routine_version']
    routine = next((row for row in definition['routines'] if (row['id'], row['version']) == binding), None)
    transport.require(routine is not None, 'Unknown routine revision')
    return routine


def _plan(definition, routine_id, station_id=None):
    if routine_id in returns.IDS:
        return returns.plan(definition, routine_id)
    workflow = definition['station_workflow'] if station_id else definition['workflow']
    if routine_id is None:
        return {'kind': 'workflow', 'id': workflow['id'], 'version': workflow['version'],
                'steps': copy.deepcopy(workflow['steps'])}
    release = _routine(definition, 'release')
    transport.require(routine_id == release['id'], 'Standalone routine requires bound predecessor evidence')
    return {'kind': 'routine', 'id': release['id'], 'version': release['version'],
            'steps': [copy.deepcopy(workflow['steps'][0])]}


def _endpoint_place(endpoint_id):
    return {'kind': 'endpoint', 'endpoint_id': endpoint_id}


def _source_principal(definition, order):
    return _by_id(definition['transport_definition'], 'endpoints', order['parameters']['source_endpoint'])['principal']


def _target_principal(definition, order):
    return _by_id(definition['transport_definition'], 'endpoints', order['parameters']['target_endpoint'])['principal']


def _job_id(order):
    return (order.get('return_trip', {}).get('job_id')
            or order.get('station', {}).get('pickup_job_id') or order['job_id'])


def station_slots(queue, station):
    """Slots for a new inbound job, including claims awaiting an actual deposit."""
    busy = {place['endpoint_id'] for place in queue['rack_placements'].values()
            if place['kind'] == 'endpoint'}
    busy.update(job['target_endpoint'] for job in queue['jobs'].values() if job['phase'] not in transport.TERMINAL)
    return [point for point in station['endpoint_ids'] if point not in busy]


def station_materials(queue, rack):
    manifest = transport.manifest(queue, rack)
    rows = queue['inventory']['materials']
    return [{'id': material['material_id'], 'kind': rows[material['material_id']]['kind']}
            for slot in manifest for material in slot['materials']]


def _parameters(definition, values):
    transport.require(set(values) <= set(definition['pilot']), 'Unknown order parameter')
    result = {**definition['pilot'], **values}
    for value in result.values():
        transport.ident(value)
    transport_definition = definition['transport_definition']
    _by_id(transport_definition, 'racks', result['rack_id'])
    for step, key in (('release', 'source_endpoint'), ('accept', 'target_endpoint')):
        owner = _routine(definition, step)['department_id']
        endpoints = _by_id(definition, 'departments', owner)['endpoint_ids']
        transport.require(result[key] in endpoints, 'Endpoint outside the responsible department')
    agent = _by_id(transport_definition, 'agents', result['agent_id'])
    transport.require(agent['kind'] + '_courier_mock' in _routine(definition, 'transport')['allowed_execution'],
                      'Agent lacks an allowed synthetic execution mode')
    return result


def _transport_receipt(queue, job_id):
    job = queue['jobs'].get(job_id)
    if job is None or job['control'] != 'active':
        return None
    mode, disposition = None, None
    if job['phase'] == 'completed':
        mode = 'normal_delivery'
    elif job['phase'] == 'cancelled_reconciled':
        latest = job['reconciliations'][-1]
        if (latest['outcome'] == 'performed'
                and latest['location'] == _endpoint_place(job['target_endpoint'])
                and set(job['receipts']) == RECOVERY_ROLES
                and queue['outbox'].get(job_id, {}).get('status') == 'uncertain'):
            mode, disposition = 'reconciled_delivery', latest
    if mode is None:
        return None
    return {'kind': 'rack_transfer_receipt', 'mode': mode, 'job_id': job['job_id'],
            'rack_id': job['rack_id'], 'target_endpoint': job['target_endpoint'],
            'manifest_sha256': job['manifest_sha256'], 'role_receipts': copy.deepcopy(job['receipts']),
            'owner_reconciliation': copy.deepcopy(disposition)}


def _leg(queue, job_id):
    job = queue['jobs'].get(job_id)
    receipt = _transport_receipt(queue, job_id)
    if job is None:
        return 'requested', 'pending', None
    if job['control'] == 'held':
        return 'reconciliation_required', 'held', None
    if receipt is not None:
        if receipt['mode'] == 'reconciled_delivery':
            return 'awaiting_reconciled_acceptance', 'reconciled', receipt
        return 'awaiting_acceptance', 'completed', receipt
    if job['phase'] in transport.TERMINAL:
        return 'cancelled_reconciled', 'closed_without_delivery', None
    if queue['outbox'][job_id]['status'] == 'pending':
        return 'released', 'reserved', None
    return 'transporting', 'in_progress', None


def _projection(queue, order):
    if 'return_trip' in order:
        return returns.projection(queue, order)
    release, acceptance = order['release'], order['acceptance']
    steps = {'release': {'status': 'completed' if release is not None else 'pending', 'output': release}}
    if order['plan']['kind'] == 'routine':
        return ('completed' if release is not None else 'requested'), steps
    status, transfer, receipt = _leg(queue, order['job_id'])
    steps['transport'] = {'status': transfer, 'output': receipt}
    if station := order.get('station'):
        evidence = station['evidence']
        work, onward = 'pending', 'pending'
        if receipt is not None:
            if 'station_finish' in evidence:
                status, work, onward = 'ready_for_pickup', 'completed', 'ready'
            elif 'station_start' in evidence:
                status, work = 'processing', 'in_progress'
            elif 'station_receive' in evidence:
                status, work = 'waiting_for_processing', 'ready'
            else:
                status, work = 'awaiting_station_receipt', 'ready'
        if station['pickup_job_id'] is None:
            receipt = None
        else:
            status, onward, receipt = _leg(queue, station['pickup_job_id'])
        finished = evidence.get('station_finish')
        manual_release = {**release, **finished, 'source_endpoint': station['endpoint_id']} if finished else None
        steps.update(manual={'status': work, 'output': manual_release},
                     pickup={'status': onward, 'output': receipt})
    receive = 'pending'
    if receipt is not None:
        receive = 'completed' if acceptance else 'ready'
        if acceptance:
            recovered = any(step['output'] and step['output'].get('mode') == 'reconciled_delivery'
                            for step in (steps['transport'], steps.get('pickup', {'output': None})))
            status = 'completed_after_reconciliation' if recovered else 'completed'
    steps['accept'] = {'status': receive, 'output': acceptance}
    return status, steps


def _request_binding(state, request_id, operation, order_id, principal):
    record = state['requests'].get(request_id)
    transport.require(record is not None and record['operation'] == operation
                      and record['arguments']['order_id'] == order_id and record['principal'] == principal,
                      'Order evidence has no matching request')


def _check_job(queue, order, job_id, source, target):
    params = order['parameters']
    job = queue['jobs'].get(job_id)
    transport.require(job is not None and job['rack_id'] == params['rack_id']
                      and job['agent_id'] == params['agent_id'] and job['source_endpoint'] == source
                      and job['target_endpoint'] == target and job['manifest'] == order['release']['manifest'],
                      'Transport job differs from the released rack or its assigned place')


def _pickup_id(order_id):
    return 'StationPickup.' + transport.hashed(order_id)


def _station_arguments(order):
    return {'order_id': order['order_id'], 'station_id': order['station']['id'],
            'rack_id': order['parameters']['rack_id'], 'manifest_sha256': order['release']['manifest_sha256']}


def _audit_station(state, queue, order):
    station = order['station']
    transport.exact(station, 'id endpoint_id evidence pickup_job_id', 'station work')
    spec = state['definition'].get('stations', {}).get(station['id'])
    transport.require(spec is not None, 'Unknown bound human station')
    binding = state['requests'][order['request_id']]['arguments']
    transport.require(binding.get('station_id') == station['id'], 'Order station differs from its request')
    if order['job_id'] is None:
        transport.require(station['endpoint_id'] is None and not station['evidence']
                          and station['pickup_job_id'] is None, 'Unreleased station work contains execution evidence')
        return
    point = station['endpoint_id']
    transport.require(point in spec['endpoint_ids'], 'Station handover slot changed')
    evidence = station['evidence']
    transport.require(isinstance(evidence, dict) and set(evidence) == set(list(STATION_ACTIONS)[:len(evidence)]),
                      'Station confirmations must follow receipt, start and finish')
    receipt = _transport_receipt(queue, order['job_id'])
    if evidence:
        transport.require(receipt is not None, 'Human work needs a confirmed inbound transport')
    if receipt is not None and station['pickup_job_id'] is None:
        transport.require(queue['rack_placements'][order['parameters']['rack_id']] == _endpoint_place(point),
                          'Uncollected rack must remain at its confirmed station place')
    principal = spec['operator_principal']
    revision = 0
    for action in (name for name in STATION_ACTIONS if name in evidence):
        record = evidence[action]
        transport.exact(record, 'request_id principal evidence', 'human confirmation')
        transport.require(record['principal'] == principal and record['evidence'] == 'synthetic_station_confirmation',
                          'Station operator confirmation changed')
        _request_binding(state, record['request_id'], action, order['order_id'], principal)
        request = state['requests'][record['request_id']]
        transport.require(request['arguments'] == _station_arguments(order) and request['committed_revision'] > revision,
                          'Station confirmation differs from its ordered rack evidence')
        revision = request['committed_revision']
    if station['pickup_job_id'] is not None:
        pickup = _pickup_id(order['order_id'])
        transport.require(station['pickup_job_id'] == pickup and 'station_finish' in evidence,
                          'Pickup requires the confirmed manual step and its own job identity')
        _check_job(queue, order, pickup, point, order['parameters']['target_endpoint'])


def _resources(state):
    return sorted(set(state['transport']['resources']).union(returns.holds(state),
                  state.get('tips', {}).get('resources', ())))


def _audit(state):
    fields = 'format mode run_id definition transport orders requests resources'
    transport.exact(state, fields + (' tips' if 'tips' in state else ''), 'work order state')
    transport.require(state['format'] == STATE_FORMAT and state['mode'] == 'synthetic_only',
                      'A synthetic work order root is required')
    queue = _domain(state)
    transport.audit(queue)
    transport.require(queue['run_id'] == state['run_id'] and _resources(state) == state['resources'],
                      'Transport must share the root identity and resource projection')
    transport.require(not queue['requests'], 'Only the root may record work order requests')
    jobs, unfinished_racks = set(), set()
    definition = state['definition']
    tips.audit(state)
    if demand.enabled(definition):
        demand.audit_root(state)
    for order_id, order in state['orders'].items():
        transport.require(order['order_id'] == order_id and order['definition_id'] == definition['id']
                          and order['requested_by'] == queue['definition']['owner_principal'],
                          'Work order owner or definition binding changed')
        _request_binding(state, order['request_id'], 'request', order_id, order['requested_by'])
        if order['plan']['kind'] == 'tip_supply':
            continue
        if order['plan']['kind'] == 'result':
            results.audit(state, order)
            continue
        fields = 'order_id parameters plan request_id requested_by definition_id status steps job_id release acceptance'
        if 'station' in order:
            fields += ' station'
        if 'return_trip' in order:
            fields += ' return_trip'
        transport.exact(order, fields, 'work order')
        transport.require(order['parameters'] == _parameters(definition, order['parameters']),
                          'Work order parameter binding changed')
        regime = order['plan']
        station = order.get('station')
        named = regime['kind'] == 'routine' or 'return_trip' in order
        transport.require(regime == _plan(definition, regime['id'] if named else None,
                                          station['id'] if station else None),
                          'Work order routine revisions changed')
        expected_job = order_id if regime['kind'] == 'workflow' and order['release'] is not None else None
        transport.require(order['job_id'] == expected_job, 'Work order transport binding changed')
        params = order['parameters']
        if station is not None:
            _audit_station(state, queue, order)
            if station['pickup_job_id'] is not None:
                jobs.add(station['pickup_job_id'])
        if expected_job is not None:
            inbound_target = station['endpoint_id'] if station else params['target_endpoint']
            _check_job(queue, order, expected_job, params['source_endpoint'], inbound_target)
            jobs.add(expected_job)
        status, steps = _projection(queue, order)
        transport.require(order['status'] == status and order['steps'] == steps, 'Work order projection changed')
        if status not in FINISHED:
            transport.require(params['rack_id'] not in unfinished_racks, 'Competing order on one rack')
            unfinished_racks.add(params['rack_id'])
        if order['release'] is not None:
            release = order['release']
            _request_binding(state, release['request_id'], 'release', order_id, release['principal'])
            transport.require(release['principal'] == _source_principal(definition, order)
                              and release['rack_id'] == params['rack_id']
                              and release['source_endpoint'] == params['source_endpoint']
                              and release['manifest_sha256'] == transport.hashed(release['manifest']),
                              'Rack release evidence changed')
        if 'return_trip' in order:
            jobs.update(returns.audit(state, queue, order))
        elif order['acceptance'] is not None:
            acceptance = order['acceptance']
            _request_binding(state, acceptance['request_id'], 'accept', order_id, acceptance['principal'])
            receipt = _transport_receipt(queue, _job_id(order))
            transport.require(receipt is not None and acceptance['principal'] == _target_principal(definition, order)
                              and acceptance['rack_id'] == params['rack_id']
                              and acceptance['endpoint_id'] == params['target_endpoint']
                              and acceptance['manifest_sha256'] == receipt['manifest_sha256']
                              and acceptance['mode'] == receipt['mode']
                              and queue['rack_placements'][params['rack_id']] == _endpoint_place(params['target_endpoint']),
                              'Receiver acceptance differs from the recorded delivery')
    transport.require(jobs == set(queue['jobs']) and (queue['admitted'] or not state['orders']),
                      'Transport queue and work orders disagree')


def _request(state, args, principal, request_id):
    definition = state['definition']
    queue = _domain(state)
    transport.require('order_id' in args, 'Invalid work order request fields')
    order_id = transport.ident(args['order_id'])
    transport.require(queue['admitted'], 'Admit the synthetic fixture before requesting work')
    transport.require(order_id not in state['orders'], 'Order identity already exists')
    if 'routine_id' in args:
        transport.ident(args['routine_id'])
    routine_id = args.get('routine_id')
    if routine_id in (tips.ID, *results.IDS, *returns.IDS):
        transport.require(any(plan['id'] == routine_id for plan in definition.get('services', {}).get('plans', ())),
                          'Unbound department service')
        if routine_id == tips.ID:
            return tips.request(state, args, principal, request_id)
        if routine_id in results.IDS:
            return results.request(state, args, principal, request_id)
    allowed = {'order_id', 'routine_id', 'station_id', *definition['pilot']}
    transport.require(set(args) <= allowed, 'Invalid work order request fields')
    parameters = _parameters(definition, {k: v for k, v in args.items() if k in definition['pilot']})
    rack = parameters['rack_id']
    transport.require(queue['rack_placements'].get(rack) == _endpoint_place(parameters['source_endpoint']),
                      'Rack is not at the requested source')
    transport.require(not any(row['status'] not in FINISHED and row['parameters'].get('rack_id') == rack
                              for row in state['orders'].values()), 'Rack already has an outstanding order')
    station_id = args.get('station_id')
    if routine_id == 'HumanStationHandover':
        transport.require(station_id and definition.get('station_workflow', {}).get('id') == routine_id,
                          'The staffed workflow requires a bound station')
        routine_id = None
    order = {'order_id': order_id, 'parameters': parameters,
             'request_id': request_id, 'requested_by': principal,
             'definition_id': definition['id'], 'job_id': None, 'release': None, 'acceptance': None}
    if 'station_id' in args:
        station = definition.get('stations', {}).get(transport.ident(station_id))
        transport.require(station is not None and routine_id is None, 'Choose a human station for a workflow')
        kinds = {row['kind'] for row in station_materials(queue, rack)}
        transport.require(kinds <= set(station['material_kinds']), 'Material does not match the human station')
        order['station'] = {'id': station_id, 'endpoint_id': None, 'evidence': {}, 'pickup_job_id': None}
    order['plan'] = _plan(definition, routine_id, station_id)
    if routine_id in returns.IDS:
        returns.initialize(queue, order)
    state['orders'][order_id] = order


def _prepare_job(state, job_id, params, target):
    owner = state['definition']['transport_definition']['owner_principal']
    _apply(state, 'request', {'job_id': job_id, 'rack_id': params['rack_id'], 'target_endpoint': target,
                              'agent_id': params['agent_id']}, owner)
    _apply(state, 'reserve', {'job_id': job_id}, owner)
    _apply(state, 'prepare', {'job_id': job_id}, owner)


def _release(state, order, principal, request_id):
    definition = state['definition']
    params = order['parameters']
    rack, source = params['rack_id'], params['source_endpoint']
    queue = _domain(state)
    transport.require(order['status'] == 'requested', 'An unstarted rack release is required')
    transport.require(principal == _source_principal(definition, order), 'The source endpoint must release the rack')
    transport.require(queue['rack_placements'].get(rack) == _endpoint_place(source),
                      'Rack is not at its bound source')
    manifest = transport.manifest(queue, rack)
    if order['plan']['kind'] == 'workflow':
        job_id = order['order_id']
        target = params['target_endpoint']
        if station := order.get('station'):
            places = station_slots(queue, definition['stations'][station['id']])
            transport.require(places, 'No free receiving slot at the human station')
            target = station['endpoint_id'] = places[0]
        _prepare_job(state, job_id, params, target)
        order['job_id'] = job_id
    order['release'] = {'kind': 'rack_release', 'rack_id': rack, 'source_endpoint': source,
                        'manifest': manifest, 'manifest_sha256': transport.hashed(manifest),
                        'principal': principal, 'request_id': request_id, 'evidence': 'synthetic_source_release'}


def _accept(state, order, args, principal, request_id):
    queue = _domain(state)
    params = order['parameters']
    transport.require(principal == _target_principal(state['definition'], order),
                      'The target endpoint must accept the rack')
    transport.require(order['status'] in {'awaiting_acceptance', 'awaiting_reconciled_acceptance'},
                      'A supported handover awaits receiver acceptance')
    receipt = _transport_receipt(queue, _job_id(order))
    rack, endpoint = params['rack_id'], params['target_endpoint']
    transport.require(args['rack_id'] == rack and args['endpoint_id'] == endpoint
                      and queue['rack_placements'][rack] == _endpoint_place(endpoint)
                      and args['manifest'] == order['release']['manifest'] == transport.manifest(queue, rack),
                      'Receiver must confirm the bound rack, endpoint and complete manifest')
    order['acceptance'] = {'kind': 'rack_acceptance', 'rack_id': rack, 'endpoint_id': endpoint,
                           'manifest_sha256': receipt['manifest_sha256'], 'mode': receipt['mode'],
                           'principal': principal, 'request_id': request_id,
                           'evidence': 'synthetic_receiver_acceptance'}


def _confirm_station(state, order, args, principal, request_id, action):
    station = order.get('station')
    transport.require(station is not None and order['status'] == STATION_ACTIONS[action],
                      'Human station is not ready for this confirmation')
    spec = state['definition']['stations'][station['id']]
    transport.require(principal == spec['operator_principal'] and args == _station_arguments(order),
                      'Station confirmation must match its operator, rack and manifest')
    queue = _domain(state)
    transport.require(queue['rack_placements'][args['rack_id']] == _endpoint_place(station['endpoint_id'])
                      and _transport_receipt(queue, order['job_id']) is not None,
                      'Confirmed rack delivery to the assigned station slot required')
    station['evidence'][action] = {'request_id': request_id, 'principal': principal,
                                   'evidence': 'synthetic_station_confirmation'}


def _reduce(state, operation, args, principal, request_id):
    owner = state['definition']['transport_definition']['owner_principal']
    if operation in {'admit', 'request', 'dispatch', 'dispatch_pickup', 'hold', 'reconcile', 'resume'}:
        transport.require(principal == owner, 'Owner principal required')
    if operation in {'admit', 'resume'}:
        _apply(state, operation, args, principal)
        if operation == 'admit' and demand.enabled(state['definition']):
            tips.admit(state)
        if operation == 'resume' and 'tips' in state:
            tips.resume(state)
    elif operation == 'request':
        _request(state, args, principal, request_id)
    elif operation == 'quarantine_box':
        transport.require(principal == owner and demand.enabled(state['definition']), 'PS01 owner required')
        transport.exact(args, 'carrier_id reason evidence', 'quarantine observation')
        transport.reason_text(args['reason'])
        stock = tips._logistics(state)
        cid = transport.ident(args['carrier_id'])
        transport.require(cid in stock['cargo'] and ps.on_deck(stock, cid, demand.STATION)
                          and stock['cargo'][cid]['manifest']['payload_kind'] == 'tip_box', 'PS01 deck box required')
        tips._apply(stock, 'condition', carrier_id=cid, closure=stock['cargo'][cid]['closure'],
                    quality='quarantined', evidence=args['evidence'])
        tips._save(state, stock)
    elif operation in tips.OPERATIONS:
        tips.advance(state, operation, args, principal)
    elif operation == 'result_step':
        results.advance(state, args, principal, request_id)
    else:
        transport.require(operation in ORDER_OPERATIONS, 'Unknown work order operation')
        transport.exact(args, ORDER_OPERATIONS[operation], operation)
        order_id = transport.ident(args['order_id'])
        order = state['orders'].get(order_id)
        transport.require(order is not None, 'Unknown work order')
        transport.require(order['plan']['kind'] in ('routine', 'workflow'), 'Rack operation requires a rack order')
        if operation in returns.OPERATIONS:
            returns.advance(state, order, operation, args, principal, request_id)
        elif operation == 'release':
            _release(state, order, principal, request_id)
        elif operation == 'accept':
            _accept(state, order, args, principal, request_id)
        elif operation in STATION_ACTIONS:
            _confirm_station(state, order, args, principal, request_id, operation)
        elif operation == 'dispatch_pickup':
            transport.require(order['status'] == 'ready_for_pickup', 'Pickup requires a finished manual step')
            release = order['steps']['manual']['output']
            queue = _domain(state)
            place = queue['rack_placements'][release['rack_id']]
            transport.require(place == _endpoint_place(release['source_endpoint'])
                              and transport.manifest(queue, release['rack_id']) == release['manifest'],
                              'Pickup must match the released rack at its station place')
            job_id = _pickup_id(order_id)
            _prepare_job(state, job_id, order['parameters'], order['parameters']['target_endpoint'])
            order['station']['pickup_job_id'] = job_id
            _apply(state, 'mark_dispatched', {'job_id': job_id}, owner)
        else:
            expected = {'dispatch': {'released'}, 'observe': {'transporting'}, 'worker_claim': {'transporting'},
                        'hold': {'released', 'transporting'}, 'reconcile': {'reconciliation_required'}}
            transport.require(order['status'] in expected[operation], 'Work order is not ready for ' + operation)
            bindings = {k: v for k, v in args.items() if k != 'order_id'}
            _apply(state, 'mark_dispatched' if operation == 'dispatch' else operation,
                   {'job_id': _job_id(order), **bindings}, principal)
    queue = _domain(state)
    for order in state['orders'].values():
        if order['plan']['kind'] in ('routine', 'workflow'):
            order['status'], order['steps'] = _projection(queue, order)
    state['resources'] = _resources(state)


class WorkOrders:
    """Durable single-owner pilot with trusted local synthetic principals."""

    def __init__(self, journal, run_id, session=None):
        self.journal, self.run_id, self.session = journal, transport.ident(run_id), session
        state, _ = self._load(verify=True)
        self.plate_demand = demand.enabled(state['definition'])

    def _load(self, *, verify=False):
        state, revision = self.journal.get_current(self.run_id, verify=verify)
        transport.require(state.get('format') == STATE_FORMAT and state.get('run_id') == self.run_id,
                          'Wrong work order root')
        verify_sources(state['definition'])
        _audit(state)
        return state, revision

    @classmethod
    def create(cls, journal, run_id, definition=None):
        transport.ident(run_id)
        if definition is None:
            definition = load_definition()
        elif isinstance(definition, (Path, str)):
            definition = load_definition(definition)
        else:
            verify_sources(definition)
            loaded = load_definition(ROOT / definition['source'])
            transport.require(definition == loaded, 'Work order definition differs from its pinned source')
            definition = loaded
        session = uuid.uuid4().hex
        queue = transport.initial_state(definition['transport_definition'], run_id, session)
        queue.pop('definition')
        state = {'format': STATE_FORMAT, 'mode': 'synthetic_only', 'run_id': run_id, 'definition': definition,
                 'transport': queue, 'orders': {}, 'requests': {}, 'resources': []}
        _audit(state)
        journal.create(run_id, state, immutable_definition=True)
        return cls(journal, run_id, session)

    @classmethod
    def open(cls, journal, run_id, resume=False, *, principal=None, request_id=None):
        transport.require(type(resume) is bool, 'Explicit resume decision required')
        flow = cls(journal, run_id)
        if not resume:
            return flow
        transport.ident(principal)
        request_id = transport.ident(request_id or 'Resume.' + uuid.uuid4().hex)
        before = flow.state
        previous = before['requests'].get(request_id)
        if previous is not None:
            transport.require(previous['operation'] == 'resume' and previous['principal'] == principal
                              and previous['arguments']['session'] == before['transport']['session'],
                              'Resume request conflicts with the current session')
            session = previous['arguments']['session']
        else:
            session = uuid.uuid4().hex
        flow._act('resume', principal, request_id, {'session': session}, resume=True)
        flow.session = session
        flow._restock()
        return flow

    @property
    def state(self):
        return self._load()[0]

    def envelope(self, order_id):
        state = self.state
        order = state['orders'].get(transport.ident(order_id))
        transport.require(order is not None and order['job_id'] is not None, 'A prepared transport step is required')
        return transport.envelope(_domain(state), _job_id(order))

    def _act(self, operation, principal, request_id, args, *, resume=False, retries=0,
             new_only=False, automatic_snapshot=None):
        transport.ident(principal)
        transport.ident(request_id)
        transport.require(isinstance(operation, str), 'Work order operation name required')
        transport.require((operation == 'resume') == resume, 'Use open(resume=True) to replace a session')
        if automatic_snapshot is None:
            if self.plate_demand:
                demand.check_manual(operation, request_id, args)
            state, revision = self._load()
        else:
            state, revision = automatic_snapshot
        if not resume:
            transport.require(self.session is not None and self.session == state['transport']['session'],
                              'Stale or read-only work order session; explicitly resume')
        fingerprint = transport.hashed({'operation': operation, 'arguments': args})
        existing = state['requests'].get(request_id)
        if existing is not None:
            transport.require(existing['principal'] == principal and existing['fingerprint'] == fingerprint
                              and existing['operation'] == operation and existing['arguments'] == args,
                              'Request identity has conflicting arguments or principal')
            if resume:
                transport.require(args['session'] == state['transport']['session'],
                                  'Resume request has been superseded')
            return None if new_only else copy.deepcopy(existing)
        _reduce(state, operation, copy.deepcopy(args), principal, request_id)
        order_id = args.get('order_id')
        record = {'request_id': request_id, 'operation': operation, 'principal': principal,
                  'arguments': args, 'fingerprint': fingerprint, 'committed_revision': revision + 1,
                  'result': {'run_id': self.run_id, 'order_id': order_id,
                             'admitted': state['transport']['admitted'],
                             'order': copy.deepcopy(state['orders'].get(order_id))}}
        state['requests'][request_id] = record
        _audit(state)
        verify_sources(state['definition'])
        try:
            self.journal.append(self.run_id, revision, 'work_order.' + operation,
                                {'request_id': request_id, 'principal': principal, 'arguments': args,
                                 'fingerprint': fingerprint, 'evidence': 'local_synthetic_request'}, state)
        except TaskError:
            # Re-evaluate the lost reservation or the same already collected receipts.
            # Never repeat a dispatch or call a worker on this path.
            if not retries or self.journal.get_current(self.run_id)[1] <= revision:
                raise
            return self._act(operation, principal, request_id, args, retries=retries - 1)
        return copy.deepcopy(record)

    def _restock(self):
        """Post-commit follow-up. Every proposal uses its own snapshot and journal CAS."""
        if not self.plate_demand:
            return
        try:
            conflicts = 0
            while True:
                state, revision = self._load()
                action = demand.automatic_action(state)
                if action is None:
                    return
                operation, key, args = action
                owner = state['definition']['transport_definition']['owner_principal']
                try:
                    self._act(operation, owner, key, args, automatic_snapshot=(state, revision))
                except TaskError:
                    if conflicts >= 3 or self.journal.get_current(self.run_id)[1] <= revision:
                        raise
                    conflicts += 1
        except (TaskError, OSError, sqlite3.Error, RuntimeError) as error:
            # The triggering receipt is already durable. A later write replans from stock.
            logging.getLogger(__name__).warning('Automatic tip orders pending: %s', error)

    def act(self, operation, principal, request_id, **args):
        retryable = operation == 'tip_receipts' or (operation == 'request' and (
            args.get('routine_id') == tips.ID or (self.plate_demand and args.get('routine_id') == 'PreparePlate')))
        record = self._act(operation, principal, request_id, args, retries=3 if retryable else 0)
        self._restock()
        return record

    def advance_tip_mock(self, principal, request_id, *, order_id, step):
        """Only a newly committed dispatch may submit the synthetic handover."""
        if step == 'place':
            state = self.state
            previous = state['requests'].get(transport.ident(request_id))
            if previous:
                transport.require(previous['operation'] == 'tip_receipts'
                                  and previous['arguments']['order_id'] == order_id
                                  and [m['args'].get('observation', {}).get('role')
                                       for m in previous['arguments']['messages']] == list(transport.ROLES[2:]),
                                  'Placement request conflicts with another action')
                messages = previous['arguments']['messages']
            else:
                messages = tips.placement_messages(state, order_id)
            self.act('tip_receipts', principal, request_id, order_id=order_id, messages=messages)
            return
        record = self._act('tip_step', principal, request_id, {'order_id': order_id, 'step': step}, new_only=True)
        if record is None or step == 'cancel':
            self._restock()
            return
        current = self.state
        order = current['orders'][order_id]
        transport.require(self.session == current['transport']['session']
                          and record['result']['order']['job_id'] == order['job_id'], 'Superseded supply transfer')
        messages = tips.mock_messages(current, order_id)
        self.act('tip_receipts', principal, 'TipReceipts.' + transport.hashed(request_id),
                 order_id=order_id, messages=messages)

    def report(self):
        with self.journal._reading():
            state, _ = self._load()
            trace = self.journal.history(self.run_id)
            for event in trace:
                _audit(event['state'])
            held = {resource for resource, owner in self.journal.owners().items() if owner == self.run_id}
            transport.require(held == set(state['resources']), 'Journal reservations differ from the work order root')
            self.journal.audit_material_allocations()
        queue = state['transport']
        return {'format': REPORT_FORMAT, 'mode': 'synthetic_only', 'run_id': self.run_id,
                'orders': state['orders'], 'transport': queue, 'resources': state['resources'],
                **({'tip_supply': tips.report(state)} if 'tips' in state else {}),
                **({'plate_demand': demand.projections(state)} if self.plate_demand and 'tips' in state else {}),
                'passed': bool(state['orders']) and all(row['status'] in {'completed', 'completed_after_reconciliation'}
                                                         for row in state['orders'].values()),
                'event_count': len(trace), 'journal_head_sha256': trace[-1]['sha256'],
                'source_files_sha256': state['definition']['source_files_sha256'],
                'transport_time_s': 0, 'execution_mode': 'teleportation_mock',
                'hardware_executed': False, 'robot_motion_executed': False, 'network_executed': False}
