"""IEGT return trips over the pilot's existing T1 rack and custody ledger."""
from pathlib import Path

import async_transport_domain as transport
from manual_tasks import encoded


IDS = ('ReturnRack', 'CentrifugeReturn')
OPERATIONS = {
    'cycle': 'order_id observation',
    'dispatch_return': 'order_id',
    'receive_return': 'order_id rack_id endpoint_id manifest',
}
CYCLE = Path(__file__).resolve().parents[1] / 'model/lab3003-cf01-cycle.shared.json'


def plan(definition, routine_id):
    binding = next((row for row in definition.get('services', {}).get('plans', []) if row['id'] == routine_id), None)
    transport.require(binding is not None, 'Unbound return service')
    release, transport_step, accept = definition['workflow']['steps']
    steps = [release, transport_step, accept]
    if routine_id == 'CentrifugeReturn':
        steps.append({'id': 'cycle', 'routine_id': 'ConfirmCentrifuge', 'routine_version': 1,
                      'input_from': {'acceptance': 'accept.acceptance'}})
    steps.extend([
        {**transport_step, 'id': 'return', 'input_from': {
            'release': 'cycle.release' if routine_id == 'CentrifugeReturn' else 'accept.release',
            'target_endpoint': 'order.source_endpoint', 'agent_id': 'order.agent_id'}},
        {**accept, 'id': 'receive_return', 'input_from': {'receipt': 'return.receipt'}},
    ])
    return {'kind': 'workflow', 'id': routine_id, 'version': binding['version'], 'steps': steps}


def can_cycle(queue, rack_id):
    slots = transport.manifest(queue, rack_id)
    return len(slots) == 2 and all(queue['inventory']['materials'][m['material_id']]['kind'] == 'sample'
                                   for slot in slots for m in slot['materials'])


def initialize(queue, order):
    if order['plan']['id'] == 'CentrifugeReturn':
        transport.require(can_cycle(queue, order['parameters']['rack_id']),
                          'The synthetic cycle requires exactly two sample vessels')
    order['return_trip'] = {'job_id': None, 'dispatch_id': None, 'cycle': None, 'receipt': None}


def holds(state):
    """Keep the original handover place reserved between the two T1 jobs."""
    from work_orders import FINISHED

    return [transport._place_key(state['definition']['transport_definition'], order['parameters']['source_endpoint'])
            for order in state['orders'].values() if 'return_trip' in order and order['status'] not in FINISHED]


def confirmation(order):
    """Bind the simulated station attestation to the released identities and original slots."""
    fixture = transport._json(CYCLE.read_bytes())
    samples = fixture['samples']
    transport.require(fixture['format'] == 'solidcraftbot.lab3003-cf01-cycle/1'
                      and fixture['laboratory_id'] == 'Lab3003' and len(samples) == 2
                      and len({row['slot'] for row in samples}) == 2,
                      'Two distinct synthetic rotor positions required')
    manifest = order['release']['manifest']
    return {'order_id': order['order_id'], 'rack_id': order['parameters']['rack_id'],
            'endpoint_id': order['parameters']['target_endpoint'],
            'loaded': [{'vessel_id': row['vessel_id'], 'rotor_slot': sample['slot']}
                       for row, sample in zip(manifest, samples, strict=True)],
            'cycle_completed': True, 'standstill': True, 'returned': manifest,
            'evidence': 'synthetic_station_confirmation'}


def projection(queue, order):
    from work_orders import _leg, _projection

    trip = order['return_trip']
    status, steps = _projection(queue, {key: value for key, value in order.items() if key != 'return_trip'})
    if order['acceptance']:
        status = 'ready_for_return'
    if order['plan']['id'] == 'CentrifugeReturn':
        if order['acceptance'] and not trip['cycle']:
            status = 'awaiting_cycle'
        cycle_status = 'completed' if trip['cycle'] else 'ready' if order['acceptance'] else 'pending'
        steps['cycle'] = {'status': cycle_status, 'output': trip['cycle']}
    if status == 'ready_for_return':
        # A preordered return is released by acceptance or by the later station confirmation.
        source = steps['cycle' if trip['cycle'] else 'accept']
        confirmed = source['output']
        release = {**order['release'], 'request_id': confirmed['request_id'],
                   'principal': confirmed['principal'], 'source_endpoint': order['parameters']['target_endpoint'],
                   'evidence': 'synthetic_return_release'}
        source['output'] = {**confirmed, 'release': release}
    transfer, receipt = 'ready' if status == 'ready_for_return' else 'pending', None
    if trip['job_id']:
        status, transfer, receipt = _leg(queue, trip['job_id'])
        if receipt:
            status = 'awaiting_return_receipt'
            if trip['receipt']:
                recovered = 'reconciled_delivery' in {order['acceptance']['mode'], receipt['mode']}
                status = 'completed_after_reconciliation' if recovered else 'completed'
    steps['return'] = {'status': transfer, 'output': receipt}
    steps['receive_return'] = {'status': 'completed' if trip['receipt'] else 'ready' if receipt else 'pending',
                               'output': trip['receipt']}
    return status, steps


def _return_id(order):
    return 'RackReturn.' + transport.hashed(order['order_id'])


def _confirmed_at_station(queue, order):
    params = order['parameters']
    rack = params['rack_id']
    transport.require(queue['rack_placements'][rack] == {'kind': 'endpoint', 'endpoint_id': params['target_endpoint']}
                      and transport.manifest(queue, rack) == order['release']['manifest'],
                      'The accepted rack must remain at its confirmed destination')


def advance(state, order, operation, args, principal, request_id):
    from work_orders import _accept, _apply, _domain, _leg, _prepare_job, _target_principal

    transport.require('return_trip' in order, 'Return workflow required')
    trip, queue = order['return_trip'], _domain(state)
    params = order['parameters']
    if operation == 'cycle':
        transport.require(order['status'] == 'awaiting_cycle'
                          and principal == _target_principal(state['definition'], order)
                          and encoded(args['observation']) == encoded(confirmation(order)),
                          'Expected a matching station cycle, standstill and original rack slots')
        _confirmed_at_station(queue, order)
        trip['cycle'] = {'request_id': request_id, 'principal': principal, 'observation': args['observation']}
    elif operation == 'dispatch_return':
        transport.require(order['status'] == 'ready_for_return' and principal == queue['definition']['owner_principal'],
                          'Only the owner can dispatch a confirmed return')
        _confirmed_at_station(queue, order)
        job = trip['job_id'] = _return_id(order)
        trip['dispatch_id'] = request_id
        _prepare_job(state, job, params, params['source_endpoint'])
        _apply(state, 'mark_dispatched', {'job_id': job}, principal)
    else:
        transport.require(order['status'] == 'awaiting_return_receipt', 'Return delivery must be confirmed first')
        # Use the same receiver and manifest checks in the opposite direction.
        inbound = {**order, 'status': _leg(queue, trip['job_id'])[0],
                   'parameters': {**params, 'target_endpoint': params['source_endpoint']}}
        _accept(state, inbound, args, principal, request_id)
        trip['receipt'] = inbound['acceptance']


def audit(state, queue, order):
    from work_orders import _check_job, _request_binding, _source_principal, _target_principal, _transport_receipt

    trip = order['return_trip']
    transport.exact(trip, 'job_id dispatch_id cycle receipt', 'rack return')
    params, order_id = order['parameters'], order['order_id']
    definition = state['definition']
    requests = state['requests']
    request = requests[order['request_id']]['arguments']
    requires_cycle = order['plan']['id'] == 'CentrifugeReturn'
    transport.require(order['plan']['id'] in IDS and request.get('routine_id') == order['plan']['id']
                      and {k: request.get(k, default) for k, default in definition['pilot'].items()} == params
                      and (not requires_cycle or can_cycle(queue, params['rack_id'])),
                      'Rack service differs from its request')
    if not order['acceptance']:
        transport.require(all(value is None for value in trip.values()), 'Return requires outbound acceptance')
        return set()
    if trip['job_id'] is None:
        transport.require(trip['dispatch_id'] is None and trip['receipt'] is None, 'Unexpected return evidence')
        _confirmed_at_station(queue, order)
    target_principal = _target_principal(definition, order)
    if cycle := trip['cycle']:
        _request_binding(state, cycle['request_id'], 'cycle', order_id, target_principal)
        observed = requests[cycle['request_id']]['arguments']['observation']
        transport.require(requires_cycle and cycle['principal'] == target_principal
                          and encoded(cycle['observation']) == encoded(observed) == encoded(confirmation(order)),
                          'Station evidence differs from the original rack and cycle')
    if trip['job_id'] is not None:
        transport.require(trip['job_id'] == _return_id(order) and (not requires_cycle or trip['cycle']),
                          'Return needs its own job and all prerequisite evidence')
        _request_binding(state, trip['dispatch_id'], 'dispatch_return', order_id, queue['definition']['owner_principal'])
        _check_job(queue, order, trip['job_id'], params['target_endpoint'], params['source_endpoint'])
    # Historical receipts bind a handover, not the current location after a later job.
    for action, accepted, job, endpoint, principal in (
            ('accept', order['acceptance'], order['job_id'], params['target_endpoint'], target_principal),
            ('receive_return', trip['receipt'], trip['job_id'], params['source_endpoint'],
             _source_principal(definition, order))):
        if accepted is None:
            continue
        _request_binding(state, accepted['request_id'], action, order_id, principal)
        args = requests[accepted['request_id']]['arguments']
        receipt = _transport_receipt(queue, job)
        transport.require(receipt is not None and accepted['principal'] == principal
                          and args['endpoint_id'] == accepted['endpoint_id'] == endpoint
                          and args['rack_id'] == accepted['rack_id'] == params['rack_id']
                          and encoded(args['manifest']) == encoded(order['release']['manifest'])
                          and accepted['manifest_sha256'] == receipt['manifest_sha256']
                          and accepted['mode'] == receipt['mode'], 'Return workflow acceptance differs from delivery')
    chronology = [order['request_id'], order['release']['request_id'], order['acceptance']['request_id'],
                  trip['cycle'] and trip['cycle']['request_id'], trip['dispatch_id'],
                  trip['receipt'] and trip['receipt']['request_id']]
    revisions = [requests[key]['committed_revision'] for key in chronology if key is not None]
    transport.require(revisions == sorted(set(revisions)), 'Out-of-order rack return evidence')
    return {trip['job_id']} if trip['job_id'] else set()


def apply_demo(flow, order, key, operation):
    envelope = flow.envelope(order['order_id'])
    if operation == 'cycle':
        flow.act(operation, envelope['target_principal'], key, order_id=order['order_id'],
                 observation=confirmation(order))
    else:
        flow.act(operation, envelope['target_principal'], key, order_id=order['order_id'],
                 rack_id=envelope['rack_id'], endpoint_id=envelope['target_endpoint'], manifest=envelope['manifest'])
