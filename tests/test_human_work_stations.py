"""Verify human work remains bound to its order, inventory and two transport legs."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from department_monitor_walls import compile_walls
from department_order_browser import BrowserOrders
from department_orders_view import owner, station_snapshot
from manual_tasks import TaskError, digest
from work_order_sources import HUMAN_STATION_SOURCE, load_definition


PROFILE_HASH = digest(HUMAN_STATION_SOURCE.read_bytes())


class HumanWorkStationTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        self.runner = self.open('original')
        self.addCleanup(self.runner.close)

    def open(self, name, database=None):
        return BrowserOrders(self.directory / (name + '.sqlite3'), HUMAN_STATION_SOURCE, PROFILE_HASH, database)

    def request(self, order, rack, station='TS01'):
        return self.runner.request('IEGT', {
            'request_id': 'Request.' + order, 'order_id': order, 'rack_id': rack, 'station_id': station})['order']

    def act(self, order, step, station=None, runner=None):
        runner = runner or self.runner
        args = {'order_id': order, 'step': step, 'request_id': order + '.' + step}
        response = runner.advance_station(station, args) if station else runner.advance('IEGT', args)
        return response['order']

    def deliver(self, order, rack, station='TS01'):
        self.request(order, rack, station)
        self.act(order, 'release')
        return self.act(order, 'transport')

    def test_inventory_separates_expected_and_local_racks_and_scopes_station_reads(self):
        rack = 'SYN.Async.Rack01'
        self.request('Inbound', rack)
        station, = self.runner.read_station('TS01')['inventory']
        self.assertEqual(station['items'], [])
        self.assertIsNone(station['orders'][0]['location'])
        self.act('Inbound', 'release')
        expected, = self.runner.read_station('TS01')['inventory']
        self.assertEqual(expected['items'], [])
        self.assertEqual(expected['orders'][0]['location'], 'TS01.S1')
        self.act('Inbound', 'transport')
        self.deliver('Supply', 'SYN.Assist.Supplies01', 'DeliveryEG04')
        view = {r['station_id']: r for r in self.runner.read('IEGT')['inventory']}
        self.assertIsNone(view['PS01']['tips'])
        self.assertEqual(view['TapeStation']['kind'], 'unbound')
        for key in ('TS01', 'DeliveryEG04'):
            local, = self.runner.read_station(key)['inventory']
            self.assertEqual(local, view[key])
            self.assertEqual(local['orders'], [])
        self.assertEqual(view['DeliveryEG04']['items'][0]['materials'], ['SYN.Assist.Supplies01.Material01'])
        self.assertEqual(view['TS01']['items'][0]['id'], rack)
        self.assertNotIn('inventory', self.runner.read('Other'))

    def test_three_work_queues_share_the_transport_pickup_request(self):
        for order, rack in [('Working', 'SYN.Async.Rack01'), ('Ready', 'SYN.Async.Rack02'),
                            ('Waiting', 'SYN.Assist.Rack03')]:
            self.assertEqual(self.deliver(order, rack)['status'], 'awaiting_station_receipt')
            self.act(order, 'station_receive', 'TS01')
        self.act('Working', 'station_start', 'TS01')
        self.act('Ready', 'station_start', 'TS01')
        self.act('Ready', 'station_finish', 'TS01')
        view = self.runner.read_station('TS01')
        for phase, order in [('processing', 'Working'), ('waiting_for_processing', 'Waiting'),
                             ('ready_for_pickup', 'Ready')]:
            self.assertEqual([row['order_id'] for row in view['queues'][phase]], [order])
        self.assertEqual(view['available_slots'], [])
        self.assertEqual(view['queues']['processing'][0]['materials'][0]['id'], 'SYN.Async.Material01')
        local, = view['inventory']
        self.assertEqual(len(local['items']), 3)
        item = next(r for r in local['items'] if r['order_id'] == 'Ready')
        # A completed manual step does not verify any remaining material quantity.
        self.assertEqual(set(item), {'id', 'label', 'location', 'order_id', 'state', 'materials'})
        self.assertEqual(item['materials'], ['SYN.Async.Material03', 'SYN.Async.Material04'])
        pickup, = view['pickup_requests']
        self.assertEqual(pickup['order_id'], 'Ready')
        self.assertEqual(pickup['source_endpoint'], 'TS01.S2')
        with self.assertRaisesRegex(TaskError, 'ready'):
            self.act('Waiting', 'pickup')
        self.assertEqual(self.act('Ready', 'pickup')['status'], 'awaiting_acceptance')
        self.assertEqual(self.act('Ready', 'pickup')['status'], 'awaiting_acceptance')
        self.assertEqual(self.act('Ready', 'accept')['status'], 'completed')
        state = self.runner.flow.state
        self.assertEqual(state['orders']['Ready']['plan']['id'], 'HumanStationHandover')
        release = state['orders']['Ready']['steps']['manual']['output']
        self.assertEqual(release['source_endpoint'], pickup['source_endpoint'])
        self.assertEqual(release['manifest_sha256'], pickup['manifest_sha256'])
        egress = state['transport']['jobs'][state['orders']['Ready']['station']['pickup_job_id']]
        self.assertEqual(egress['source_endpoint'], pickup['source_endpoint'])
        self.assertEqual(egress['manifest_sha256'], pickup['manifest_sha256'])
        self.assertEqual(state['transport']['rack_placements']['SYN.Async.Rack02']['endpoint_id'],
                         pickup['target_endpoint'])
        self.assertEqual(self.runner.read_station('TS01')['available_slots'], ['TS01.S2'])
        self.assertNotIn('Ready', {r['order_id'] for r in self.runner.read_station('TS01')['inventory'][0]['items']})

    def test_supply_receipt_requires_the_assigned_station_and_operator(self):
        rack = 'SYN.Assist.Supplies01'
        with self.assertRaisesRegex(TaskError, 'Material'):
            self.request('Supply', rack)
        self.deliver('Supply', rack, 'DeliveryEG04')
        received, = self.runner.read_station('DeliveryEG04')['queues']['awaiting_station_receipt']
        self.assertEqual(received['materials'], [{'id': rack+'.Material01', 'kind': 'reagent'}])
        with self.assertRaisesRegex(TaskError, 'outside'):
            self.act('Supply', 'station_receive', 'TS01')
        with self.assertRaisesRegex(TaskError, 'ready'):
            self.act('Supply', 'station_start', 'DeliveryEG04')
        state = self.runner.flow.state
        with self.assertRaisesRegex(TaskError, 'operator'):
            self.runner.flow.act('station_receive', owner(state), 'Wrong.Principal', order_id='Supply',
                                 station_id='DeliveryEG04', rack_id=rack,
                                 manifest_sha256=state['orders']['Supply']['release']['manifest_sha256'])
        self.assertEqual(self.act('Supply', 'station_receive', 'DeliveryEG04')['status'], 'waiting_for_processing')

    def test_saved_manual_work_and_uncertain_pickup_restore_without_duplicate_dispatch(self):
        self.deliver('Restart', 'SYN.Async.Rack01')
        self.act('Restart', 'station_receive', 'TS01')
        self.act('Restart', 'station_start', 'TS01')
        resumed = self.open('in-process', self.runner.database())
        self.addCleanup(resumed.close)
        self.assertEqual(resumed.read_station('TS01')['queues']['processing'][0]['order_id'], 'Restart')
        self.act('Restart', 'station_finish', 'TS01', runner=resumed)
        resumed.flow.act('dispatch_pickup', owner(resumed.flow.state), 'Interrupted.Pickup', order_id='Restart')
        after = self.open('interrupted-pickup', resumed.database())
        self.addCleanup(after.close)
        state = after.flow.state
        self.assertEqual(state['orders']['Restart']['status'], 'reconciliation_required')
        self.assertEqual(len(state['transport']['outbox']), 2)
        self.assertEqual(after.read_station('TS01')['pickup_requests'], [])
        with self.assertRaisesRegex(TaskError, 'ready'):
            self.act('Restart', 'pickup', runner=after)

    def reconcile_interrupted_delivery(self, outcome):
        self.request('First', 'SYN.Async.Rack01')
        self.act('First', 'release')
        flow = self.runner.flow
        flow.act('dispatch', owner(flow.state), 'Dispatch', order_id='First')
        self.runner = self.open('interrupted', self.runner.database())
        self.addCleanup(self.runner.close)
        flow = self.runner.flow
        envelope = flow.envelope('First')
        self.assertEqual(envelope['target_endpoint'], 'TS01.S1')
        self.assertFalse(flow.state['transport']['jobs'][envelope['job_id']]['receipts'])
        endpoint = envelope['source_endpoint'] if outcome == 'not_performed' else envelope['target_endpoint']
        flow.act('reconcile', owner(flow.state), 'Located', order_id='First', outcome=outcome,
                 location={'kind': 'endpoint', 'endpoint_id': endpoint}, manifest=envelope['manifest'],
                 reason='Synthetic operator confirmed the rack location')
        self.assertEqual(flow.state['orders']['First']['status'], 'cancelled_reconciled')

    def test_reused_station_slot_shows_only_the_latest_request_for_the_rack(self):
        self.reconcile_interrupted_delivery('not_performed')
        rack = 'SYN.Async.Rack01'
        self.assertEqual(self.deliver('Second', rack)['status'], 'awaiting_station_receipt')
        view = self.runner.read_station('TS01')
        local, = view['inventory']
        self.assertEqual([(r['id'], r['location'], r['order_id']) for r in local['items']],
                         [(rack, 'TS01.S1', 'Second')])
        self.assertEqual(view['queues']['cancelled_reconciled'], [])
        self.assertEqual([r['order_id'] for r in view['queues']['awaiting_station_receipt']], ['Second'])
        department = self.runner.read('IEGT')['inventory']
        self.assertEqual(next(row for row in department if row['station_id'] == 'TS01'), local)
        state = self.runner.flow.state
        state['orders'] = {key: state['orders'][key] for key in ('Second', 'First')}
        self.assertEqual(station_snapshot(state, 'TS01', True), view)

    def test_performed_delivery_without_receipts_keeps_the_confirmed_rack_visible(self):
        self.reconcile_interrupted_delivery('performed')
        view = self.runner.read_station('TS01')
        retained, = view['queues']['cancelled_reconciled']
        self.assertEqual((retained['order_id'], retained['slot_id']), ('First', 'TS01.S1'))
        item, = view['inventory'][0]['items']
        self.assertEqual((item['id'], item['location'], item['order_id']), ('SYN.Async.Rack01', 'TS01.S1', 'First'))
        self.assertEqual(view['pickup_requests'], [])

    def test_withdrawn_pickup_is_terminal_and_keeps_the_station_place(self):
        rack = 'SYN.Async.Rack01'
        self.deliver('Cancelled', rack)
        for action in ('station_receive', 'station_start', 'station_finish'):
            self.act('Cancelled', action, 'TS01')
        flow = self.runner.flow
        flow.act('dispatch_pickup', owner(flow.state), 'Dispatch', order_id='Cancelled')
        resumed = self.open('withdrawn', self.runner.database())
        self.addCleanup(resumed.close)
        flow = resumed.flow
        self.assertEqual(len(resumed.read_station('TS01')['queues']['reconciliation_required']), 1)
        envelope = flow.envelope('Cancelled')
        location = {'kind': 'endpoint', 'endpoint_id': envelope['source_endpoint']}
        flow.act('reconcile', owner(flow.state), 'Located', order_id='Cancelled',
                 outcome='not_performed', location=location, manifest=envelope['manifest'],
                 reason='Synthetic operator confirmed the original station slot')
        restored = self.open('confirmed', resumed.database())
        self.addCleanup(restored.close)
        state = restored.flow.state
        view = restored.read_station('TS01')
        self.assertEqual(view['queues']['reconciliation_required'], [])
        retained, = view['queues']['cancelled_reconciled']
        self.assertEqual(retained['rack_id'], rack)
        self.assertIsNone(retained['next_step'])
        self.assertFalse(retained['pickup_dispatched'])
        self.assertEqual(view['pickup_requests'], [])
        self.assertNotIn(retained['slot_id'], view['available_slots'])
        local, = view['inventory']
        self.assertEqual(local['orders'], [])
        item, = local['items']
        self.assertEqual((item['id'], item['location'], item['order_id']), (rack, retained['slot_id'], 'Cancelled'))
        self.assertEqual(state['transport']['rack_placements'][rack], location)
        self.assertEqual(state['transport']['outbox'][envelope['job_id']]['status'], 'withdrawn')
        self.assertNotIn(rack, [row['rack_id'] for row in restored.read('IEGT')['create_options']['racks']])
        with self.assertRaisesRegex(TaskError, 'ready'):
            self.act('Cancelled', 'pickup', runner=restored)
        self.assertEqual(restored.flow.state, state)

    def test_occupied_pickup_destination_keeps_the_rack_ready_at_the_station(self):
        self.deliver('Manual', 'SYN.Async.Rack01')
        for action in ('station_receive', 'station_start', 'station_finish'):
            self.act('Manual', action, 'TS01')
        self.runner.request('IEGT', {'order_id': 'Direct', 'request_id': 'Direct.Request', 'rack_id': 'SYN.Async.Rack02'})
        for action in ('release', 'transport', 'accept'):
            self.act('Direct', action)
        before = self.runner.flow.state
        with self.assertRaises(TaskError):
            self.act('Manual', 'pickup')
        self.assertEqual(self.runner.flow.state, before)
        self.assertEqual(self.runner.read_station('TS01')['pickup_requests'][0]['order_id'], 'Manual')

    def test_display_mounts_bind_to_both_modelled_work_rooms(self):
        walls = compile_walls(load_definition(HUMAN_STATION_SOURCE))
        stations = {wall['station_id']: wall for wall in walls if 'station_id' in wall}
        self.assertEqual({key: (row['level_id'], row['area_id']) for key, row in stations.items()},
                         {'TS01': ('OG3', 'R3_003'), 'DeliveryEG04': ('EG', 'R0_004')})
        self.assertTrue(all([monitor['role'] for monitor in row['monitors']] == ['human_station']
                            for row in stations.values()))

    def test_station_must_belong_to_the_bound_source_department(self):
        profile = json.loads(HUMAN_STATION_SOURCE.read_bytes())
        with tempfile.TemporaryDirectory(dir=ROOT) as directory:
            path = Path(directory) / 'other.json'
            for value in ('Other', 'Logistics'):
                profile['stations'][0]['department_id'] = value
                path.write_text(json.dumps(profile), encoding='utf-8')
                with self.assertRaisesRegex(TaskError, 'assigned source department'):
                    load_definition(path)

    def test_multiple_stations_cannot_occupy_one_monitor_mount(self):
        definition = load_definition(HUMAN_STATION_SOURCE)
        station = definition['stations']['TS01']
        definition['stations']['Another'] = {**station, 'id': 'Another'}
        with self.assertRaisesRegex(ValueError, 'only one mounting'):
            compile_walls(definition)
