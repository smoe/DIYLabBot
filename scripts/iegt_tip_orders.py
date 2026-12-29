"""One-box replenishment through the work-order journal and the PS01 reducer."""
from copy import deepcopy

import async_transport_domain as transport
from async_transport_domain import exact, ident, require
import ps01_logistics as ps
from manual_tasks import digest


ID = 'TipBoxReplenishment'
OPERATIONS = ('tip_step', 'tip_receipts', 'tip_reconcile')
STEPS = {'supply': 'Zum Lagerausgang bringen', 'deliver': 'Mit TR01 liefern', 'seat': 'Auf dem Deck platzieren'}
NEXT = {'reserved': 'supply', 'staged': 'deliver', 'delivered': 'seat'}
REDUCER = ps.LogisticsReducer()


def binding(config):
    ref = config['logistics']
    exact(ref, 'source source_sha256', 'tip logistics reference')
    import iegt_tip_store as store
    if ref['source'] == store.SOURCE.relative_to(ps.ROOT).as_posix():
        require(ref['source_sha256'] == digest(store.SOURCE.read_bytes()), 'Tip store revision changed')
        return store.definition(store.SOURCE, logical_receivers=config['logical_receivers'])
    require(ref['source'] == ps.SOURCE.relative_to(ps.ROOT).as_posix()
            and ref['source_sha256'] == digest(ps.SOURCE.read_bytes()), 'Tip logistics revision changed')
    return ps.definition(ps.SOURCE, logical_receivers=config['logical_receivers'], inventory_only=True)


def receivers(binding):
    return sorted({point['lab_id'] for point in binding['topology']['endpoints']}
                  - {binding['source']['supply_station']})


def fields(binding):
    return [{'name': 'station_id', 'label': 'Empfangsstation',
             'options': [{'id': key, 'label': key} for key in receivers(binding)]},
            {'name': 'variant', 'label': 'Spitzengröße',
             'options': [{'id': key, 'label': volume(key)} for key in ps.VARIANTS]}]


def volume(variant):
    return variant.split('_')[1] + ' µl'


def _plan(definition):
    spec = next(row for row in definition['services']['plans'] if row['id'] == ID)
    steps = [{'id': step, 'label': label, 'routine_id': ID, 'routine_version': spec['version']}
             for step, label in STEPS.items()]
    if 'store' in definition['supply']:
        steps[0]['label'] = 'Am Schrank bereitstellen'
    return {**spec, 'kind': 'tip_supply', 'steps': steps}


def _logistics(state):
    return {**state['tips'], 'definition': state['definition']['supply']}


def _apply(stock, operation, *, principal=None, **args):
    owner = stock['definition']['topology']['owner_principal']
    return REDUCER._apply(stock, operation, args, principal or owner)


def _project(stock, order_id):
    demand = stock['demands'][order_id]
    carrier = next(iter(demand['allocations']), None)
    queue = stock['transport']
    jobs = [queue['jobs'][key] for key in demand['allocations'].get(carrier, ())]
    clearance = [queue['jobs'][key] for key in demand.get('clearance_jobs', ())]
    all_jobs = jobs + clearance
    detail = ps.demand_status(stock, demand)
    require(len(jobs) <= len(STEPS), 'Too many tip supply legs')
    status = 'reserved' if carrier else 'waiting_for_stock'
    if detail['status'] == 'cancelled':
        status = 'cancelled'
    elif jobs:
        last = all_jobs[-1]
        if any(job['control'] == 'held' for job in all_jobs):
            status = 'reconciliation_required'
        elif last['phase'] == 'cancelled_reconciled' or (clearance and last['phase'] == 'completed'):
            status = 'cancelled_reconciled'
        elif last['phase'] != 'completed':
            status = 'delivering'
        else:
            status = ('staged', 'delivered', 'completed')[len(jobs) - 1]
            # Quality can change after seating. The three historical handovers remain valid.
            if status == 'completed':
                require(jobs[1]['agent_id'] == 'TR01' and jobs[1]['target_endpoint'] == demand['destination']
                        and last['source_endpoint'] == demand['destination']
                        and last['target_endpoint'].startswith(demand['station'] + '.S'),
                        'Missing PS01 confirmation of the delivered box')
            else:
                require(not detail['held'], 'Unresolved tip shipment')
    steps = {}
    for i, step in enumerate(STEPS):
        output = None
        phase = 'cancelled' if status.startswith('cancelled') else 'pending'
        if i < len(jobs):
            job = jobs[i]
            phase = 'held' if job['control'] == 'held' else job['phase']
            if job['phase'] == 'completed':
                require(set(job['receipts']) == set(transport.ROLES), 'Incomplete supply handover')
                output = {key: deepcopy(job[key]) for key in ('job_id', 'rack_id', 'source_endpoint',
                                                              'target_endpoint', 'manifest_sha256', 'receipts')}
        steps[step] = {'status': phase, 'output': output}
    manifest = stock['cargo'][carrier]['manifest'] if carrier else None
    return {'status': status, 'steps': steps, 'carrier_id': carrier, 'box_id': manifest['payload_id'] if carrier else None,
            'location': deepcopy(queue['rack_placements'][carrier]) if carrier else None,
            'waiting_reason': 'stock_shortage' if status == 'waiting_for_stock' else None,
            'job_id': all_jobs[-1]['job_id'] if all_jobs else None}


def _save(state, stock):
    ps.sync(stock)
    for order_id in stock['demands']:
        state['orders'][order_id].update(_project(stock, order_id))
    state['tips'] = {key: value for key, value in stock.items() if key != 'definition'}


def _allocate(stock, demand):
    ps.allocate_boxes(stock, demand)
    demand['waiting_reason'] = None if demand['allocations'] else 'stock_shortage'


def admit(state):
    stock = ps.initial_state(state['run_id'], state['transport']['session'], state['definition']['supply'])
    _apply(stock, 'admit', evidence='test_fixture')
    _save(state, stock)


def request(state, args, principal, request_id):
    exact(args, 'order_id routine_id station_id variant', 'tip order')
    station = ident(args['station_id'])
    order_id = args['order_id']
    definition = state['definition']
    require(station in receivers(definition['supply']), 'Unknown receiving station')
    if 'tips' not in state:
        admit(state)
    stock = _logistics(state)
    _apply(stock, 'request_tips', demand_id=order_id, station=station, variant=args['variant'], boxes=1,
           reason='One fresh box for the requesting department station')
    _allocate(stock, stock['demands'][order_id])
    state['orders'][order_id] = {'order_id': order_id, 'request_id': request_id, 'requested_by': principal,
                                 'definition_id': definition['id'], 'plan': _plan(definition),
                                 'parameters': {'station_id': station, 'variant': args['variant']}}
    _save(state, stock)


def _free_deck(stock, station):
    occupied = {p.get('endpoint_id') for p in stock['transport']['rack_placements'].values()}
    for job in stock['transport']['jobs'].values():
        if job['phase'] not in transport.TERMINAL or job['control'] == 'held':
            occupied.update((job['source_endpoint'], job['target_endpoint']))
    return [row['id'] for row in stock['definition']['topology']['endpoints']
            if row['lab_id'] == station and row['place_id'].startswith('S') and row['id'] not in occupied]


def _deck(stock, station):
    return next(iter(_free_deck(stock, station)), None)


def dispatch_wait(stock, order):
    """Count each shipment once, including a seat transfer that already owns its target."""
    station = order['parameters']['station_id']
    step = NEXT.get(order['status'])
    if step is None:
        return None
    store = stock['definition']['source']['supply_station']
    queue = stock['transport']
    zones = {store} if step == 'supply' else {station}
    if step == 'deliver':
        zones.add(store)
    if any(use['station'] in zones and use['status'] == 'intended' for use in stock['tip_uses'].values()):
        return 'station_busy'
    target = {'supply': store + '.Outfeed', 'deliver': station + '.InfeedTips'}.get(step)
    if target and any(p.get('endpoint_id') == target for p in queue['rack_placements'].values()):
        return 'outfeed_occupied' if step == 'supply' else 'infeed_occupied'
    for job in queue['jobs'].values():
        if job['phase'] not in transport.TERMINAL or job['control'] == 'held':
            if any(ps.endpoint_station(stock, job[k]) in zones for k in ('source_endpoint', 'target_endpoint')):
                return 'station_busy'
    incoming = 0
    for demand in stock['demands'].values():
        if demand['station'] != station:
            continue
        for jobs in demand['allocations'].values():
            if jobs and len(jobs) < 3 and queue['jobs'][jobs[-1]]['phase'] not in ('cancelled', 'cancelled_reconciled'):
                incoming += 1
    if len(_free_deck(stock, station)) < incoming + (step == 'supply'):
        return 'insufficient_deck_space'
    return None


def _at_reconciled_port(order):
    point = (order['location'] or {}).get('endpoint_id', '')
    return order['status'] == 'cancelled_reconciled' and point.endswith(('.Outfeed', '.InfeedTips'))


def _clear_port(stock, order):
    """Relocate a reconciled box locally, retaining its allocation and all prior receipts."""
    require(_at_reconciled_port(order), 'A reconciled transfer port is required')
    station = ps.endpoint_station(stock, order['location']['endpoint_id'])
    target = _deck(stock, station)
    require(target, 'No free deck position for isolation')
    _apply(stock, 'access', station=station, workspace_clear=True, pipetting_parked=True,
           transfer_parked=True, evidence='test_fixture')
    history = stock['demands'][order['order_id']].setdefault('clearance_jobs', [])
    job = 'Isolate.' + transport.hashed([order['order_id'], len(history)])
    REDUCER._prepare(stock, order['carrier_id'], target, job, mobile=False)
    history.append(job)
    _apply(stock, 'mark_dispatched', job_id=job)


def _dispatch(stock, order, step):
    require(NEXT.get(order['status']) == step, 'Supply order is not ready for this transfer')
    reason = dispatch_wait(stock, order)
    require(not reason, 'Supply transfer unavailable: ' + str(reason))
    station = order['parameters']['station_id']
    supply = stock['definition']['source']['supply_station']
    for point in (supply, station):
        _apply(stock, 'access', station=point, workspace_clear=True, pipetting_parked=True,
               transfer_parked=True, evidence='test_fixture')
    order_id = order['order_id']
    job = 'Tip.' + transport.hashed([order_id, step])
    target = _deck(stock, station)
    require(target, 'No free deck position at the receiving station')
    if step == 'seat':
        _apply(stock, 'transfer', carrier_id=order['carrier_id'], target=target, mobile=False, job_id=job)
        stock['demands'][order_id]['allocations'][order['carrier_id']].append(job)
    else:
        proposal = _apply(stock, 'serve', demand_id=order_id, job_id=job)
        require(proposal['job_id'] == job, 'Supply transfer unavailable: ' + str(proposal.get('waiting_reason')))
    _apply(stock, 'mark_dispatched', job_id=job)


def advance(state, operation, args, principal):
    order_id = ident(args.get('order_id'))
    order = state['orders'].get(order_id)
    require(order and order['plan']['kind'] == 'tip_supply', 'Unknown tip order')
    stock = _logistics(state)
    require(principal == order['requested_by'], 'Supply owner required')
    if operation == 'tip_receipts':
        exact(args, 'order_id messages', 'supply receipts')
        messages = args['messages']
        require(isinstance(messages, list) and 1 <= len(messages) <= 1 + len(transport.ROLES),
                'Explicit supply receipts required')
        demand = stock['demands'][order_id]
        assigned = demand['allocations'].get(order['carrier_id'], []) + demand.get('clearance_jobs', [])
        # A delivery receipt requires custody in a previous committed snapshot.
        manual = stock['definition'].get('store')
        observed = set()
        previous = stock['transport']['jobs']
        for record in messages:
            exact(record, 'operation args principal request_id', 'supply fixture message')
            ident(record['request_id'])
            op, message = record['operation'], record['args']
            # A late contradictory observation must still place the carrier on hold.
            require(isinstance(message, dict) and message.get('job_id') in assigned
                    and (op == 'observe' or (op == 'worker_claim' and order['status'] == 'delivering'
                                             and message['job_id'] == order['job_id'])),
                    'Receipt is outside the assigned transfers')
            exact(message, 'job_id claim' if op == 'worker_claim' else 'job_id observation checks', 'supply message')
            job = previous[message['job_id']]
            if manual and job['agent_id'] == manual['agent_id'] and job['phase'] not in transport.TERMINAL:
                if op == 'observe':
                    role = message['observation'].get('role')
                    pair = transport.ROLES[2:] if job['phase'] == 'in_custody' else transport.ROLES[:2]
                    require(role in pair and role not in observed, 'Confirm collection and placement separately')
                    observed.add(role)
            _apply(stock, op, principal=ident(record['principal']), **message)
        if observed:
            require(observed == set(transport.ROLES[:2]) or observed == set(transport.ROLES[2:]),
                    'One complete manual handover pair required')
    elif operation == 'tip_reconcile':
        exact(args, 'order_id job_id outcome location manifest reason evidence', 'supply reconciliation')
        require(order['status'] == 'reconciliation_required' and args['job_id'] == order['job_id'],
                'Reconciliation requires the held transfer')
        _apply(stock, 'reconcile', **{k: v for k, v in args.items() if k != 'order_id'})
    else:
        exact(args, 'order_id step', 'supply step')
        if args['step'] == 'isolate':
            _clear_port(stock, order)
        elif args['step'] == 'cancel':
            require(order['status'] in ('reserved', 'waiting_for_stock'),
                    'Cancellation requires an undispatched box')
            _apply(stock, 'cancel_demand', demand_id=order_id, reason='Cancelled before dispatch')
            waiting = [row for row in state['orders'].values()
                       if row['order_id'] != order_id and row['status'] == 'waiting_for_stock']
            for row in sorted(waiting, key=lambda row: state['requests'][row['request_id']]['committed_revision']):
                _allocate(stock, stock['demands'][row['order_id']])
        else:
            _dispatch(stock, order, ident(args['step']))
    disposition = _project(stock, order_id)
    if disposition['status'] == 'cancelled_reconciled' and not _at_reconciled_port(disposition):
        _apply(stock, 'condition', carrier_id=disposition['carrier_id'], closure='closed',
               quality='quarantined', evidence='test_fixture')
    _save(state, stock)


def resume(state):
    stock = _logistics(state)
    stock['session'] = state['transport']['session']
    REDUCER._queue(stock, 'resume', {'session': stock['session']})
    stock['access'] = {}
    _save(state, stock)


def audit(state):
    orders = {key: row for key, row in state['orders'].items() if row['plan']['kind'] == 'tip_supply'}
    if 'tips' not in state:
        require(not orders, 'Missing logistics inventory')
        return
    stock = _logistics(state)
    ps.audit(stock)
    require(stock['run_id'] == state['run_id'] and stock['session'] == state['transport']['session']
            and not stock['requests'] and stock['admitted'] and set(orders) == set(stock['demands']),
            'Work orders and supply owner disagree')
    tracked = set()
    for key, order in orders.items():
        demand = stock['demands'][key]
        params = {'station_id': demand['station'], 'variant': demand['variant']}
        request = state['requests'][order['request_id']]['arguments']
        require(request == {'order_id': key, 'routine_id': ID, **params} and order['parameters'] == params
                and order['plan'] == _plan(state['definition']) and demand['boxes'] == 1
                and demand['destination'] == demand['station'] + '.InfeedTips',
                'Supply request binding changed')
        for carrier, jobs in demand['allocations'].items():
            for step, job in zip(STEPS, jobs):
                require(job == 'Tip.' + transport.hashed([key, step]), 'Unexpected supply leg')
                tracked.add(job)
            for index, job in enumerate(demand.get('clearance_jobs', ())):
                row = stock['transport']['jobs'][job]
                require(job == 'Isolate.' + transport.hashed([key, index]) and row['rack_id'] == carrier
                        and row['source_endpoint'].endswith(('.Outfeed', '.InfeedTips'))
                        and stock['transport']['jobs'][jobs[-1]]['phase'] == 'cancelled_reconciled',
                        'Invalid clearance transfer')
                tracked.add(job)
        require(all(order[k] == v for k, v in _project(stock, key).items()), 'Supply projection changed')
    require(tracked == set(stock['transport']['jobs']), 'Unbound supply job')


def mock_messages(state, order_id):
    """Submit only after the dispatch event has committed."""
    order = state['orders'][order_id]
    require(order['status'] == 'delivering', 'A committed active supply dispatch is required')
    stock = _logistics(state)
    return ps.mock_messages(stock, order['job_id'])


def placement_messages(state, order_id):
    order = state['orders'].get(ident(order_id))
    store = state['definition'].get('supply', {}).get('store')
    require(store and order and order['plan']['kind'] == 'tip_supply'
            and order['status'] == 'delivering'
            and order['location'] == {'kind': 'agent', 'agent_id': store['agent_id']},
            'A confirmed pickup by this courier is required')
    return mock_messages(state, order_id)


def summary(order, state=None):
    params, status = order['parameters'], order['status']
    actions = []
    store = state['definition']['supply'].get('store') if state else None
    reason = order['waiting_reason']
    if store:
        reason = reason or dispatch_wait(_logistics(state), order)
        if status == 'reconciliation_required':
            reason = status
        if status == 'delivering' and order['location'].get('agent_id') == store['agent_id']:
            actions.append({'id': 'place', 'label': 'Box abgelegt'})
    if (step := NEXT.get(status)) and not reason:
        label = 'Box entnommen' if store and step == 'supply' else STEPS[step]
        actions.append({'id': step, 'label': label})
    if status in ('waiting_for_stock', 'reserved'):
        actions.append({'id': 'cancel', 'label': 'Stornieren'})
    if _at_reconciled_port(order):
        actions.append({'id': 'isolate', 'label': 'Übergabeplatz räumen und Box sperren'})
    location = order['location'] or {}
    detail = [params['station_id'], volume(params['variant']), order['box_id'] or 'Wartet auf passenden Bestand']
    if status == 'cancelled':
        detail[-1] = 'Storniert'
    if store:
        detail.append(store['compartment'])
    if location:
        detail.append(location.get('endpoint_id') or location.get('agent_id'))
    return {'order_id': order['order_id'], 'plan_label': order['plan']['label'] + '/1', 'status': status,
            'steps': [{**step, 'status': order['steps'][step['id']]['status']} for step in order['plan']['steps']],
            'actions': actions, 'detail': ' · '.join(detail), 'next_step': actions[0]['id'] if actions and actions[0]['id'] != 'cancel' else None,
            'result': order['steps'] if status == 'completed' else None,
            'waiting_reason': reason, **{key: order[key] for key in ('box_id', 'carrier_id', 'location')}}


def report(state):
    stock = _logistics(state)
    available = ps.free_tips if 'store' in stock['definition'] else ps.available_tips
    return {'demands': stock['demands'], 'jobs': stock['transport']['jobs'],
            'placements': stock['transport']['rack_placements'],
            'quarantined': sorted(key for key, row in stock['cargo'].items() if row['quality'] == 'quarantined'),
            'available_tips': {key: available(stock, key) for key in receivers(stock['definition'])}}
