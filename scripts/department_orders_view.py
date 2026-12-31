"""Department scope, station queues and synthetic order actions for both front ends."""
import async_transport_domain as transport
import iegt_plate_demand as demand
import iegt_rack_orders as returns
import iegt_results as results
import iegt_tip_orders as tips
import station_inventory
from async_transport_adapters import HumanTeleportMock, RobotTeleportMock
from manual_tasks import TaskError, digest, encoded
from work_orders import FINISHED, STATION_ACTIONS, _domain, _station_arguments, station_materials, station_slots


NEXT_STEP = {'requested': 'release', 'released': 'transport', 'ready_for_pickup': 'pickup',
             'awaiting_cycle': 'cycle', 'ready_for_return': 'dispatch_return',
             'awaiting_return_receipt': 'receive_return',
             'awaiting_acceptance': 'accept', 'awaiting_reconciled_acceptance': 'accept'}
STEP_OPERATION = {'release': 'release', 'transport': 'dispatch', 'pickup': 'dispatch_pickup', 'accept': 'accept',
                  **{key: key for key in returns.OPERATIONS}}
REQUEST_FIELDS = {'routine_id', 'rack_id', 'station_id', 'variant', 'instrument_id', 'map_id'}


def request_key(department_id, request_id):
    return 'DepartmentWall.' + digest(encoded([department_id, request_id]).encode())


class RequestError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


def owner(state):
    return state['definition']['transport_definition']['owner_principal']


def order_summary(order, state, projections=None):
    plan = order['plan']
    key = order['order_id']
    if (projections is None and (plan['kind'] == 'tip_supply' or demand.is_plate(order))
            and demand.enabled(state['definition'])):
        projections = demand.projections(state)
    if plan['kind'] == 'tip_supply':
        summary = tips.summary(order, state)
        if projections is not None:
            summary['plate_allocations'] = {plate: row['orders'][key] for plate, row in projections.items()
                                            if key in row['orders']}
            if key.startswith(demand.PREFIX):
                summary['actions'] = [action for action in summary['actions'] if action['id'] != 'cancel']
        return summary
    if demand.is_plate(order):
        projection = projections[key]
        return {**demand.summary(order, projection), 'tip_demand': projection}
    if plan['kind'] == 'result':
        return results.summary(order)
    result = {
        'order_id': order['order_id'], 'status': order['status'],
        'plan_label': f"{plan['id']}/{plan['version']}", 'rack_id': order['parameters']['rack_id'],
        'steps': [{'id': step['id'], 'routine_id': step['routine_id'],
                   'routine_version': step['routine_version'], 'status': order['steps'][step['id']]['status']}
                  for step in plan['steps']],
    }
    if station := order.get('station'):
        result['station_id'] = station['id']
    if 'return_trip' in order:
        result['next_step'] = NEXT_STEP.get(order['status'])
        params = order['parameters']
        result['detail'] = (f"{params['rack_id']} · {params['source_endpoint']} → "
                            f"{params['target_endpoint']} → {params['source_endpoint']}")
        if order['acceptance']:
            result['result'] = order['steps']
    return result


def actionable_summary(order, state):
    return {'next_step': NEXT_STEP.get(order['status']), **order_summary(order, state)}


class DepartmentView:
    def __init__(self, state, department_id):
        self.state = state
        self.department_id = department_id
        definition = state['definition']
        departments = {row['id']: row for row in definition['departments']}
        if department_id not in departments or departments[department_id]['kind'] != 'department':
            raise RequestError(404, 'Unknown department')
        self.routines = {(row['id'], row['version']): row for row in definition['routines']}
        self.workflow = definition['workflow']
        release_step = next(step for step in self.workflow['steps'] if step['id'] == 'release')
        self.release = self.routines[(release_step['routine_id'], release_step['routine_version'])]
        self.source_endpoints = departments[self.release['department_id']]['endpoint_ids']
        self.definition = definition
        self.services = definition.get('services', {})

    def owns_order(self, order):
        if order['plan']['kind'] in ('result', 'tip_supply') or 'return_trip' in order:
            return self.department_id == self.services.get('department_id')
        return self.owns_step(order['plan']['steps'])

    def owns_step(self, steps):
        return any(self.routines[(step['routine_id'], step['routine_version'])]['department_id'] == self.department_id
                   for step in steps)

    def active(self):
        return (order for order in self.state['orders'].values() if order['status'] not in FINISHED)

    def plans(self):
        plans = []
        if self.owns_step(self.workflow['steps']):
            plans.append({'routine_id': None, 'label': f"{self.workflow['id']}/{self.workflow['version']}"})
        if self.release['department_id'] == self.department_id:
            plans.append({'routine_id': self.release['id'], 'label': f"{self.release['id']}/{self.release['version']}"})
            if self.definition.get('stations'):
                plans.append({'routine_id': self.definition['station_workflow']['id'],
                              'label': 'Zum betreuten Arbeitsplatz und abholen'})
        if self.department_id == self.services.get('department_id'):
            queue = _domain(self.state)
            fields = {row['routine_id']: row['fields'] for row in results.plans()}
            fields[tips.ID] = tips.fields(self.definition['supply'])
            for name in returns.IDS:
                options = [{'id': rack, 'label': rack} for rack in self.source_racks()
                           if name != 'CentrifugeReturn' or returns.can_cycle(queue, rack)]
                fields[name] = [{'name': 'rack_id', 'label': 'Rack', 'options': options}]
            for spec in self.services['plans']:
                plans.append({'routine_id': spec['id'], 'version': spec['version'],
                              'label': spec['label'], 'fields': fields[spec['id']]})
        return plans

    def source_racks(self):
        reserved = {order['parameters'].get('rack_id') for order in self.active()}
        placements = self.state['transport']['rack_placements']
        return {rack: place['endpoint_id'] for rack, place in sorted(placements.items())
                if rack not in reserved and place['kind'] == 'endpoint' and place['endpoint_id'] in self.source_endpoints}

    def snapshot(self, write_enabled, *, include_finished=False):
        plans = self.plans()
        services_here = self.department_id == self.services.get('department_id')
        projections = None
        if services_here and demand.enabled(self.definition) and 'tips' in self.state:
            projections = demand.projections(self.state)
        orders = [order_summary(order, self.state, projections) for order in self.state['orders'].values()
                  if self.owns_order(order)
                  and (include_finished or order['status'] not in FINISHED
                       or order['plan']['kind'] in ('tip_supply', 'result') or 'return_trip' in order)]
        racks = [{'rack_id': rack, 'label': rack} for rack in self.source_racks()] if plans else []
        options = {'plans': plans, 'racks': racks}
        if self.definition.get('stations'):
            queue = _domain(self.state)
            stations = [station for station in self.definition['stations'].values()
                        if station['department_id'] == self.department_id]
            options['stations'] = [{'id': row['id'], 'label': row['label']} for row in stations]
            for row in racks:
                kinds = {item['kind'] for item in station_materials(queue, row['rack_id'])}
                row['station_ids'] = [spec['id'] for spec in stations if kinds <= set(spec['material_kinds'])]
                if kinds == {'reagent'}:
                    row['label'] += ' · Verbrauchsmaterial'
        snapshot = {'department_id': self.department_id, 'write_enabled': write_enabled, 'orders': orders,
                    'create_options': options}
        if services_here:
            snapshot['inventory'] = station_inventory.department(self.state, projections)
        return snapshot

    def request_arguments(self, body, previous):
        rack_id = body.get('rack_id', self.state['definition']['pilot']['rack_id'])
        routine_id = body.get('routine_id')
        if not any(plan['routine_id'] == routine_id for plan in self.plans()):
            raise RequestError(403, 'The department has no matching work-order plan')
        if routine_id in (tips.ID, *results.IDS):
            return {key: value for key, value in body.items() if key != 'request_id'}
        if set(body) - {'request_id', 'order_id', 'routine_id', 'rack_id', 'station_id'}:
            raise RequestError(400, 'Unexpected fields for a rack order')
        if routine_id == 'HumanStationHandover':
            if 'station_id' not in body:
                raise RequestError(400, 'Select a staffed station')
        parameters = {'order_id': body['order_id'], 'rack_id': rack_id}
        if routine_id is not None:
            parameters['routine_id'] = routine_id
        if 'station_id' in body:
            station = self.definition.get('stations', {}).get(body['station_id'])
            if routine_id not in (None, 'HumanStationHandover') or station is None or station['department_id'] != self.department_id:
                raise RequestError(403, 'The department cannot request this human station')
            parameters['station_id'] = station['id']
        if previous is not None:
            saved = previous['arguments']
            if previous['operation'] != 'request' or {key: value for key, value in saved.items()
                                                      if key not in {'source_endpoint', 'target_endpoint', 'agent_id'}} != parameters:
                raise RequestError(409, 'Request identifier already used for different arguments')
            return saved
        endpoint = self.source_racks().get(rack_id)
        if endpoint is None:
            raise RequestError(409, 'Rack is not available at a compatible source endpoint')
        parameters['source_endpoint'] = endpoint
        if 'station_id' in parameters or routine_id in returns.IDS:
            queue = _domain(self.state)
            accept = self.workflow['steps'][-1]
            destination = self.routines[(accept['routine_id'], accept['routine_version'])]['department_id']
            target = next(row for row in self.definition['departments'] if row['id'] == destination)
            claimed = {order['parameters']['target_endpoint'] for order in self.active()
                       if order['plan']['kind'] == 'workflow'}
            available = [point for point in station_slots(queue, target) if point not in claimed]
            if not available:
                raise RequestError(409, 'No available destination for the station pickup')
            parameters['target_endpoint'] = available[0]
            if 'station_id' in parameters:
                parameters['agent_id'] = next(row['id'] for row in queue['definition']['agents'] if row['kind'] == 'robot')
        return parameters


def station_snapshot(state, station_id, write_enabled):
    """Project the same journal for the work screen and the synthetic dispatcher."""
    spec = state['definition'].get('stations', {}).get(transport.ident(station_id))
    if spec is None:
        raise RequestError(404, 'Unknown human station')
    queue = _domain(state)
    phases = ('incoming', 'awaiting_station_receipt', 'waiting_for_processing', 'processing',
              'ready_for_pickup', 'reconciliation_required', 'cancelled_reconciled')
    groups = {phase: [] for phase in phases}
    action_for = {phase: action for action, phase in STATION_ACTIONS.items()}
    pickup_requests = []
    for order in state['orders'].values():
        work = order.get('station')
        if not work or work['id'] != station_id:
            continue
        rack = order['parameters']['rack_id']
        status = order['status']
        job = queue['jobs'].get(work['pickup_job_id'])
        place = queue['rack_placements'][rack]
        at_station = place.get('endpoint_id') == work['endpoint_id'] and place['kind'] == 'endpoint'
        if status in {'requested', 'released'} or status == 'transporting' and job is None:
            phase = 'incoming'
        elif status == 'transporting' and at_station:
            phase = 'ready_for_pickup'
        elif status == 'cancelled_reconciled':
            if not at_station:
                continue
            # The terminal reconciliation confirms occupancy, never another dispatch.
            phase = 'cancelled_reconciled'
        elif status in groups:
            phase = status
        else:
            continue
        row = {'order_id': order['order_id'], 'rack_id': rack, 'slot_id': work['endpoint_id'],
               'materials': station_materials(queue, rack), 'next_step': action_for.get(status),
               'pickup_dispatched': job is not None and job['phase'] not in transport.TERMINAL}
        groups[phase].append(row)
        if status == 'ready_for_pickup':
            pickup_requests.append({**_station_arguments(order), 'source_endpoint': work['endpoint_id'],
                                    'target_endpoint': order['parameters']['target_endpoint']})
    return {'station_id': spec['id'], 'label': spec['label'], 'write_enabled': write_enabled,
            'inventory': [station_inventory.staffed(state, spec)],
            'available_slots': station_slots(queue, spec), 'queues': groups, 'pickup_requests': pickup_requests}


def advance_station(flow, station_id, args):
    transport.exact(args, 'request_id order_id step', 'human station action')
    step = transport.ident(args['step'])
    transport.require(step in STATION_ACTIONS, 'Unsupported human station action')
    state = flow.state
    order = state['orders'].get(transport.ident(args['order_id']))
    transport.require(order is not None and order.get('station', {}).get('id') == transport.ident(station_id),
                      'Order is outside this human station')
    transport.require(order['release'] is not None, 'Station action needs a manifest')
    spec = state['definition']['stations'][station_id]
    key = 'Station.' + digest(encoded([station_id, transport.ident(args['request_id'])]).encode())
    flow.act(step, spec['operator_principal'], key, **_station_arguments(order))
    current = flow.state
    return {'request_id': args['request_id'], 'order': actionable_summary(current['orders'][order['order_id']], current)}


def advance_order(flow, department_id, args):
    transport.exact(args, 'request_id order_id step', 'synthetic order advance')
    request_id, order_id, step = (transport.ident(args[k]) for k in ('request_id', 'order_id', 'step'))
    state = flow.state
    view = DepartmentView(state, transport.ident(department_id))
    order = state['orders'].get(order_id)
    if order is None or not view.owns_order(order):
        raise TaskError('Order is outside this department')
    key = 'BrowserAdvance.' + digest(encoded([department_id, request_id]).encode())
    if order['plan']['kind'] in ('result', 'tip_supply'):
        if order['plan']['kind'] == 'result':
            flow.act('result_step', owner(state), key, order_id=order_id, step=step)
        else:
            flow.advance_tip_mock(owner(state), key, order_id=order_id, step=step)
        current = flow.state
        return {'request_id': request_id, 'order': actionable_summary(current['orders'][order_id], current)}
    operation = STEP_OPERATION.get(step)
    if operation is None:
        raise TaskError('Unknown browser workflow step')
    previous = state['requests'].get(key)
    if previous is not None:
        if previous['operation'] != operation or previous['arguments']['order_id'] != order_id:
            raise TaskError('Request identifier already used for a different order step')
    else:
        if NEXT_STEP.get(order['status']) != step:
            raise TaskError('Work order is not ready for this step')
        _apply_demo_step(flow, state, order, key, step, operation)
        state = flow.state
    return {'request_id': request_id, 'order': actionable_summary(state['orders'][order_id], state)}


def _apply_demo_step(flow, state, order, key, step, operation):
    order_id = order['order_id']
    if step == 'release':
        endpoint = order['parameters']['source_endpoint']
        source = next(row['principal'] for row in state['definition']['transport_definition']['endpoints'] if row['id'] == endpoint)
        flow.act(operation, source, key, order_id=order_id)
    elif step in {'cycle', 'receive_return'}:
        returns.apply_demo(flow, order, key, operation)
    elif step in {'transport', 'pickup', 'dispatch_return'}:
        flow.act(operation, owner(state), key, order_id=order_id)
        envelope = flow.envelope(order_id)
        adapter = {'human': HumanTeleportMock, 'robot': RobotTeleportMock}[envelope['agent_kind']]
        for record in adapter(envelope['agent_id']).submit(envelope):
            arguments = {name: value for name, value in record['args'].items() if name != 'job_id'}
            flow.act(record['operation'], record['principal'], record['request_id'], order_id=order_id, **arguments)
    else:
        envelope = flow.envelope(order_id)
        flow.act(operation, envelope['target_principal'], key, order_id=order_id,
                 endpoint_id=envelope['target_endpoint'], rack_id=envelope['rack_id'], manifest=envelope['manifest'])
