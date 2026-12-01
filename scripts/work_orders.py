"""Local synthetic work orders over the existing T1 inventory and journal."""
import copy
from pathlib import Path
import uuid

import async_transport_domain as transport
from work_order_sources import ROOT, load_definition, verify_sources


STATE_FORMAT = 'solidcraftbot.work-order-state/1'
REPORT_FORMAT = 'solidcraftbot.work-order-report/1'
FINISHED = {'completed', 'completed_after_reconciliation', 'cancelled_reconciled'}
RECOVERY_ROLES = set(transport.ROLES[:3])
ORDER_OPERATIONS = {
    'release': 'order_id',
    'dispatch': 'order_id',
    'worker_claim': 'order_id claim',
    'observe': 'order_id observation',
    'hold': 'order_id reason',
    'reconcile': 'order_id outcome location manifest reason',
    'accept': 'order_id endpoint_id rack_id manifest',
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


def _plan(definition, routine_id):
    workflow = definition['workflow']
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


def _transport_receipt(queue, order):
    job = queue['jobs'].get(order['job_id'])
    if job is None or job['control'] != 'active':
        return None
    mode, disposition = None, None
    if job['phase'] == 'completed':
        mode = 'normal_delivery'
    elif job['phase'] == 'cancelled_reconciled':
        latest = job['reconciliations'][-1]
        if (latest['outcome'] == 'performed'
                and latest['location'] == _endpoint_place(order['parameters']['target_endpoint'])
                and set(job['receipts']) == RECOVERY_ROLES
                and queue['outbox'].get(job['job_id'], {}).get('status') == 'uncertain'):
            mode, disposition = 'reconciled_delivery', latest
    if mode is None:
        return None
    return {'kind': 'rack_transfer_receipt', 'mode': mode, 'job_id': job['job_id'],
            'rack_id': job['rack_id'], 'target_endpoint': job['target_endpoint'],
            'manifest_sha256': job['manifest_sha256'], 'role_receipts': copy.deepcopy(job['receipts']),
            'owner_reconciliation': copy.deepcopy(disposition)}


def _projection(queue, order):
    release = order['release']
    job = queue['jobs'].get(order['job_id'])
    receipt = _transport_receipt(queue, order)
    acceptance = order['acceptance']
    steps = {'release': {'status': 'completed' if release is not None else 'pending', 'output': release}}
    if order['plan']['kind'] == 'routine':
        return ('completed' if release is not None else 'requested'), steps
    if job is None:
        status, transfer, receive = 'requested', 'pending', 'pending'
    elif job['control'] == 'held':
        status, transfer, receive = 'reconciliation_required', 'held', 'pending'
    elif receipt is not None:
        recovered = receipt['mode'] == 'reconciled_delivery'
        status = ('completed_after_reconciliation' if recovered else 'completed') if acceptance else (
            'awaiting_reconciled_acceptance' if recovered else 'awaiting_acceptance')
        transfer, receive = ('reconciled' if recovered else 'completed'), ('completed' if acceptance else 'ready')
    elif job['phase'] in transport.TERMINAL:
        status, transfer, receive = 'cancelled_reconciled', 'closed_without_delivery', 'pending'
    elif queue['outbox'][order['job_id']]['status'] == 'pending':
        status, transfer, receive = 'released', 'reserved', 'pending'
    else:
        status, transfer, receive = 'transporting', 'in_progress', 'pending'
    steps.update(transport={'status': transfer, 'output': receipt},
                 accept={'status': receive, 'output': acceptance})
    return status, steps


def _request_binding(state, request_id, operation, order_id, principal):
    record = state['requests'].get(request_id)
    transport.require(record is not None and record['operation'] == operation
                      and record['arguments']['order_id'] == order_id and record['principal'] == principal,
                      'Order evidence has no matching request')


def _audit(state):
    transport.exact(state, 'format mode run_id definition transport orders requests resources', 'work order state')
    transport.require(state['format'] == STATE_FORMAT and state['mode'] == 'synthetic_only',
                      'A synthetic work order root is required')
    queue = _domain(state)
    transport.audit(queue)
    transport.require(queue['run_id'] == state['run_id'] and queue['resources'] == state['resources'],
                      'Transport must share the root identity and resource projection')
    transport.require(not queue['requests'], 'Only the root may record work order requests')
    jobs, unfinished_racks = set(), set()
    definition = state['definition']
    for order_id, order in state['orders'].items():
        transport.exact(order, 'order_id parameters plan request_id requested_by definition_id status steps job_id release acceptance',
                        'work order')
        transport.require(order['order_id'] == order_id and order['definition_id'] == definition['id']
                          and order['requested_by'] == queue['definition']['owner_principal'],
                          'Work order owner or definition binding changed')
        _request_binding(state, order['request_id'], 'request', order_id, order['requested_by'])
        transport.require(order['parameters'] == _parameters(definition, order['parameters']),
                          'Work order parameter binding changed')
        regime = order['plan']
        transport.require(regime == _plan(definition, regime['id'] if regime['kind'] == 'routine' else None),
                          'Work order routine revisions changed')
        expected_job = order_id if regime['kind'] == 'workflow' and order['release'] is not None else None
        transport.require(order['job_id'] == expected_job, 'Work order transport binding changed')
        params = order['parameters']
        if expected_job is not None:
            job = queue['jobs'].get(expected_job)
            transport.require(job is not None and all(job[k] == v for k, v in params.items())
                              and job['manifest'] == order['release']['manifest'],
                              'Transport job differs from the released rack')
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
        if order['acceptance'] is not None:
            acceptance = order['acceptance']
            _request_binding(state, acceptance['request_id'], 'accept', order_id, acceptance['principal'])
            receipt = _transport_receipt(queue, order)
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
    allowed = {'order_id', 'routine_id', *definition['pilot']}
    transport.require('order_id' in args and set(args) <= allowed, 'Invalid work order request fields')
    order_id = transport.ident(args['order_id'])
    transport.require(queue['admitted'], 'Admit the synthetic fixture before requesting work')
    transport.require(order_id not in state['orders'], 'Order identity already exists')
    if 'routine_id' in args:
        transport.ident(args['routine_id'])
    parameters = _parameters(definition, {k: v for k, v in args.items() if k in definition['pilot']})
    rack = parameters['rack_id']
    transport.require(queue['rack_placements'].get(rack) == _endpoint_place(parameters['source_endpoint']),
                      'Rack is not at the requested source')
    transport.require(not any(row['status'] not in FINISHED and row['parameters']['rack_id'] == rack
                              for row in state['orders'].values()), 'Rack already has an outstanding order')
    state['orders'][order_id] = {'order_id': order_id, 'parameters': parameters,
                                'plan': _plan(definition, args.get('routine_id')),
                                'request_id': request_id, 'requested_by': principal,
                                'definition_id': definition['id'], 'job_id': None,
                                'release': None, 'acceptance': None}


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
        owner = queue['definition']['owner_principal']
        _apply(state, 'request', {'job_id': job_id, 'rack_id': rack, 'target_endpoint': params['target_endpoint'],
                                  'agent_id': params['agent_id']}, owner)
        _apply(state, 'reserve', {'job_id': job_id}, owner)
        _apply(state, 'prepare', {'job_id': job_id}, owner)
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
    receipt = _transport_receipt(queue, order)
    rack, endpoint = params['rack_id'], params['target_endpoint']
    transport.require(args['rack_id'] == rack and args['endpoint_id'] == endpoint
                      and queue['rack_placements'][rack] == _endpoint_place(endpoint)
                      and args['manifest'] == order['release']['manifest'] == transport.manifest(queue, rack),
                      'Receiver must confirm the bound rack, endpoint and complete manifest')
    order['acceptance'] = {'kind': 'rack_acceptance', 'rack_id': rack, 'endpoint_id': endpoint,
                           'manifest_sha256': receipt['manifest_sha256'], 'mode': receipt['mode'],
                           'principal': principal, 'request_id': request_id,
                           'evidence': 'synthetic_receiver_acceptance'}


def _reduce(state, operation, args, principal, request_id):
    owner = state['definition']['transport_definition']['owner_principal']
    if operation in {'admit', 'request', 'dispatch', 'hold', 'reconcile', 'resume'}:
        transport.require(principal == owner, 'Owner principal required')
    if operation in {'admit', 'resume'}:
        _apply(state, operation, args, principal)
    elif operation == 'request':
        _request(state, args, principal, request_id)
    else:
        transport.require(operation in ORDER_OPERATIONS, 'Unknown work order operation')
        transport.exact(args, ORDER_OPERATIONS[operation], operation)
        order_id = transport.ident(args['order_id'])
        order = state['orders'].get(order_id)
        transport.require(order is not None, 'Unknown work order')
        if operation == 'release':
            _release(state, order, principal, request_id)
        elif operation == 'accept':
            _accept(state, order, args, principal, request_id)
        else:
            expected = {'dispatch': {'released'}, 'observe': {'transporting'}, 'worker_claim': {'transporting'},
                        'hold': {'released', 'transporting'}, 'reconcile': {'reconciliation_required'}}
            transport.require(order['status'] in expected[operation], 'Work order is not ready for ' + operation)
            bindings = {k: v for k, v in args.items() if k != 'order_id'}
            _apply(state, 'mark_dispatched' if operation == 'dispatch' else operation,
                   {'job_id': order['job_id'], **bindings}, principal)
    queue = _domain(state)
    for order in state['orders'].values():
        order['status'], order['steps'] = _projection(queue, order)


class WorkOrders:
    """Durable single-owner pilot with trusted local synthetic principals."""

    def __init__(self, journal, run_id, session=None):
        self.journal, self.run_id, self.session = journal, transport.ident(run_id), session
        self._load(verify=True)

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
        return flow

    @property
    def state(self):
        return self._load()[0]

    def envelope(self, order_id):
        state = self.state
        order = state['orders'].get(transport.ident(order_id))
        transport.require(order is not None and order['job_id'] is not None, 'A prepared transport step is required')
        return transport.envelope(_domain(state), order['job_id'])

    def _act(self, operation, principal, request_id, args, *, resume=False):
        transport.ident(principal)
        transport.ident(request_id)
        transport.require(isinstance(operation, str), 'Work order operation name required')
        transport.require((operation == 'resume') == resume, 'Use open(resume=True) to replace a session')
        state, revision = self._load()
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
            return copy.deepcopy(existing)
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
        self.journal.append(self.run_id, revision, 'work_order.' + operation,
                            {'request_id': request_id, 'principal': principal, 'arguments': args,
                             'fingerprint': fingerprint, 'evidence': 'local_synthetic_request'}, state)
        return copy.deepcopy(record)

    def act(self, operation, principal, request_id, **args):
        return self._act(operation, principal, request_id, args)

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
                'passed': bool(state['orders']) and all(row['status'] in {'completed', 'completed_after_reconciliation'}
                                                         for row in state['orders'].values()),
                'event_count': len(trace), 'journal_head_sha256': trace[-1]['sha256'],
                'source_files_sha256': state['definition']['source_files_sha256'],
                'transport_time_s': 0, 'execution_mode': 'teleportation_mock',
                'hardware_executed': False, 'robot_motion_executed': False, 'network_executed': False}
