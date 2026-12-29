"""On-demand stock projections and journal actions for the opt-in PS01 plate pilot."""
from collections import Counter

from async_transport_domain import exact, hashed, ident, require
import iegt_tip_orders as tips
import ps01_logistics as ps


STATION = 'PS01'
PREFIX = 'AutoTips.'
PENDING = {'requested', 'opened'}
FINISHED = {'completed', 'rejected', 'cancelled'}
STEPS = [('open_boxes', 'Boxen geöffnet bestätigen'), ('start_plate', 'Platte starten'),
         ('confirm_usage', 'Verbrauch bestätigen')]
EXTRA_LABELS = {'cancel_plate': 'Platte stornieren', 'reject_plate': 'Platte ablehnen',
                'reconcile_result': 'Mit Testdaten abgleichen'}


def enabled(definition):
    return any(p['id'] == 'PreparePlate' and p['version'] == 2
               for p in definition.get('services', {}).get('plans', ()))


def is_plate(order):
    return order['plan']['id'] == 'PreparePlate' and order['plan']['version'] == 2


def required(state):
    # The compiler supplies counts, never inventory identities.
    from iegt_results import _matrix
    return _matrix(hashed(state['definition']['source_files_sha256']))[2].copy()


def _ordered(state):
    return sorted(state['orders'].values(), key=lambda o: state['requests'][o['request_id']]['committed_revision'])


def outstanding(state):
    return [o for o in _ordered(state)
            if o['plan']['id'] == tips.ID and o['parameters']['station_id'] == STATION
            and o['status'] not in ('completed', 'cancelled', 'cancelled_reconciled')]


def _plates(state):
    return [o for o in _ordered(state) if is_plate(o) and o['status'] not in FINISHED]


def shortage(requirements, free, pending):
    """Project per-variant box deficits across the whole queue without reserving any stock."""
    return {key: max(0, (sum(row[key] for row in requirements) - free[key] + 95) // 96 - pending.get(key, 0))
            for key in ps.VARIANTS}


def automatic_action(state):
    """Choose one journal operation. A new snapshot is required after every commit or conflict."""
    if 'tips' not in state:
        return None
    requirements = [required(state) for order in _plates(state) if order['status'] in PENDING]
    free = ps.free_tips(tips._logistics(state), STATION)
    open_orders = outstanding(state)
    needed = shortage(requirements, free, {})
    counts = Counter(order['parameters']['variant'] for order in open_orders)
    for order in reversed(open_orders):
        key = order['order_id']
        variant = order['parameters']['variant']
        if (key.startswith(PREFIX) and order['status'] in ('waiting_for_stock', 'reserved')
                and counts[variant] > needed[variant]):
            return 'tip_step', key + '.Cancel', {'order_id': key, 'step': 'cancel'}
    for variant, count in shortage(requirements, free, counts).items():
        if count:
            prefix = PREFIX + STATION + '.' + variant + '.'
            sequence = 1 + sum(key.startswith(prefix) for key in state['orders'])
            key = prefix + str(sequence)
            return 'request', key + '.Create', {'order_id': key, 'routine_id': tips.ID,
                                               'station_id': STATION, 'variant': variant}
    return None


def _available(stock):
    """Offer partial boxes first and break ties deterministically by carrier ID."""
    available = ps.free_tip_ids(stock, STATION)
    return {cid: (stock['cargo'][cid]['manifest']['variant'], available[cid])
            for cid in sorted(available, key=lambda key: (len(available[key]), key))}


def _take(available, amounts):
    """Consume only a temporary queue of identities. A subsequent plate sees the remainder."""
    selected = {}
    for cid, (variant, ids) in available.items():
        count = min(len(ids), amounts[variant])
        if count:
            selected[cid] = ids[:count]
            available[cid] = variant, ids[count:]
            amounts[variant] -= count
    return selected


def selections(state):
    left = required(state)
    chosen = _take(_available(tips._logistics(state)), left)
    return chosen if not any(left.values()) else None


def start_wait(state, order):
    if _plates(state)[0]['order_id'] != order['order_id']:
        return 'prior_plate'
    stock = tips._logistics(state)
    if 'zone:' + stock['definition']['source']['id'] + ':' + STATION in stock['resources']:
        return 'station_busy'
    chosen = selections(state)
    if not chosen:
        return 'insufficient_tips'
    if any(stock['cargo'][key]['closure'] != 'open' for key in chosen):
        return 'closed_boxes'
    return None


def usage(state, key):
    """Report only confirmed observations. Unknown consumption has no numerical substitute."""
    stock = state['tips']
    used = dict.fromkeys(ps.VARIANTS, 0)
    unknown = []
    for cid, use in ps.plate_uses(stock, key).items():
        variant = stock['cargo'][cid]['manifest']['variant']
        if use['status'] == 'unknown':
            unknown.append(cid)
            used[variant] = None
        elif use['status'] == 'confirmed' and used[variant] is not None:
            used[variant] += len(use['used_tip_ids'])
    return {'confirmed': used, 'unknown_carriers': sorted(unknown)}


def interrupted(state, order):
    return any(u['status'] == 'intended' and u['session'] != state['tips']['session']
               for u in ps.plate_uses(state['tips'], order['order_id']).values())


def execute(state, order, args):
    """Only writes check today's queue, deck and box conditions. History never re-evaluates these."""
    key, step = order['order_id'], args['step']
    if step not in ('open_boxes', 'start_plate', 'confirm_usage', 'reconcile_usage'):
        return
    stock = tips._logistics(state)
    if step in ('open_boxes', 'start_plate'):
        require(order['status'] in PENDING, 'Opening confirmation must precede the start')
        require(step != 'start_plate' or order['status'] == 'opened', 'Opening confirmation required')
        reason = start_wait(state, order)
        require(not reason or (step == 'open_boxes' and reason == 'closed_boxes'), 'Plate blocked: ' + str(reason))
        chosen = selections(state)
        if step == 'open_boxes':
            for cid in chosen:
                tips._apply(stock, 'condition', carrier_id=cid, closure='open',
                            quality='usable', evidence='test_fixture')
        else:
            tips._apply(stock, 'access', station=STATION, workspace_clear=True, pipetting_parked=True,
                        transfer_parked=True, evidence='test_fixture')
            tips._apply(stock, 'begin_plate_use', plate_order_id=key, station=STATION, selections=chosen)
    else:
        require(order['status'] == 'started', 'A started plate is required')
        uses = ps.plate_uses(stock, key)
        if 'evidence' in args:
            evidence = args['evidence']
            exact(evidence, 'used_tip_ids unused_tip_ids unknown_carriers', 'plate usage evidence')
        else:
            require(step == 'confirm_usage', 'Reconciliation requires explicit tip observations')
            evidence = {'used_tip_ids': [t for u in uses.values() for t in u['tip_ids']],
                        'unused_tip_ids': [], 'unknown_carriers': []}
        op = 'reconcile_plate_use' if step == 'reconcile_usage' else 'confirm_plate_use'
        tips._apply(stock, op, plate_order_id=key, **evidence, evidence='test_fixture')
    tips._save(state, stock)


def transition(state, order, args, request_id):
    """Replay only durable facts. Return False for the existing plate check and acceptance."""
    step = args['step']
    status = order['status']
    if step in ('record_plate', 'reconcile_result', 'receive_plate'):
        require(status in ('consumed', 'reconciliation_required', 'awaiting_review')
                and usage(state, order['order_id'])['confirmed'] == required(state),
                'A fully accounted plate is required')
        return False
    if step not in ('confirm_usage', 'reconcile_usage'):
        require('evidence' not in args, 'Unexpected plate evidence')
    if step == 'cancel_plate':
        require(status in PENDING, 'Only an unstarted plate can be cancelled')
        order['status'] = 'cancelled'
    elif step == 'reject_plate':
        require(status in ('consumed', 'consumption_mismatch', 'reconciliation_required', 'awaiting_review'),
                'Rejection requires settled consumption')
        order['status'] = 'rejected'
        order['steps']['receive_plate'] = {'status': 'rejected', 'output': None}
    else:
        if step == 'open_boxes':
            require(status in PENDING, 'Opening confirmation must precede the start')
            order['status'] = 'opened'
        elif step == 'start_plate':
            require(status == 'opened' and ps.plate_uses(state['tips'], order['order_id']),
                    'Opening confirmation and durable tip intents required')
            order['status'] = 'started'
        else:
            require(step in ('confirm_usage', 'reconcile_usage') and status == 'started',
                    'A started plate is required')
            step = 'confirm_usage'
            complete = usage(state, order['order_id'])['confirmed'] == required(state)
            order['status'] = 'consumed' if complete else 'consumption_mismatch'
        order['steps'][step] = {'status': 'completed', 'output': {'request_id': request_id}}
    order['events'].append(request_id)
    return True


def audit(state, order):
    """Cross-check the current uses against immutable start and observation records."""
    uses = ps.plate_uses(state['tips'], order['order_id'])
    started = order['steps']['start_plate']['status'] == 'completed'
    require(bool(uses) == started, 'Plate and stock disagree on start')
    if not started:
        return
    planned = Counter()
    for cid, use in uses.items():
        variant = state['tips']['cargo'][cid]['manifest']['variant']
        planned[variant] += len(use['tip_ids'])
        require((use['status'] == 'intended') == (order['status'] == 'started'),
                'Plate and stock disagree on settlement')
    require(all(planned[v] == count for v, count in required(state).items()), 'Plate intent count differs')
    if order['status'] != 'started':
        receipt = order['steps']['confirm_usage']['output']
        action = state['requests'][receipt['request_id']]['arguments']
        unknown = set()
        actual, unused, planned_ids = set(), set(), set()
        for cid, use in uses.items():
            planned_ids.update(use['tip_ids'])
            if use['status'] == 'unknown':
                unknown.add(cid)
            else:
                actual.update(use['used_tip_ids'])
                unused.update(use['unused_tip_ids'])
                require(use['reconciled'] == (action['step'] == 'reconcile_usage'), 'Incorrect observation kind')
        if 'evidence' in action:
            evidence = action['evidence']
            require(set(evidence['used_tip_ids']) == actual and set(evidence['unused_tip_ids']) == unused
                    and set(evidence['unknown_carriers']) == unknown, 'Observation differs from inventory')
        else:
            require(not unknown and not unused and actual == planned_ids, 'Default usage was not exact')


def check_manual(operation, request_id, args):
    require(not request_id.startswith(PREFIX), 'Reserved automatic request identifier')
    if operation == 'request':
        require(not ident(args.get('order_id')).startswith(PREFIX), 'Reserved automatic order identifier')
    if operation == 'tip_step' and args.get('step') == 'cancel':
        require(not ident(args.get('order_id')).startswith(PREFIX),
                'Automatic orders are managed through the plate queue')


def audit_root(state):
    require(('tips' in state) == state['transport']['admitted'], 'Missing plate inventory')
    if 'tips' not in state:
        return
    active = _plates(state)
    require(all(o['status'] in PENDING for o in active[1:]), 'Out-of-order plate start')
    for use in state['tips']['tip_uses'].values():
        key = use.get('plate_order_id')
        require(key in state['orders'] and is_plate(state['orders'][key]), 'Unbound plate use')
    number = Counter()
    for order in _ordered(state):
        key = order['order_id']
        if key.startswith(PREFIX):
            params = order['parameters']
            require(order['plan']['id'] == tips.ID and params['station_id'] == STATION
                    and order['request_id'] == key + '.Create', 'Unbound automatic order')
            variant = params['variant']
            number[variant] += 1
            require(key == PREFIX + STATION + '.' + variant + '.' + str(number[variant]),
                    'Non-sequential automatic order')
            if order['status'] == 'cancelled':
                receipt = state['requests'].get(key + '.Cancel')
                require(receipt and receipt['operation'] == 'tip_step'
                        and receipt['arguments'] == {'order_id': key, 'step': 'cancel'}, 'Missing auto cancellation')


def projections(state):
    """Allocate free deck units, then outstanding boxes to pending plates, without saving a binding."""
    result = {}
    stock = tips._logistics(state)
    free = ps.free_tips(stock, STATION)
    deck = _available(stock)
    deliveries = {cid: key for key, row in stock['demands'].items() for cid in row['allocations']}
    pending = outstanding(state)
    supply = {v: [[o['order_id'], 96] for o in pending if o['parameters']['variant'] == v] for v in ps.VARIANTS}
    for plate in _ordered(state):
        if not is_plate(plate):
            continue
        key = plate['order_id']
        uses = ps.plate_uses(stock, key)
        assigned = {}
        waiting = plate['status'] in PENDING
        deficit = required(state) if waiting else {}
        intended = {cid: u['tip_ids'] for cid, u in uses.items()}
        selected = _take(deck, deficit) if waiting else intended
        for cid, ids in selected.items():
            if cid in deliveries:
                assigned[deliveries[cid]] = len(ids)
        for variant, left in deficit.items():
            for box in supply[variant]:
                if not left:
                    break
                take = min(box[1], left)
                if take:
                    assigned[box[0]] = take
                    box[1] -= take
                    left -= take
        reason = start_wait(state, plate) if waiting else None
        if interrupted(state, plate):
            reason = 'reconciliation_required'
        result[key] = {'required': required(state), 'free': free.copy(), 'deficit': deficit,
                       'orders': assigned, 'waiting_reason': reason, 'intended_tip_ids': intended,
                       'consumption': usage(state, key) if uses and plate['status'] != 'started' else None}
    return result


def summary(order, projection):
    """Expose the next permissible actions without turning observations into defaults after restart."""
    status = order['status']
    reason = projection['waiting_reason']
    actions = []
    labels = {step['id']: step['label'] for step in order['plan']['steps']}
    labels.update(EXTRA_LABELS)
    if status in PENDING:
        if reason == 'closed_boxes' or (not reason and status == 'requested'):
            actions.append('open_boxes')
        elif not reason:
            actions.append('start_plate')
        actions.append('cancel_plate')
    elif status == 'started':
        if not reason:
            actions.append('confirm_usage')
    elif status not in FINISHED:
        next_action = {'consumed': 'record_plate', 'reconciliation_required': 'reconcile_result',
                       'awaiting_review': 'receive_plate'}.get(status)
        if next_action:
            actions.append(next_action)
        actions.append('reject_plate')
    output = order['steps']['record_plate']['output']
    result = None
    detail = order['parameters']['station_id'] + ' · ' + order['parameters']['map_id']
    if output:
        result = {**output, 'discrepancies': order['discrepancies'],
                  'acceptance': order['steps']['receive_plate']['output']}
        if output['issues']:
            detail += ' · ' + ', '.join(output['issues'])
    if status == 'consumption_mismatch':
        detail += ' · Verbrauch weicht vom Plan ab'
    if reason == 'reconciliation_required':
        detail += ' · Verbrauch ausdrücklich über die CLI abgleichen'
    return {'order_id': order['order_id'], 'plan_label': order['plan']['label'] + '/2', 'status': status,
            'detail': detail, 'actions': [{'id': key, 'label': labels[key]} for key in actions],
            'next_step': actions[0] if actions and actions[0] != 'cancel_plate' else None,
            'result': result, 'waiting_reason': reason,
            'steps': [{**step, 'status': order['steps'][step['id']]['status']} for step in order['plan']['steps']]}
