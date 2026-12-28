"""Journal synthetic Lab 3.003 playback separately from transport inventory."""
from pathlib import Path

from async_transport_domain import _json, exact, ident, reason_text, require
from manual_tasks import digest, encoded


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'model/lab3003-transport.protocol.json'
RUN_ID = 'BrowserLab3003Orders'
STEPS = ('load', 'cycle', 'return', 'drive')


def load_protocol():
    """Verify the browser's protocol and its direct inputs without loading CAD."""
    raw = SOURCE.read_bytes()
    protocol = _json(raw)
    exact(protocol, 'format id version mode department_id label sources steps', 'laboratory protocol')
    require(protocol['format'] == 'solidcraftbot.lab3003-transport/1'
            and protocol['id'] == 'Lab3003.TR01.CF01' and protocol['mode'] == 'synthetic_only'
            and type(protocol['version']) is int and protocol['version'] == 1
            and protocol['department_id'] == 'IEGT', 'Unsupported laboratory protocol revision')
    reason_text(protocol['label'])
    steps = protocol['steps']
    require(isinstance(steps, list) and len(steps) == len(STEPS), 'Incomplete laboratory protocol')
    for step, expected in zip(steps, STEPS):
        exact(step, 'id label', 'laboratory step')
        require(step['id'] == expected, 'Unexpected laboratory step order')
        reason_text(step['label'])

    pins = {SOURCE.relative_to(ROOT).as_posix(): digest(raw)}
    exact(protocol['sources'], 'cycle lap', 'laboratory sources')

    def read(name, path, source_format):
        ref = protocol['sources'][name]
        exact(ref, 'source source_sha256', 'laboratory reference')
        require(ref['source'] == path, 'Unexpected laboratory source')
        content = (ROOT / path).read_bytes()
        pins[path] = digest(content)
        require(pins[path] == ref['source_sha256'], 'Laboratory source changed: ' + path)
        data = _json(content)
        require(isinstance(data, dict) and data.get('format') == source_format
                and data.get('laboratory_id') == 'Lab3003',
                'Wrong laboratory source revision')
        return data

    cycle = read('cycle', 'model/lab3003-cf01-cycle.shared.json', 'solidcraftbot.lab3003-cf01-cycle/1')
    lap = read('lap', 'model/lab3003-tr01-return-lap.motion.json', 'solidcraftbot.lab3003-tr01-return-lap/1')
    require(lap.get('cover_required') is True, 'Laboratory departure requires a cover')
    require(isinstance(cycle.get('samples'), list) and all(isinstance(row, dict) for row in cycle['samples']),
            'Laboratory sample list required')
    tubes = [ident(row.get('id')) for row in cycle['samples']]
    require(len(tubes) == len(set(tubes)) == 2, 'Expected two distinct laboratory tubes')
    return {**protocol, 'tube_ids': tubes, 'source_files_sha256': pins}


class LabOrders:
    def __init__(self, journal, *, create):
        self.journal = journal
        self.protocol = load_protocol()
        if create:
            journal.create(RUN_ID, {'definition': self.protocol, 'orders': {}, 'requests': {}, 'resources': []},
                           immutable_definition=True)
        else:
            state, _ = journal.state(RUN_ID)
            require(state['definition'] == self.protocol, 'Laboratory protocol differs from the saved revision')
        tubes = self.protocol['tube_ids']
        self.evidence = {'load': {'seated': tubes}, 'cycle': {'standstill': True},
                         'return': {'returned': tubes[::-1], 'cover_on': True}, 'drive': {'docked': True}}

    @property
    def state(self):
        state, _ = self.journal.get_current(RUN_ID)
        return state

    def _summary(self, order_id, order):
        status = order['status']
        steps = []
        for index, row in enumerate(self.protocol['steps']):
            step_status = 'pending'
            if index < order['done']:
                step_status = 'completed'
            elif status == 'cancelled':
                step_status = 'cancelled'
            elif index == order['done'] and status == 'running':
                step_status = 'running'
            steps.append({**row, 'routine_id': row['id'], 'routine_version': self.protocol['version'],
                          'status': step_status})
        return {'order_id': order_id, 'plan_label': self.protocol['label'], 'protocol': True,
                'status': status, 'steps': steps, 'next_step': 'start' if status == 'requested' else None}

    def include_in(self, snapshot):
        if snapshot['department_id'] == self.protocol['department_id']:
            snapshot['create_options']['plans'].append({
                'routine_id': self.protocol['id'], 'label': self.protocol['label'], 'protocol': True})
            snapshot['orders'].extend(self._summary(key, row) for key, row in self.state['orders'].items())

    def act(self, department_id, args, *, request=False):
        require(department_id == self.protocol['department_id'], 'Laboratory order is outside this department')
        step = 'request' if request else ident(args.get('step'))
        if request:
            exact(args, 'order_id request_id routine_id', 'laboratory request')
            require(args['routine_id'] == self.protocol['id'], 'Unknown laboratory protocol')
        else:
            fields = 'order_id request_id step'
            if step in self.evidence:
                fields += ' evidence'
            exact(args, fields, 'laboratory advance')
        order_id, request_id = ident(args['order_id']), ident(args['request_id'])
        state, revision = self.journal.get_current(RUN_ID, verify=step == 'drive')
        orders = state['orders']
        previous = state['requests'].get(request_id)
        if previous is not None:
            require(encoded(previous) == encoded(args), 'Conflicting laboratory request identifier')
        else:
            if request:
                require(order_id not in orders, 'Order identity already exists')
                require(all(row['status'] in ('completed', 'cancelled') for row in orders.values()),
                        'Another laboratory order is active')
                orders[order_id] = {'status': 'requested', 'done': 0}
            else:
                require(order_id in orders, 'Unknown laboratory order')
                self._advance(orders[order_id], step, args)
            state['requests'][request_id] = args
            self.journal.append(RUN_ID, revision, 'simulation.' + step, args, state)
        return {'request_id': request_id, 'order': self._summary(order_id, orders[order_id])}

    def _advance(self, order, step, args):
        if step == 'cancel':
            require(order['status'] in ('requested', 'running'), 'Laboratory order is already finished')
            order['status'] = 'cancelled'
        elif step == 'start':
            require(order['status'] == 'requested', 'Laboratory order is not awaiting start')
            order['status'] = 'running'
        else:
            require(order['status'] == 'running' and step == STEPS[order['done']],
                    'Laboratory order is not ready for this step')
            require(encoded(args['evidence']) == encoded(self.evidence[step]),
                    'Incorrect simulation evidence for ' + step)
            order['done'] += 1
            if order['done'] == len(STEPS):
                order['status'] = 'completed'
