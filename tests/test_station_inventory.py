"""Verify the read-only IEGT inventory against synthetic work-order journals."""
from copy import deepcopy
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

from department_orders_view import DepartmentView, owner
import iegt_plate_demand as demand
from manual_tasks import Journal
import ps01_logistics as ps
from work_order_sources import HUMAN_STATION_SOURCE, SOURCE, TIP_DEMAND_SOURCE
from work_orders import WorkOrders


def tips(station, size=200):
    return next(row for row in station['tips'] if row['variant'] == f'tip_{size}_ul')


def items(station):
    return {row['id']: row for row in station['items']}


def shipments(station):
    return {row['order_id']: row for row in station['orders']}


class StationInventoryTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)

    def create(self, source=TIP_DEMAND_SOURCE, *, admit=True):
        self.journal = Journal(self.root / (source.stem + '.sqlite'))
        self.addCleanup(self.journal.close)
        self.flow = WorkOrders.create(self.journal, 'Orders', source)
        self.principal = owner(self.flow.state)
        if admit:
            self.flow.act('admit', self.principal, 'Admit')

    def read(self):
        state, revision = self.journal.get_current(self.flow.run_id)
        owners = self.journal.owners()
        view = DepartmentView(state, 'IEGT')
        inventory = view.snapshot(True)['inventory']
        self.assertEqual(inventory, view.snapshot(False)['inventory'])
        with patch.object(demand, 'projections', side_effect=AssertionError('Outside the service department')):
            self.assertNotIn('inventory', DepartmentView(state, 'Other').snapshot(True))
        self.assertEqual((state, revision), self.journal.get_current(self.flow.run_id))
        self.assertEqual(owners, self.journal.owners())
        stations = {row['station_id']: row for row in inventory}
        self.assertEqual(len(inventory), len(stations))
        return stations

    def plate(self, key='A'):
        self.flow.act('request', self.principal, 'Request.' + key, order_id=key,
                      routine_id='PreparePlate', map_id='PS01.Matrix96')

    def manual_box(self, key, station='PS01'):
        self.flow.act('request', self.principal, 'Request.' + key, order_id=key,
                      routine_id='TipBoxReplenishment', station_id=station, variant='tip_200_ul')

    def advance(self, key, step):
        self.flow.advance_tip_mock(self.principal, step + '.' + key, order_id=key, step=step)

    def assert_counts(self, row, **expected):
        self.assertEqual({key: row[key] for key in expected}, expected)

    def test_initial_split_and_unbound_stations(self):
        self.create(admit=False)
        before = self.read()
        for key in ('PS01', 'PS02', 'TipStore01'):
            self.assertIsNone(before[key]['tips'])
        self.assertNotIn('tips', self.flow.state)
        self.flow.act('admit', self.principal, 'Admit')
        rows = self.read()
        self.assertEqual(rows['TipStore01']['label'], 'RightBench.Bay1.Level1')
        self.assertEqual([key for key, row in rows.items() if row['kind'] == 'store'], ['TipStore01'])
        for size, free, boxes in ((10, 68, 1), (200, 48, 2), (1000, 96, 1)):
            self.assert_counts(tips(rows['PS01'], size), free=free, reserved=0, demand=0, deficit=0, order_boxes=0)
            self.assert_counts(tips(rows['PS02'], size), free=0, demand=None, deficit=None, order_boxes=None)
            self.assert_counts(tips(rows['TipStore01'], size), free_boxes=boxes, reserved_boxes=0)
        self.assertEqual(rows['PS02']['items'], [])
        self.assertIn('unbekannt', items(rows['PS01'])['Rack01']['state'])
        for key in ('CF01', 'DNAAnalytics', 'TapeStation', 'PipettingManual01'):
            self.assertEqual(rows[key]['kind'], 'unbound')
            self.assertNotIn('tips', rows[key])

    def test_legacy_profiles_await_first_request_and_never_infer_plate_demand(self):
        for source in (SOURCE, HUMAN_STATION_SOURCE):
            with self.subTest(source=source.name):
                self.create(source)
                rows = self.read()
                for key in ('PS01', 'PS02', 'RF02'):
                    self.assertIsNone(rows[key]['tips'])
                self.assertNotIn('tips', self.flow.state)
                self.manual_box('Manual')
                rows = self.read()
                self.assertNotIn('TipStore01', rows)
                self.assert_counts(tips(rows['PS01']), free=48, demand=None, deficit=None, order_boxes=None,
                                   pending_boxes=1)
                self.assert_counts(tips(rows['RF02']), free_boxes=1, reserved_boxes=1)

    def test_two_plates_share_one_deck_and_one_reserve(self):
        self.create()
        self.plate()
        self.plate('B')
        rows = self.read()
        self.assert_counts(tips(rows['PS01']), demand=480, free=48, deficit=432, pending_boxes=5,
                           incoming_boxes=2, waiting_boxes=3, held_boxes=0, order_boxes=0)
        self.assert_counts(tips(rows['PS01'], 10), demand=56, free=68, deficit=0, order_boxes=0)
        self.assert_counts(tips(rows['TipStore01']), free_boxes=0, reserved_boxes=2)

    def test_manual_order_survives_plate_cancellation_and_ps02_has_the_last_box(self):
        self.create()
        self.manual_box('Manual')
        self.manual_box('Last', 'PS02')
        self.plate()
        rows = self.read()
        self.assert_counts(tips(rows['PS01']), free=48, deficit=192, pending_boxes=2, incoming_boxes=1,
                           waiting_boxes=1, order_boxes=0)
        self.assert_counts(tips(rows['PS02']), free=0, incoming_boxes=1, order_boxes=None)
        self.assertEqual(list(shipments(rows['PS02'])), ['Last'])
        self.assertNotIn('Last', shipments(rows['PS01']))
        for step in ('supply', 'place', 'deliver', 'seat'):
            self.advance('Last', step)
        rows = self.read()
        self.assert_counts(tips(rows['PS02']), free=96, pending_boxes=0, demand=None)
        self.assert_counts(tips(rows['PS01']), free=48, deficit=192, waiting_boxes=1, order_boxes=0)
        self.assertIn('Wartet auf Bestand', [row['state'] for row in rows['PS01']['orders']])
        self.flow.act('result_step', self.principal, 'Cancel.A', order_id='A', step='cancel_plate')
        self.assertEqual(list(shipments(self.read()['PS01'])), ['Manual'])
        self.advance('Manual', 'cancel')
        rows = self.read()
        self.assert_counts(tips(rows['PS01']), pending_boxes=0, order_boxes=0, demand=0)
        self.assert_counts(tips(rows['TipStore01']), free_boxes=1, reserved_boxes=0)

    def test_reads_cannot_repair_an_interrupted_restock(self):
        self.create()
        with patch.object(self.flow, '_restock'):
            self.plate()
        self.flow = WorkOrders.open(self.journal, self.flow.run_id)
        self.assert_counts(tips(self.read()['PS01']), pending_boxes=0, order_boxes=2)
        self.assertEqual(demand.automatic_action(self.flow.state)[0], 'request')
        self.flow = WorkOrders.open(self.journal, self.flow.run_id, resume=True, principal=self.principal)
        self.assert_counts(tips(self.read()['PS01']), pending_boxes=2, order_boxes=0)
        self.assertIsNone(demand.automatic_action(self.flow.state))

    def test_pickup_recovery_and_clearance_never_promise_delivery(self):
        self.create()
        self.plate()
        key = next(iter(shipments(self.read()['PS01'])))
        self.advance(key, 'supply')
        picked = self.read()
        self.assert_counts(tips(picked['TipStore01']), free_boxes=0, reserved_boxes=1)
        self.assertNotIn('Fresh200A', items(picked['TipStore01']))
        self.assertNotIn('Fresh200A', items(picked['PS01']))
        self.assertEqual(shipments(picked['PS01'])[key]['location'], 'TipStore01.Courier')
        self.assertIn('Person', shipments(picked['PS01'])[key]['state'])
        self.flow = WorkOrders.open(self.journal, self.flow.run_id, resume=True, principal=self.principal)
        held = self.read()['PS01']
        self.assert_counts(tips(held), free=48, incoming_boxes=1, held_boxes=1, pending_boxes=2, order_boxes=0)
        self.assertEqual(shipments(held)[key]['state'], 'Abgleich erforderlich · nicht gesichert')
        state = self.flow.state
        job = state['tips']['transport']['jobs'][state['orders'][key]['job_id']]
        self.flow.act('tip_reconcile', self.principal, 'Reconciled', order_id=key, job_id=job['job_id'],
                      outcome='performed', location={'kind': 'endpoint', 'endpoint_id': job['target_endpoint']},
                      manifest=job['manifest'], reason='Observed at outfeed', evidence='test_fixture')
        self.flow.act('tip_step', self.principal, 'Clear', order_id=key, step='isolate')
        clearing = self.read()['PS01']
        self.assert_counts(tips(clearing), free=48, incoming_boxes=1, held_boxes=1, pending_boxes=2, order_boxes=0)
        self.assertIn('Räumung', shipments(clearing)[key]['state'])
        self.assertIn('nicht gesichert', shipments(clearing)[key]['state'])

    def test_seating_start_and_uncertain_consumption(self):
        self.create()
        self.plate()
        station = self.read()['PS01']
        self.assert_counts(tips(station), demand=240, free=48, deficit=192, pending_boxes=2, order_boxes=0)
        self.assert_counts(tips(station, 10), demand=28, free=68, order_boxes=0)
        self.assert_counts(tips(station, 1000), demand=0, free=96, order_boxes=0)
        first, second = shipments(station)
        for key, box, slot, free, deficit, pending in (
                (first, 'Fresh200A', 'PS01.S04', 48, 192, 2),
                (second, 'Fresh200B', 'PS01.S05', 144, 96, 1)):
            self.advance(key, 'supply')
            self.advance(key, 'place')
            self.assertEqual(items(self.read()['TipStore01'])[box]['location'], 'TipStore01.Outfeed')
            self.advance(key, 'deliver')
            received = self.read()['PS01']
            self.assertEqual(items(received)[box]['location'], 'PS01.InfeedTips')
            self.assert_counts(tips(received), demand=240, free=free, deficit=deficit,
                               pending_boxes=pending, order_boxes=0)
            self.advance(key, 'seat')
            seated = self.read()['PS01']
            self.assertEqual(items(seated)[box]['location'], slot)
            self.assertIn('unbestätigt', items(seated)[box]['state'])
            self.assert_counts(tips(seated), demand=240, free=free + 96, deficit=deficit - 96,
                               pending_boxes=pending - 1, order_boxes=0)
        self.flow.act('result_step', self.principal, 'Open', order_id='A', step='open_boxes')
        opened = self.read()['PS01']
        self.assertIn('Geöffnet', items(opened)['Fresh200A']['state'])
        self.assert_counts(tips(opened), demand=240, free=240, reserved=0)
        self.flow.act('result_step', self.principal, 'Start', order_id='A', step='start_plate')
        started = self.read()['PS01']
        self.assert_counts(tips(started), demand=0, deficit=0, free=0, reserved=240, order_boxes=0)
        self.assert_counts(tips(started, 10), demand=0, free=40, reserved=28)
        uses = ps.plate_uses(self.flow.state['tips'], 'A')
        unknown = 'Carrier.Fresh200A'
        unused = uses['Carrier.Stock200']['tip_ids'][-3:]
        used = [tip for cid, use in uses.items() if cid != unknown for tip in use['tip_ids'] if tip not in unused]
        self.flow.act('result_step', self.principal, 'Usage', order_id='A', step='confirm_usage',
                      evidence={'used_tip_ids': used, 'unused_tip_ids': unused, 'unknown_carriers': [unknown]})
        settled = self.read()['PS01']
        self.assert_counts(tips(settled), free=3, reserved=0, blocked_boxes=1, demand=0)
        status = items(settled)['Fresh200A']['state']
        self.assertIn('ungeklärt', status)
        self.assertNotRegex(status, r'\d')

    def test_quarantine_and_late_contradiction_preserve_delivery_evidence(self):
        self.create()
        self.plate()
        key = next(iter(shipments(self.read()['PS01'])))
        for step in ('supply', 'place', 'deliver', 'seat'):
            self.advance(key, step)
        self.assertEqual(tips(self.read()['PS01'])['free'], 144)
        state = self.flow.state
        order = state['orders'][key]
        self.flow.act('quarantine_box', self.principal, 'Hold', carrier_id=order['carrier_id'],
                      reason='Damaged box', evidence='test_fixture')
        self.assert_counts(tips(self.read()['PS01']), free=48, deficit=192, blocked_boxes=1, pending_boxes=2,
                           waiting_boxes=1, order_boxes=0)
        self.assertEqual(self.flow.state['orders'][key], order)
        late = deepcopy(next(r['arguments']['messages'][-1] for r in state['requests'].values()
                             if r['operation'] == 'tip_receipts'
                             and r['arguments']['messages'][-1]['args']['job_id'] == order['job_id']))
        late['request_id'] = 'Late'
        late['args']['observation']['observation_id'] = 'Late'
        late['args']['checks']['supported'] = False
        self.flow.act('tip_receipts', self.principal, 'Late', order_id=key, messages=[late])
        held = self.read()['PS01']
        self.assert_counts(tips(held), free=48, blocked_boxes=1, incoming_boxes=1, held_boxes=1, order_boxes=0)
        self.assertEqual(shipments(held)[key]['state'],
                         'Widerspruch nach Abschluss · nicht gesichert · im Pilot nicht abgleichbar')
        self.assertEqual(self.flow.state['orders'][key]['steps']['seat']['output'], order['steps']['seat']['output'])
