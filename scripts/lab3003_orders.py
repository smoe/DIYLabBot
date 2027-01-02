"""Journal synthetic Lab 3.003 playback separately from transport inventory."""
import math
from pathlib import Path

from async_transport_domain import _json, exact, ident, reason_text, require
from manual_tasks import digest, encoded


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'model/lab3003-transport.protocol.json'
FLEET_SOURCE = ROOT / 'model/lab3003-fleet.protocol.json'
FLEET_ID = 'Lab3003.L01.Fleet'
RUN_ID = 'BrowserLab3003Orders'
STEPS = ('load', 'cycle', 'return', 'drive')
FLEET_STEPS = ('load', 'arrive', 'unload')


def _read_protocol(path, source_format, routine_id, step_ids, extra_fields=()):
    raw = path.read_bytes()
    protocol = _json(raw)
    exact(protocol, ('format', 'id', 'version', 'mode', 'department_id', 'label', 'sources', 'steps', *extra_fields),
          'laboratory protocol')
    require(protocol['format'] == source_format
            and protocol['id'] == routine_id and protocol['mode'] == 'synthetic_only'
            and type(protocol['version']) is int and protocol['version'] == 1
            and protocol['department_id'] == 'IEGT', 'Unsupported laboratory protocol revision')
    reason_text(protocol['label'])
    steps = protocol['steps']
    require(isinstance(steps, list) and len(steps) == len(step_ids), 'Incomplete laboratory protocol')
    for step, expected in zip(steps, step_ids):
        exact(step, 'id label', 'laboratory step')
        require(step['id'] == expected, 'Unexpected laboratory step order')
        reason_text(step['label'])

    protocol['source_files_sha256'] = {path.relative_to(ROOT).as_posix(): digest(raw)}
    return protocol


def _read_source(protocol, ref, path, source_format):
    exact(ref, 'source source_sha256', 'laboratory reference')
    require(ref['source'] == path, 'Unexpected laboratory source')
    content = (ROOT / path).read_bytes()
    checksum = digest(content)
    require(checksum == ref['source_sha256'], 'Laboratory source changed: ' + path)
    protocol['source_files_sha256'][path] = checksum
    data = _json(content)
    require(isinstance(data, dict) and data.get('format') == source_format, 'Wrong laboratory source revision')
    return data


def load_protocol():
    """Verify the browser's protocol and its direct inputs without loading CAD."""
    protocol = _read_protocol(SOURCE, 'solidcraftbot.lab3003-transport/1', 'Lab3003.TR01.CF01', STEPS)
    exact(protocol['sources'], 'cycle lap', 'laboratory sources')

    def read(name, path, source_format):
        data = _read_source(protocol, protocol['sources'][name], path, source_format)
        require(data.get('laboratory_id') == 'Lab3003', 'Wrong laboratory source revision')
        return data

    cycle = read('cycle', 'model/lab3003-cf01-cycle.shared.json', 'solidcraftbot.lab3003-cf01-cycle/1')
    lap = read('lap', 'model/lab3003-tr01-return-lap.motion.json', 'solidcraftbot.lab3003-tr01-return-lap/1')
    require(lap.get('cover_required') is True, 'Laboratory departure requires a cover')
    require(isinstance(cycle.get('samples'), list) and all(isinstance(row, dict) for row in cycle['samples']),
            'Laboratory sample list required')
    tubes = [ident(row.get('id')) for row in cycle['samples']]
    require(len(tubes) == len(set(tubes)) == 2, 'Expected two distinct laboratory tubes')
    return {**protocol, 'tube_ids': tubes}


def load_fleet_protocol():
    """Resolve the same vehicle, cargo and station assignments as the independent planner."""
    protocol = _read_protocol(FLEET_SOURCE, 'solidcraftbot.lab3003-fleet/1', FLEET_ID, FLEET_STEPS,
                              ('display_offset_mm',))
    offset = protocol['display_offset_mm']
    require(isinstance(offset, list) and len(offset) == 3 and offset[2] == 0
            and all(type(value) in (float, int) and math.isfinite(value) for value in offset),
            'Expected a horizontal fleet display offset')
    exact(protocol['sources'], 'fleet', 'laboratory sources')
    fleet = _read_source(protocol, protocol['sources']['fleet'], 'model/l01-independent-fleet.demo.json',
                         'solidcraftbot.independent-fleet-demo/1')
    serial = _read_source(protocol, fleet['serial_source'], 'model/l01-fleet-handoffs.demo.json',
                          'solidcraftbot.fleet-handoffs-demo/1')
    traffic = _read_source(protocol, serial['sources']['traffic'], 'model/l01-opposing-traffic.demo.json',
                           'solidcraftbot.opposing-traffic-demo/1')
    require(fleet['mode'] == serial['mode'] == 'synthetic_display_only' and traffic['mode'] == 'synthetic_only',
            'Only synthetic fleet missions are supported')
    missions, cargo = traffic['missions'], serial['cargo_ids']
    require(len(missions) == len(cargo) == 3 and {ident(m['id']) for m in missions} == set(cargo)
            and len({ident(value) for value in cargo.values()}) == len(cargo), 'Invalid fleet identities')
    evidence = {
        'load': {m['id']: {'cargo_id': cargo[m['id']], 'station': ident(m['from'])} for m in missions},
        'arrive': {m['id']: ident(m['to']) for m in missions},
        'unload': {m['id']: {'cargo_id': cargo[m['id']], 'station': m['to']} for m in missions},
    }
    return {**protocol, 'missions': missions, 'cargo_ids': cargo, 'evidence': evidence}


def fleet_checkpoints(definition, program):
    """Collect milestones from a validated run without synchronizing any vehicles."""
    require(program['format'] == 'solidcraftbot.fleet-handoffs-program/2'
            and program['missions'] == definition['missions'] and program['cargo_ids'] == definition['cargo_ids']
            and all(program['source_files_sha256'].get(path) == pin
                    for path, pin in definition['source_files_sha256'].items()
                    if path != FLEET_SOURCE.relative_to(ROOT).as_posix()), 'Fleet program and protocol differ')
    jobs = {(job['vehicle'], job['direction']): job for job in program['jobs']}
    require(len(jobs) == len(program['jobs']) == 6 and len(program['events']) == 36
            and len(program['tracks']) == 3 and program['traffic']['all_arrived'] is True,
            'Expected six complete handoffs')
    for index, (mission, track) in enumerate(zip(definition['missions'], program['tracks'], strict=True)):
        vehicle = mission['id']
        require(track['id'] == vehicle and track['mode'] == 'done', 'Incomplete fleet track')
        for stage, endpoint in (('load', 'from'), ('unload', 'to')):
            job = jobs.get((vehicle, stage))
            require(job and job['station'] == mission[endpoint], 'Wrong fleet handoff station')
            events = [event for event in program['events']
                      if event['vehicle'] == vehicle and event['station'] == job['station']
                      and job['start_s'] < event['time_s'] <= job['end_s']]
            require([e['event'] for e in events] == [
                'person_clear_and_exclusive_work_area_reserved', 'cover_removed_and_person_outside_arm_envelope',
                'grip_and_cargo_identity_confirmed', 'placement_and_cargo_identity_confirmed',
                'arm_parked_cover_secured_and_departure_clear', 'work_area_returned_and_vehicle_lease_revoked',
            ] and all(e['evidence'] == 'synthetic_demo_fixture' for e in events)
                and events[-1]['time_s'] == job['end_s'], 'Missing synthetic cargo handoff')
            release = [p for p in track['phases'] if p.get('stage') == stage and p.get('event') == events[-1]['event']]
            require(len(release) == 1 and release[0]['state']['covers'][index] is True, 'Missing cover confirmation')
            owner = release[0]['state']['owners'][index]
            require(owner['type'] == 'car' if stage == 'load' else
                    owner['type'] == 'bench' and owner['station'] == job['station'], 'Wrong fleet cargo owner')
        require(jobs[vehicle, 'load']['end_s'] <= track['load_complete'] < track['arrival_s']
                <= jobs[vehicle, 'unload']['start_s'] < jobs[vehicle, 'unload']['end_s']
                == track['complete_s'] <= program['duration_s'], 'Inconsistent handoff times')
    loaded = max(jobs[vehicle, 'load']['end_s'] for vehicle in definition['cargo_ids'])
    arrived = max(track['arrival_s'] for track in program['tracks'])
    require(0 < loaded < arrived < program['duration_s'] and arrived == program['traffic_end_s'],
            'Inconsistent fleet milestones')
    return {'load': loaded, 'arrive': arrived, 'unload': program['duration_s']}


def protocol_catalog(protocol):
    """Use the same immutable laboratory definition for creation and session checks."""
    return {protocol['id']: protocol, FLEET_ID: load_fleet_protocol()}


class LabOrders:
    def __init__(self, journal, *, create):
        self.journal = journal
        self.protocol = load_protocol()
        self.protocols = protocol_catalog(self.protocol)
        fleet = self.protocols[FLEET_ID]
        if create:
            journal.create(RUN_ID, {'definition': self.protocols, 'orders': {}, 'requests': {}, 'resources': []},
                           immutable_definition=True)
        else:
            state, _ = journal.state(RUN_ID)
            if state['definition'] == self.protocol:
                # Retain the single-protocol contract of an earlier tab without migrating its journal.
                self.protocols = {self.protocol['id']: self.protocol}
            else:
                require(state['definition'] == self.protocols, 'Laboratory protocol differs from the saved revision')
        tubes = self.protocol['tube_ids']
        self.evidence = {
            self.protocol['id']: {'load': {'seated': tubes}, 'cycle': {'standstill': True},
                                  'return': {'returned': tubes[::-1], 'cover_on': True}, 'drive': {'docked': True}},
            fleet['id']: fleet['evidence'],
        }

    @property
    def state(self):
        state, _ = self.journal.get_current(RUN_ID)
        return state

    def _summary(self, order_id, order):
        protocol = self.protocols[order.get('routine_id', self.protocol['id'])]
        status = order['status']
        steps = []
        for index, row in enumerate(protocol['steps']):
            step_status = 'pending'
            if index < order['done']:
                step_status = 'completed'
            elif status == 'cancelled':
                step_status = 'cancelled'
            elif index == order['done'] and status == 'running':
                step_status = 'running'
            steps.append({**row, 'routine_id': row['id'], 'routine_version': protocol['version'],
                          'status': step_status})
        return {'order_id': order_id, 'routine_id': protocol['id'], 'plan_label': protocol['label'], 'protocol': True,
                'status': status, 'steps': steps, 'next_step': 'start' if status == 'requested' else None}

    def include_in(self, snapshot):
        if snapshot['department_id'] == self.protocol['department_id']:
            for protocol in self.protocols.values():
                snapshot['create_options']['plans'].append({
                    'routine_id': protocol['id'], 'label': protocol['label'], 'protocol': True})
            snapshot['orders'].extend(self._summary(key, row) for key, row in self.state['orders'].items())

    def act(self, department_id, args, *, request=False):
        require(department_id == self.protocol['department_id'], 'Laboratory order is outside this department')
        step = 'request' if request else ident(args.get('step'))
        if request:
            exact(args, 'order_id request_id routine_id', 'laboratory request')
            require(ident(args['routine_id']) in self.protocols, 'Unknown laboratory protocol')
        else:
            fields = 'order_id request_id step'
            if step not in ('start', 'cancel'):
                fields += ' evidence'
            exact(args, fields, 'laboratory advance')
        order_id, request_id = ident(args['order_id']), ident(args['request_id'])
        final = any(step == protocol['steps'][-1]['id'] for protocol in self.protocols.values())
        state, revision = self.journal.get_current(RUN_ID, verify=final)
        orders = state['orders']
        previous = state['requests'].get(request_id)
        if previous is not None:
            require(encoded(previous) == encoded(args), 'Conflicting laboratory request identifier')
        else:
            if request:
                require(order_id not in orders, 'Order identity already exists')
                require(all(row['status'] in ('completed', 'cancelled') for row in orders.values()),
                        'Another laboratory order is active')
                orders[order_id] = {'routine_id': args['routine_id'], 'status': 'requested', 'done': 0}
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
            protocol = self.protocols[order.get('routine_id', self.protocol['id'])]
            require(order['status'] == 'running' and step == protocol['steps'][order['done']]['id'],
                    'Laboratory order is not ready for this step')
            require(encoded(args['evidence']) == encoded(self.evidence[protocol['id']][step]),
                    'Incorrect simulation evidence for ' + step)
            order['done'] += 1
            if order['done'] == len(protocol['steps']):
                order['status'] = 'completed'
