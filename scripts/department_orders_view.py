"""Department scope and order projections shared by the synthetic front ends."""
from manual_tasks import digest, encoded
from work_orders import FINISHED


def request_key(department_id, request_id):
    return 'DepartmentWall.' + digest(encoded([department_id, request_id]).encode())


class RequestError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


def owner(state):
    return state['definition']['transport_definition']['owner_principal']


def order_summary(order):
    plan = order['plan']
    return {
        'order_id': order['order_id'], 'status': order['status'],
        'plan_label': f"{plan['id']}/{plan['version']}", 'rack_id': order['parameters']['rack_id'],
        'steps': [{'id': step['id'], 'routine_id': step['routine_id'],
                   'routine_version': step['routine_version'], 'status': order['steps'][step['id']]['status']}
                  for step in plan['steps']],
    }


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
        return plans

    def source_racks(self):
        reserved = {order['parameters']['rack_id'] for order in self.active()}
        placements = self.state['transport']['rack_placements']
        return {rack: place['endpoint_id'] for rack, place in sorted(placements.items())
                if rack not in reserved and place['kind'] == 'endpoint' and place['endpoint_id'] in self.source_endpoints}

    def snapshot(self, write_enabled, *, include_finished=False):
        plans = self.plans()
        orders = self.state['orders'].values() if include_finished else self.active()
        orders = [order_summary(order) for order in orders if self.owns_step(order['plan']['steps'])]
        return {'department_id': self.department_id, 'write_enabled': write_enabled, 'orders': orders,
                'create_options': {'plans': plans, 'racks': [{'rack_id': rack, 'label': rack}
                                                               for rack in self.source_racks()] if plans else []}}

    def request_arguments(self, body, previous):
        rack_id = body.get('rack_id', self.state['definition']['pilot']['rack_id'])
        routine_id = body.get('routine_id')
        if not any(plan['routine_id'] == routine_id for plan in self.plans()):
            raise RequestError(403, 'The department has no matching work-order plan')
        parameters = {'order_id': body['order_id'], 'rack_id': rack_id}
        if routine_id is not None:
            parameters['routine_id'] = routine_id
        if previous is not None:
            saved = previous['arguments']
            if previous['operation'] != 'request' or {key: value for key, value in saved.items()
                                                      if key != 'source_endpoint'} != parameters:
                raise RequestError(409, 'Request identifier already used for different arguments')
            return saved
        endpoint = self.source_racks().get(rack_id)
        if endpoint is None:
            raise RequestError(409, 'Rack is not available at a compatible source endpoint')
        return {**parameters, 'source_endpoint': endpoint}
