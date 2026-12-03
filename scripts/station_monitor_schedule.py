"""Project a checked synthetic cycle into a read-only station schedule."""
import json
import math
from pathlib import Path
import re


FORMAT = 'solidcraftbot.station-monitor-schedule/2'
CLOCK = 'cf01_cycle_model_seconds'
DEMO_SOURCE = Path(__file__).resolve().parents[1] / 'model/station-monitor-dna-order.json'
EPSILON_S = 1e-7  # Numeric roundoff shared with the checked browser playback.
ROWS = (('rotor', 'Rotor CF01'), ('gripper', 'Greifarm ArmC'))
PROOF_FIELDS = ('program_sha256', 'collision_report_sha256', 'native_report_sha256')


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def _time(value):
    try:
        return type(value) in (int, float) and math.isfinite(value) and value >= 0
    except OverflowError:
        return False


def _id(value):
    return isinstance(value, str) and re.fullmatch(r'[A-Za-z0-9_.-]+', value) is not None


def _fields(row, keys):
    return isinstance(row, dict) and set(row) == set(keys.split())


def _interval(start, end, window):
    return _time(start) and _time(end) and window[0] <= start < end <= window[1]


def load_demo_order():
    demo = json.loads(DEMO_SOURCE.read_bytes())
    _require(_fields(demo, 'format order_id order_label illustrative_cf01_gap_fraction workflow_steps')
             and demo['format'] == 'solidcraftbot.station-monitor-demo-order/1'
             and _id(demo['order_id']) and isinstance(demo['order_label'], str) and demo['order_label'].strip()
             and _time(demo['illustrative_cf01_gap_fraction']) and demo['illustrative_cf01_gap_fraction'] > 0,
             'A synthetic station order and illustrative calendar gap are required')
    rows = demo['workflow_steps']
    kinds = ('centrifuge', 'pipetting') * 3 + ('centrifuge',)
    _require(isinstance(rows, list) and len(rows) == len(kinds), 'A seven-step station demo sequence is required')
    ids = set()
    for row, kind in zip(rows, kinds):
        fields = 'id label kind'
        if kind == 'pipetting' and isinstance(row, dict) and 'station_id' in row:
            fields += ' station_id'
        _require(_fields(row, fields) and _id(row['id']) and row['id'] not in ids
                 and isinstance(row['label'], str) and row['label'].strip() and row['kind'] == kind
                 and (row.get('station_id') is None or _id(row['station_id'])),
                 'Invalid or out-of-sequence station workflow definition')
        ids.add(row['id'])
    return demo


def _cf01_interval(index, duration, gap_fraction):
    # This gap separates illustrative bookings and does not time the pipetting step.
    start = (index // 2) * (duration + duration * gap_fraction) if index else 0
    return start, start + duration


def _workflow_steps(rows, window, released, demo):
    definitions = demo['workflow_steps']
    _require(isinstance(rows, list) and len(rows) == len(definitions), 'A seven-step station demo sequence is required')
    steps = {}
    duration = prior_end = 0
    for index, (row, definition) in enumerate(zip(rows, definitions)):
        _require(isinstance(row, dict) and row.keys() == definition.keys() | {'start_s', 'end_s'}
                 and all(row[key] == value for key, value in definition.items()),
                 'Invalid or out-of-sequence station workflow step')
        start, end = row['start_s'], row['end_s']
        dated = row['kind'] == 'centrifuge' and (index == 0 or released)
        _require(_interval(start, end, window) if dated else start is None and end is None,
                 'Workflow step dates do not agree with the cycle release or step kind')
        if dated:
            if index == 0:
                _require(start == 0, 'The first CF01 workflow step must begin at model time zero')
                duration = end
            else:
                _require(start > prior_end, 'Workflow step intervals are out of sequence or have no gap')
                expected = _cf01_interval(index, duration, demo['illustrative_cf01_gap_fraction'])
                _require((start, end) == expected, 'CF01 forecast dates differ from the illustrative calendar spacing')
            prior_end = end
        steps[row['id']] = row
    _require(prior_end == window[1], 'The station window must end at the last dated CF01 interval')
    return steps


def validate_schedule(schedule):
    """Validate one clock and half-open, non-overlapping resource intervals."""
    return _validate_schedule(schedule, load_demo_order())


def _validate_schedule(schedule, demo):
    _require(_fields(schedule, 'format mode clock current_order_id order_label rows workflow_steps reservations '
                               'undated window_s cycle_release_observed')
             and schedule['format'] == FORMAT and schedule['mode'] == 'synthetic_demo' and schedule['clock'] == CLOCK
             and type(schedule['cycle_release_observed']) is bool and schedule['current_order_id'] == demo['order_id']
             and schedule['order_label'] == demo['order_label'],
             'A synthetic station schedule on the explicit cycle clock is required')
    window = schedule['window_s']
    _require(isinstance(window, list) and len(window) == 2 and all(_time(value) for value in window)
             and window[0] == 0 and window[1] > 0, 'A finite station window starting at model time zero is required')
    rows = schedule['rows']
    _require(isinstance(rows, list) and bool(rows), 'At least one station resource row is required')
    resources = set()
    for row in rows:
        _require(_fields(row, 'id label') and _id(row['id']) and row['id'] not in resources
                 and isinstance(row['label'], str) and bool(row['label'].strip()), 'Invalid or duplicate station resource')
        resources.add(row['id'])
    _require(resources == {identifier for identifier, _ in ROWS}, 'The schedule requires CF01 and ArmC resource rows')

    steps = _workflow_steps(schedule['workflow_steps'], window, schedule['cycle_release_observed'], demo)
    first_step = next(iter(steps))
    rotor_steps = {identifier for identifier, step in steps.items() if step['kind'] == 'centrifuge'}

    reservations = schedule['reservations']
    current = schedule['current_order_id']
    _require(isinstance(reservations, list), 'A list of explicit cycle reservations is required')
    intervals = {resource: [] for resource in resources}
    dated = set()
    for row in reservations:
        _require(_fields(row, 'order_id step_id resource_id start_s end_s state') and row['order_id'] == current
                 and _id(row['step_id']) and row['step_id'] in rotor_steps
                 and _id(row['resource_id']) and row['resource_id'] in resources
                 and _interval(row['start_s'], row['end_s'], window), 'Invalid dated station reservation')
        step_id, resource, start, end = (row[key] for key in ('step_id', 'resource_id', 'start_s', 'end_s'))
        step = steps[step_id]
        expected = 'cycle' if step_id == first_step else 'forecast'
        _require(row['state'] == expected and step['start_s'] is not None, 'Station reservation differs from its workflow step')
        if resource == 'rotor':
            _require((start, end) == (step['start_s'], step['end_s']), 'Rotor reservation differs from its workflow interval')
        else:
            _require(step_id == first_step and step['start_s'] <= start < end <= step['end_s'],
                     'ArmC intervals belong only to the checked first cycle')
        intervals[resource].append((start, end))
        dated.add((step_id, resource))
    for items in intervals.values():
        items.sort()
        _require(all(left[1] <= right[0] for left, right in zip(items, items[1:])), 'Station resource reservations overlap')

    undated = schedule['undated']
    _require(isinstance(undated, list), 'A list of undated station work is required')
    pending = set()
    for row in undated:
        _require(_fields(row, 'order_id step_id resource_ids') and row['order_id'] == current
                 and _id(row['step_id']) and row['step_id'] in rotor_steps
                 and isinstance(row['resource_ids'], list) and bool(row['resource_ids']), 'Invalid undated station work')
        step_id = row['step_id']
        for resource in row['resource_ids']:
            _require(_id(resource) and resource in resources and (step_id, resource) not in pending | dated,
                     'Duplicate or unknown undated station resource')
            _require((resource == 'rotor' and steps[step_id]['start_s'] is None)
                     or (resource == 'gripper' and step_id == first_step), 'Unresolved resource differs from its workflow step')
            pending.add((step_id, resource))
    required = {(step_id, 'rotor') for step_id in rotor_steps} | {(first_step, 'gripper')}
    _require(required == dated | pending,
             'Each workflow rotor slot and the first ArmC window must be represented')
    return schedule


def _timed_steps(cycle):
    span = cycle.get('duration_s')
    steps = cycle.get('steps')
    _require(_time(span) and span > 0 and isinstance(steps, list) and len(steps) >= 2,
             'The synthetic cycle needs an explicit positive duration and timed steps')
    for step in steps:
        _require(isinstance(step, dict) and _time(step.get('time_s')) and _id(step.get('phase')),
                 'Invalid synthetic cycle event')
    _require(steps[0]['time_s'] == 0 and math.isclose(steps[-1]['time_s'], span, rel_tol=0, abs_tol=EPSILON_S)
             and all(left['time_s'] < right['time_s'] for left, right in zip(steps, steps[1:])),
             'Cycle events must span the model clock in chronological order')
    return steps, span


def _certified_windows(cycle, steps, duration):
    arm = cycle.get('arm_motion')
    if cycle.get('arm_motion_checked') is not True or not isinstance(arm, dict):
        return []
    _require(all(isinstance(arm.get(key), str) and re.fullmatch(r'[a-f0-9]{64}', arm[key]) for key in PROOF_FIELDS),
             'Checked ArmC timing needs its motion, collision and native report digests')
    phases = [('samples', 'pusher_raised', 'arm_clear')]
    if 'return_samples' in cycle:
        phases.append(('return_samples', 'pickup_raised', 'return_arm_clear'))
    windows = []
    for key, start_phase, end_phase in phases:
        samples, tracks = cycle.get(key), arm.get(key)
        if (not isinstance(samples, list) or not samples or not isinstance(tracks, list)
                or not tracks):
            return []
        _require(len(samples) == len(tracks), 'Every timed transfer needs its checked ArmC track')
        for sample, track in zip(samples, tracks):
            _require(isinstance(sample, dict) and isinstance(track, dict) and _id(sample.get('id'))
                     and type(sample.get('slot')) is int and sample['slot'] > 0
                     and track.get('id') == sample['id'] and track.get('slot') == sample['slot'],
                     'ArmC track does not bind to its sample and slot')
            if not {'arm_start_s', 'arm_clear_s'} <= sample.keys() or not {'points', 'jaw_points'} <= track.keys():
                return []
            start, end = sample['arm_start_s'], sample['arm_clear_s']
            _require(_time(start) and _time(end) and start < end <= duration, 'Invalid absolute ArmC timing window')
            for name in ('points', 'jaw_points'):
                nodes = track[name]
                _require(isinstance(nodes, list) and len(nodes) >= 2
                         and all(isinstance(node, dict) and _time(node.get('time_s')) for node in nodes)
                         and nodes[0]['time_s'] == 0
                         and all(left['time_s'] < right['time_s'] for left, right in zip(nodes, nodes[1:]))
                         and math.isclose(nodes[-1]['time_s'], end - start, rel_tol=0, abs_tol=EPSILON_S),
                         'Checked ArmC motion channel length differs from its station window')
            for phase, instant in ((start_phase, start), (end_phase, end)):
                events = [event for event in steps if event.get('tube_id') == sample['id'] and event['phase'] == phase]
                _require(len(events) == 1 and math.isclose(events[0]['time_s'], instant, rel_tol=0, abs_tol=EPSILON_S),
                         'Checked ArmC window does not agree with the cycle event')
            windows.append((start, end))
    return windows


def _released(cycle, last, duration):
    return (cycle.get('transport_ready_s') == duration and last['phase'] == 'transport_ready'
            and last.get('seated') == [] and last.get('pusher_mm') == 0
            and all(last.get(key) is True for key in ('arm_clear', 'brake_held', 'lid_locked')))


def _reservation(order, step, resource, start, end, state):
    return {'order_id': order, 'step_id': step, 'resource_id': resource,
            'start_s': start, 'end_s': end, 'state': state}


def _undated(order, step, resource):
    return {'order_id': order, 'step_id': step, 'resource_ids': [resource]}


def compile_cf01_schedule(cycle):
    """Create the rotor and ArmC schedule for the explicitly synthetic station demo."""
    _require(isinstance(cycle, dict) and cycle.get('synthetic') is True and cycle.get('hardware_qualified') is False,
             'An explicitly synthetic CF01 cycle is required')
    demo = load_demo_order()
    order_id = demo['order_id']
    steps, duration = _timed_steps(cycle)
    arm_windows = _certified_windows(cycle, steps, duration)
    released = _released(cycle, steps[-1], duration)
    workflow_steps, reservations, undated = [], [], []
    for index, step in enumerate(demo['workflow_steps']):
        step_id = step['id']
        start = end = None
        if step['kind'] == 'centrifuge':
            if index == 0 or released:
                start, end = _cf01_interval(index, duration, demo['illustrative_cf01_gap_fraction'])
                reservations.append(_reservation(order_id, step_id, 'rotor', start, end,
                                                 'cycle' if index == 0 else 'forecast'))
            else:
                undated.append(_undated(order_id, step_id, 'rotor'))
        workflow_steps.append({**step, 'start_s': start, 'end_s': end})

    first_step = workflow_steps[0]['id']
    if arm_windows:
        reservations[1:1] = [_reservation(order_id, first_step, 'gripper', start, end, 'cycle')
                             for start, end in arm_windows]
    else:
        undated.insert(0, _undated(order_id, first_step, 'gripper'))

    return _validate_schedule({
        'format': FORMAT, 'mode': 'synthetic_demo', 'clock': CLOCK, 'current_order_id': order_id,
        'order_label': demo['order_label'], 'workflow_steps': workflow_steps,
        'rows': [{'id': key, 'label': label} for key, label in ROWS], 'reservations': reservations, 'undated': undated,
        'window_s': [0, workflow_steps[-1]['end_s'] if released else duration], 'cycle_release_observed': released,
    }, demo)
