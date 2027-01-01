"""Read-only inventory views over one verified work-order snapshot."""
from collections import Counter
from functools import lru_cache
import json

import async_transport_domain as transport
import iegt_plate_demand as demand
import iegt_tip_orders as tips
import ps01_logistics as ps
from work_orders import FINISHED, _domain, station_materials


MONITORS = ps.ROOT / 'model/station-monitors.json'


@lru_cache(maxsize=1)
def _monitors():
    # Presentation labels only. Device names and schedules never bind stock.
    catalog = json.loads(MONITORS.read_bytes())
    return tuple((row['id'], row['label']) for row in catalog['mountings'] + catalog['pending'])


def _station(key, label, kind):
    return {'station_id': key, 'label': label, 'kind': kind, 'items': [], 'orders': []}


def staffed_orders(state, station_id):
    """Attribute each occupied slot to the latest matching request, including reconciled placements."""
    occupants = {}
    for order in state['orders'].values():
        work = order.get('station')
        if not work or work['id'] != station_id:
            continue
        rack = order['parameters']['rack_id']
        place = state['transport']['rack_placements'][rack]
        if place['kind'] != 'endpoint' or place['endpoint_id'] != work['endpoint_id']:
            yield order, False
            continue
        revision = state['requests'][order['request_id']]['committed_revision']
        if rack not in occupants or revision > occupants[rack][0]:
            occupants[rack] = revision, order
    for _, order in occupants.values():
        yield order, True


def staffed(state, spec):
    """Keep announced handovers separate from racks actually occupying slots."""
    row = _station(spec['id'], spec['label'], 'staffed')
    queue = _domain(state)
    phases = {'awaiting_station_receipt': 'Annahme ausstehend', 'waiting_for_processing': 'Wartet auf Bearbeitung',
              'processing': 'In Bearbeitung', 'ready_for_pickup': 'Abholbereit',
              'reconciliation_required': 'Abgleich erforderlich', 'cancelled_reconciled': 'Verbleibt am Platz'}
    for order, at_station in staffed_orders(state, spec['id']):
        work = order['station']
        rack = order['parameters']['rack_id']
        status = order['status']
        if at_station:
            row['items'].append({'id': rack, 'label': 'Rack', 'order_id': order['order_id'],
                                 'location': work['endpoint_id'], 'state': phases.get(status, 'Abholung läuft'),
                                 'materials': [m['id'] for m in station_materials(queue, rack)]})
        elif status not in FINISHED and not work['pickup_job_id']:
            row['orders'].append({'order_id': order['order_id'], 'label': rack,
                                  'location': work['endpoint_id'], 'state': phases.get(status, 'Erwartet')})
    return row


def _shipment(stock, order):
    key, status = order['order_id'], order['status']
    place = order['location'] or {}
    location = place.get('endpoint_id') or place.get('agent_id')
    shipment = stock['demands'][key]
    if shipment.get('clearance_jobs'):
        return 'held_boxes', 'Räumung · nicht gesichert', location
    if status == 'reconciliation_required':
        jobs = stock['transport']['jobs']
        if any(jobs[j]['control'] == 'held' and jobs[j]['phase'] in transport.TERMINAL
               for j in shipment['allocations'][order['carrier_id']]):
            return 'held_boxes', 'Widerspruch nach Abschluss · nicht gesichert · im Pilot nicht abgleichbar', location
        return 'held_boxes', 'Abgleich erforderlich · nicht gesichert', location
    if status == 'waiting_for_stock':
        return 'waiting_boxes', 'Wartet auf Bestand', None
    label = {'reserved': 'Reserviert', 'staged': 'Am Lagerausgang',
             'delivered': 'Am Eingang', 'delivering': 'Übergabe läuft'}[status]
    if location == stock['definition'].get('store', {}).get('agent_id'):
        label = 'Bei der Person'
    return 'incoming_boxes', label, location


def _receiver(state, stock, row, projections):
    station = row['station_id']
    if station == demand.STATION:
        orders = demand.outstanding(state)
    else:
        orders = [o for o in state['orders'].values() if o['plan']['id'] == tips.ID
                  and o['parameters']['station_id'] == station and o['status'] not in FINISHED]
    pending = Counter(o['parameters']['variant'] for o in orders)
    free = ps.free_tips(stock, station)
    managed = station == demand.STATION and projections is not None
    plates = [p for key, p in (projections or {}).items() if state['orders'][key]['status'] in demand.PENDING]
    further = demand.shortage([p['required'] for p in plates], free, pending) if managed else None
    rows = {}
    for variant in ps.VARIANTS:
        rows[variant] = {'variant': variant, 'label': tips.volume(variant), 'free': free[variant],
                         'reserved': 0, 'blocked_boxes': 0,
                         'demand': sum(p['required'][variant] for p in plates) if managed else None,
                         'deficit': sum(p['deficit'][variant] for p in plates) if managed else None,
                         'pending_boxes': pending[variant], 'incoming_boxes': 0, 'waiting_boxes': 0,
                         'held_boxes': 0, 'order_boxes': further[variant] if managed else None}
    for use in stock['tip_uses'].values():
        if use['station'] == station and use['status'] == 'intended':
            variant = stock['cargo'][use['carrier_id']]['manifest']['variant']
            rows[variant]['reserved'] += len(use['tip_ids'])
    for order in orders:
        variant = order['parameters']['variant']
        bucket, status, location = _shipment(stock, order)
        rows[variant][bucket] += 1
        label = ' · '.join(filter(None, (order['box_id'], tips.volume(variant))))
        row['orders'].append({'order_id': order['order_id'], 'label': label, 'state': status, 'location': location})
    return rows


def _reserve(stock):
    rows = {}
    for variant in ps.VARIANTS:
        # allocate_boxes writes only to the disposable request, never to the ledger.
        probe = {'variant': variant, 'boxes': len(stock['cargo']), 'allocations': {}}
        ps.allocate_boxes(stock, probe)
        rows[variant] = {'variant': variant, 'label': tips.volume(variant),
                         'free_boxes': len(probe['allocations']), 'reserved_boxes': 0, 'blocked_boxes': 0}
    return rows


def _local_items(stock, stations, counts, store):
    assignments = {cid: key for key, d in stock['demands'].items() for cid in d['allocations']}
    held = {cid for d in stock['demands'].values() for cid in ps.demand_status(stock, d)['held']}
    unknown = {u['carrier_id'] for u in stock['tip_uses'].values() if u['status'] == 'unknown'}
    for cid, place in sorted(stock['transport']['rack_placements'].items()):
        if place['kind'] != 'endpoint':
            continue
        point = place['endpoint_id']
        station = ps.endpoint_station(stock, point)
        record = stock['cargo'][cid]
        manifest = record['manifest']
        key = assignments.get(cid)
        if manifest['payload_kind'] == 'tip_box':
            variant = manifest['variant']
            label = tips.volume(variant)
            amounts = counts[station][variant]
            if cid in held or record['quality'] != 'usable' or record['closure'] == 'unknown':
                amounts['blocked_boxes'] += 1
                status = 'Gesperrt · Verbrauch ungeklärt' if cid in unknown else 'Gesperrt · Menge unbekannt'
            elif station == store and point == store + '.Outfeed':
                status = 'Am Lagerausgang'
            elif station == store:
                status = 'Reserviert' if key else 'Im Lager'
                if key:
                    amounts['reserved_boxes'] += 1
            elif not ps.on_deck(stock, cid, station):
                status = 'Am Eingang'
            else:
                status = 'Geöffnet' if record['closure'] == 'open' else 'Geschlossen · Öffnung unbestätigt'
        else:
            label = {'well_plate': 'Platte', 'tube_rack': 'Rack'}[manifest['payload_kind']]
            status = 'Menge unbekannt'
        stations[station]['items'].append({'id': manifest['payload_id'], 'label': label, 'order_id': key,
                                           'location': point, 'state': status})


def department(state, projections):
    """Use only the selected profile, with one shared reserve across all receivers."""
    definition = state['definition']
    binding = definition['supply']
    store = binding['source']['supply_station']
    logical = definition['services']['logical_receivers']
    stations = {key: _station(key, 'Logischer Empfänger' if key in logical else 'Pipettierstation', 'receiver')
                for key in tips.receivers(binding)}
    stations[store] = _station(store, binding.get('store', {}).get('compartment', 'Spitzenlager'), 'store')
    if 'tips' in state:
        stock = tips._logistics(state)
        counts = {key: _reserve(stock) if key == store else _receiver(state, stock, row, projections)
                  for key, row in stations.items()}
        _local_items(stock, stations, counts, store)
        for key, row in stations.items():
            row['tips'] = list(counts[key].values())
    else:
        for row in stations.values():
            row['tips'] = None
    for spec in definition.get('stations', {}).values():
        if spec['department_id'] == definition['services']['department_id']:
            stations[spec['id']] = staffed(state, spec)
    for key, label in _monitors():
        if key not in stations:
            stations[key] = _station(key, label, 'unbound')
    return list(stations.values())
