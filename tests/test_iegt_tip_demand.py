"""Exercise demand projections and races against the real synthetic work-order journal."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from threading import Barrier
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

from department_orders_view import owner
import iegt_plate_demand as demand
import iegt_tip_orders as tips
from manual_tasks import Journal, TaskError
from work_order_sources import TIP_DEMAND_SOURCE
from work_orders import WorkOrders


MEDIUM = 'tip_200_ul'
FIRST = 'AutoTips.PS01.tip_200_ul.1'


def plate(key):
    return {'routine_id': 'PreparePlate', 'order_id': key, 'map_id': 'PS01.Matrix96'}


def box(key, station='PS01'):
    return {'routine_id': tips.ID, 'order_id': key, 'station_id': station, 'variant': MEDIUM}


class PlateDemandTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.store = Path(directory.name) / 'orders.sqlite'
        self.journal = Journal(self.store)
        self.addCleanup(self.journal.close)
        self.flow = WorkOrders.create(self.journal, 'Orders', TIP_DEMAND_SOURCE)
        self.principal = owner(self.flow.state)
        self.flow.act('admit', self.principal, 'Admit')

    def request(self, args):
        return self.flow.act('request', self.principal, 'Request.' + args['order_id'], **args)

    def act(self, key, step):
        return self.flow.act('result_step', self.principal, step + '.' + key, order_id=key, step=step)

    def assert_boxes(self, **expected):
        report = self.flow.report()
        orders = [o for o in report['orders'].values() if o['order_id'].startswith(demand.PREFIX)]
        self.assertTrue(all(o['parameters'] == {'station_id': 'PS01', 'variant': MEDIUM} for o in orders))
        self.assertEqual(Counter(o['status'] for o in orders), expected)
        return report

    def test_fifo_start_and_newest_cancellation_first(self):
        self.request(plate('Z'))
        self.request(plate('A'))
        view = self.assert_boxes(reserved=2, waiting_for_stock=3)['plate_demand']
        self.assertEqual(view['A']['waiting_reason'], 'prior_plate')
        self.assertEqual(view['Z']['orders'], {FIRST: 96, FIRST[:-1] + '2': 96})
        self.assertEqual(sum(view['A']['orders'].values()), 240)
        with self.assertRaises(TaskError):
            self.act('A', 'open_boxes')
        with self.assertRaises(TaskError):
            self.flow.advance_tip_mock(self.principal, 'Attempt', order_id=FIRST, step='cancel')
        with self.assertRaises(TaskError):
            self.request(box(demand.PREFIX + 'Manual'))
        with self.assertRaises(TaskError):
            self.flow.act('request', self.principal, FIRST + '.Cancel', **box('Manual'))
        self.act('Z', 'cancel_plate')
        report = self.assert_boxes(reserved=2, cancelled=3)
        self.assertEqual(report['plate_demand']['A']['orders'], view['Z']['orders'])
        requests = self.flow.state['requests']
        revisions = [requests[FIRST[:-1] + str(i) + '.Cancel']['committed_revision'] for i in (5, 4, 3)]
        self.assertEqual(revisions, sorted(revisions))
        self.act('A', 'cancel_plate')
        self.assert_boxes(cancelled=5)

    def test_second_station_competes_but_does_not_cover_plate(self):
        self.request(box('Manual', 'PS02'))
        self.request(plate('A'))
        report = self.assert_boxes(reserved=1, waiting_for_stock=1)
        self.assertNotIn('Manual', report['plate_demand']['A']['orders'])

    def test_interrupted_pickup_counts_as_outstanding_without_replacement(self):
        self.request(plate('A'))
        self.flow.advance_tip_mock(self.principal, 'Pickup', order_id=FIRST, step='supply')
        self.flow = WorkOrders.open(self.journal, 'Orders', resume=True, principal=self.principal)
        report = self.assert_boxes(reconciliation_required=1, reserved=1)
        self.assertEqual(report['plate_demand']['A']['orders'][FIRST], 96)
        self.assertEqual(len(report['tip_supply']['jobs']), 1)
        self.act('A', 'cancel_plate')
        self.assert_boxes(reconciliation_required=1, cancelled=1)

    def test_manual_ps01_supply_counts_and_survives_cancellation(self):
        self.request(box('Manual'))
        self.request(plate('A'))
        report = self.assert_boxes(reserved=1)
        self.assertEqual(report['plate_demand']['A']['orders'], {'Manual': 96, FIRST: 96})
        self.act('A', 'cancel_plate')
        self.assertEqual(self.assert_boxes(cancelled=1)['orders']['Manual']['status'], 'reserved')

    def test_postcommit_failure_is_repaired_by_resume_or_next_write_never_read(self):
        append = self.journal.append

        def fail_auto(run_id, revision, kind, payload, state, **kwargs):
            if payload['request_id'].startswith(demand.PREFIX):
                raise OSError('Interrupted after plate commit')
            return append(run_id, revision, kind, payload, state, **kwargs)

        with patch.object(self.journal, 'append', fail_auto), self.assertLogs('work_orders', level='WARNING'):
            receipt = self.request(plate('A'))
        before = WorkOrders.open(self.journal, 'Orders').report()
        self.assertEqual(list(before['orders']), ['A'])
        self.assert_boxes()
        self.flow = WorkOrders.open(self.journal, 'Orders', resume=True, principal=self.principal)
        self.assertEqual(self.request(plate('A')), receipt)
        self.assert_boxes(reserved=2)
        with patch.object(self.journal, 'append', fail_auto), self.assertLogs('work_orders', level='WARNING'):
            self.request(plate('B'))
        self.assert_boxes(reserved=2)
        self.request(plate('B'))
        self.assert_boxes(reserved=2, waiting_for_stock=3)

    def race(self, keys, gated_ids):
        barrier = Barrier(2, timeout=60)
        attempts = []

        class Writer(Journal):
            first = True

            def append(self, run_id, revision, kind, payload, state, **kwargs):
                if self.first and payload['request_id'] in gated_ids:
                    self.first = False
                    attempts.append(revision)
                    barrier.wait()
                return super().append(run_id, revision, kind, payload, state, **kwargs)

        def compete(key):
            with Writer(self.store) as writer:
                client = WorkOrders(writer, self.flow.run_id, self.flow.session)
                return client.act('request', self.principal, 'Request.' + key, **plate(key))

        with ThreadPoolExecutor(max_workers=2) as pool:
            receipts = list(pool.map(compete, keys))
        self.assertEqual(len(attempts), 2)
        self.assertEqual(attempts[0], attempts[1])
        return receipts

    def test_two_writers_propose_the_same_automatic_sequence(self):
        with patch.object(self.flow, '_restock'):
            self.request(plate('A'))
        left, right = self.race(('A', 'A'), {FIRST + '.Create'})
        self.assertEqual(left, right)
        report = self.assert_boxes(reserved=2)
        self.assertEqual(set(report['orders']), {'A', FIRST, FIRST[:-1] + '2'})
        self.assertEqual(report['event_count'], 5)

    def test_two_plate_requests_retry_against_the_current_revision(self):
        self.race(('A', 'B'), {'Request.A', 'Request.B'})
        self.assert_boxes(reserved=2, waiting_for_stock=3)

    def test_seated_box_keeps_assignment_until_later_quarantine(self):
        self.request(plate('A'))
        for step in ('supply', 'place', 'deliver', 'seat'):
            self.flow.advance_tip_mock(self.principal, step, order_id=FIRST, step=step)
        seated = self.assert_boxes(completed=1, reserved=1)
        self.assertEqual(seated['plate_demand']['A']['orders'][FIRST], 96)
        self.assertEqual(seated['plate_demand']['A']['deficit'][MEDIUM], 96)
        self.flow.act('quarantine_box', self.principal, 'Hold', carrier_id=seated['orders'][FIRST]['carrier_id'],
                      reason='Damaged box', evidence='test_fixture')
        report = self.assert_boxes(completed=1, reserved=1, waiting_for_stock=1)
        self.assertNotIn(FIRST, report['plate_demand']['A']['orders'])
        self.assertEqual(report['plate_demand']['A']['deficit'][MEDIUM], 192)


class SyntheticCounts(unittest.TestCase):
    def test_all_variants_round_up_after_aggregating_and_deduct_pending(self):
        row = {'tip_10_ul': 49, 'tip_200_ul': 240, 'tip_1000_ul': 97}
        free = {'tip_10_ul': 1, 'tip_200_ul': 48, 'tip_1000_ul': 2}
        self.assertEqual(demand.shortage([row, row], free, {'tip_10_ul': 1, 'tip_1000_ul': 3}),
                         {'tip_10_ul': 1, 'tip_200_ul': 5, 'tip_1000_ul': 0})
        self.assertEqual(demand.shortage([], free, {}), dict.fromkeys(row, 0))
