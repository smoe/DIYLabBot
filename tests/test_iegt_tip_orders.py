"""Race two independent SQLite writers for the same last PS01 box."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from pathlib import Path
import sys
import tempfile
from threading import Barrier
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

import async_transport_domain as transport
from department_order_browser import BrowserOrders
from department_orders_view import RequestError, advance_order, owner
import iegt_tip_orders as tips
from manual_tasks import Journal, TaskError, digest
from work_order_sources import HUMAN_STATION_SOURCE
from work_orders import WorkOrders


def request(order, station, variant):
    return dict(order_id=order, routine_id='TipBoxReplenishment', station_id=station, variant=variant)


def advance(flow, order, step):
    return advance_order(flow, 'IEGT', dict(order_id=order, step=step, request_id=order + '.' + step))['order']


class TipOrdersTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)

    def test_two_connections_race_for_last_box_in_each_size(self):
        for size in (10, 200, 1000):
            variant = f'tip_{size}_ul'
            store = self.root / f'orders-{size}.sqlite'
            with self.subTest(size=size), Journal(store) as journal:
                flow = WorkOrders.create(journal, 'Race')
                principal = owner(flow.state)
                flow.act('admit', principal, 'Admit')
                if size == 200:
                    # The normal RF02 fixture contains two fresh 200 µl boxes.
                    flow.act('request', principal, 'First', **request('First', 'PS01', variant))
                    for action in ('supply', 'deliver', 'seat'):
                        advance(flow, 'First', action)
                    self.assertEqual(flow.state['orders']['First']['status'], 'completed')

                start = Barrier(2, timeout=30)
                attempts = {'PS01': [], 'PS02': []}

                class Writer(Journal):
                    def append(self, run_id, revision, kind, payload, state, **kwargs):
                        # Force both readers to reach the real CAS with the same revision.
                        log = attempts[payload['arguments']['station_id']]
                        log.append(revision)
                        if len(log) == 1:
                            start.wait()
                        return super().append(run_id, revision, kind, payload, state, **kwargs)

                def compete(station):
                    with Writer(store) as writer:
                        client = WorkOrders(writer, flow.run_id, flow.session)
                        return client.act('request', principal, 'Request.' + station,
                                          **request(station, station, variant))['result']['order']

                with ThreadPoolExecutor(max_workers=2) as pool:
                    orders = list(pool.map(compete, ('PS01', 'PS02')))
                self.assertEqual(attempts['PS01'][0], attempts['PS02'][0])
                self.assertEqual(sorted(map(len, attempts.values())), [1, 2])
                self.assertCountEqual([row['status'] for row in orders], ['reserved', 'waiting_for_stock'])
                winner, waiting = sorted(orders, key=lambda row: row['status'])
                box = winner['box_id']
                self.assertEqual(box, 'Fresh200B' if size == 200 else 'Fresh' + str(size))
                self.assertIsNone(waiting['carrier_id'])
                self.assertEqual(waiting['waiting_reason'], 'stock_shortage')
                win, wait = winner['order_id'], waiting['order_id']
                with self.assertRaises(TaskError):
                    advance(flow, wait, 'supply')
                state, revision = journal.get_current(flow.run_id)
                for station in attempts:
                    flow.act('request', principal, 'Request.' + station, **request(station, station, variant))
                self.assertEqual(journal.get_current(flow.run_id)[1], revision)
                self.assertEqual(advance(flow, win, 'cancel')['status'], 'cancelled')
                state = flow.state
                self.assertEqual(state['orders'][wait]['status'], 'reserved')
                self.assertEqual(state['orders'][wait]['box_id'], box)
                self.assertFalse(state['tips']['demands'][win]['allocations'])
                for step, status in (('supply', 'staged'), ('deliver', 'delivered'), ('seat', 'completed')):
                    result = advance(flow, wait, step)
                    self.assertEqual(result['status'], status)
                    self.assertEqual(advance(flow, wait, step), result)
                report = WorkOrders.open(journal, flow.run_id).report()
                supply = report['tip_supply']
                jobs = [job for job in supply['jobs'].values() if job['manifest']['payload_id'] == box]
                self.assertEqual(len(jobs), 3)
                for job in jobs:
                    self.assertEqual(job['phase'], 'completed')
                    self.assertEqual(set(job['receipts']), set(transport.ROLES))
                    self.assertEqual(job['manifest']['variant'], variant)
                self.assertEqual([job['target_endpoint'] for job in jobs if job['agent_id'] == 'TR01'],
                                 [wait + '.InfeedTips'])
                self.assertTrue(result['location']['endpoint_id'].startswith(wait + '.S'))
                self.assertEqual(supply['placements'][winner['carrier_id']], result['location'])
                self.assertGreaterEqual(supply['available_tips'][wait][variant], 96)
                flow.act('request', principal, 'Later', **request('Later', win, variant))
                self.assertEqual(flow.state['orders']['Later']['status'], 'waiting_for_stock')

    def test_after_pickup_restart_holds_box_until_explicit_reconciliation(self):
        profile = HUMAN_STATION_SOURCE
        stamp = digest(profile.read_bytes())
        browser = BrowserOrders(self.root / 'session.db', profile, stamp)
        self.addCleanup(browser.close)
        flow = browser.flow
        principal = owner(flow.state)
        for station in ('PS01', 'PS02'):
            browser.request('IEGT', dict(request_id='New.' + station, **request(station, station, 'tip_10_ul')))
        advance(flow, 'PS01', 'supply')
        flow.act('tip_step', principal, 'Deliver', order_id='PS01', step='deliver')
        messages = tips.mock_messages(flow.state, 'PS01')
        flow.act('tip_receipts', principal, 'PickedUp', order_id='PS01', messages=messages[:3])
        before = flow.state['orders']['PS01']
        self.assertEqual(before['location'], {'kind': 'agent', 'agent_id': 'TR01'})
        for step in ('cancel', 'deliver', 'seat'):
            with self.assertRaises(TaskError):
                advance(flow, 'PS01', step)
        restored = BrowserOrders(self.root / 'restored.db', profile, stamp, browser.database())
        self.addCleanup(restored.close)
        flow = restored.flow
        state = flow.state
        self.assertEqual(state['orders']['PS01']['status'], 'reconciliation_required')
        self.assertEqual(state['orders']['PS02']['status'], 'waiting_for_stock')
        self.assertEqual(state['orders']['PS01']['location'], before['location'])
        self.assertEqual(len(state['tips']['transport']['jobs']), 2)
        with self.assertRaises(TaskError):
            advance(flow, 'PS01', 'deliver')
        with self.assertRaises(TaskError):
            tips.mock_messages(state, 'PS01')
        job = state['tips']['transport']['jobs'][before['job_id']]
        reconcile = dict(order_id='PS01', job_id=job['job_id'], outcome='performed',
                         location={'kind': 'endpoint', 'endpoint_id': job['target_endpoint']},
                         reason='Explicit fixture observation', evidence='test_fixture')
        with self.assertRaises(TaskError):
            flow.act('tip_reconcile', principal, 'Reconcile', **reconcile, manifest={})
        flow.act('tip_reconcile', principal, 'Reconcile', **reconcile, manifest=job['manifest'])
        report = flow.report()
        self.assertEqual(report['orders']['PS01']['status'], 'cancelled_reconciled')
        self.assertEqual(report['orders']['PS02']['status'], 'waiting_for_stock')
        self.assertEqual(len(report['tip_supply']['jobs']), 2)
        self.assertFalse(report['passed'])

    def test_competing_request_between_dispatch_and_receipt_reuses_the_original_messages(self):
        store = self.root / 'receipts.sqlite'
        with Journal(store) as journal, Journal(store) as second:
            flow = WorkOrders.create(journal, 'Race')
            principal = owner(flow.state)
            flow.act('admit', principal, 'Admit')
            flow.act('request', principal, 'Request', **request('A', 'PS01', 'tip_10_ul'))
            other = WorkOrders(second, flow.run_id, flow.session)
            append = journal.append
            receipts = []

            def insert_competitor(run_id, revision, kind, payload, state):
                if kind == 'work_order.tip_receipts':
                    receipts.append(payload)
                    if len(receipts) == 1:
                        other.act('request', principal, 'Other', **request('B', 'PS02', 'tip_10_ul'))
                return append(run_id, revision, kind, payload, state)

            with patch.object(journal, 'append', side_effect=insert_competitor), \
                    patch.object(tips, 'mock_messages', wraps=tips.mock_messages) as submit:
                self.assertEqual(advance(flow, 'A', 'supply')['status'], 'staged')
                self.assertEqual(advance(flow, 'A', 'supply')['status'], 'staged')
                self.assertEqual(submit.call_count, 1)
            self.assertEqual(len(receipts), 2)
            self.assertEqual(receipts[0], receipts[1])
            report = flow.report()
            self.assertEqual(len(report['tip_supply']['jobs']), 1)
            self.assertEqual(report['orders']['B']['status'], 'waiting_for_stock')
            advance(flow, 'A', 'deliver')
            advance(flow, 'A', 'seat')
            late = deepcopy(receipts[0]['arguments']['messages'][-1])
            late['request_id'] = 'Late'
            late['args']['observation']['observation_id'] = 'Late'
            late['args']['checks']['supported'] = False
            flow.act('tip_receipts', principal, 'Late', order_id='A', messages=[late])
            held = flow.report()
            job = held['tip_supply']['jobs'][late['args']['job_id']]
            self.assertEqual((job['phase'], job['control']), ('completed', 'held'))
            self.assertEqual(held['orders']['A']['status'], 'reconciliation_required')
            self.assertEqual(held['orders']['A']['steps']['supply']['output'],
                             report['orders']['A']['steps']['supply']['output'])
            self.assertFalse(held['passed'])

    def test_isolation_after_reconciliation_clears_the_shared_outfeed(self):
        with Journal(self.root / 'clear.sqlite') as journal:
            flow = WorkOrders.create(journal, 'Clear')
            principal = owner(flow.state)
            flow.act('admit', principal, 'Admit')
            flow.act('request', principal, 'First', **request('A', 'PS01', 'tip_10_ul'))
            flow.act('tip_step', principal, 'Stage', order_id='A', step='supply')
            flow = WorkOrders.open(journal, flow.run_id, resume=True, principal=principal)
            order = flow.state['orders']['A']
            job = flow.state['tips']['transport']['jobs'][order['job_id']]
            with self.assertRaises(TaskError):
                advance(flow, 'A', 'isolate')
            flow.act('tip_reconcile', principal, 'Reconciled', order_id='A', job_id=job['job_id'],
                     outcome='performed', location={'kind': 'endpoint', 'endpoint_id': job['target_endpoint']},
                     manifest=job['manifest'], reason='Carrier observed at RF02 outfeed', evidence='test_fixture')
            flow.act('request', principal, 'Other', **request('B', 'PS02', 'tip_1000_ul'))
            with self.assertRaises(TaskError):
                advance(flow, 'B', 'supply')
            self.assertEqual(advance(flow, 'A', 'isolate')['status'], 'cancelled_reconciled')
            self.assertIn(order['carrier_id'], flow.report()['tip_supply']['quarantined'])
            self.assertEqual(advance(flow, 'B', 'supply')['status'], 'staged')
            self.assertEqual(WorkOrders.open(journal, flow.run_id).state['orders']['A']['status'],
                             'cancelled_reconciled')

    def test_department_scope_input_validation_and_fifo_cancel(self):
        browser = BrowserOrders(self.root / 'session.db', HUMAN_STATION_SOURCE,
                                digest(HUMAN_STATION_SOURCE.read_bytes()))
        self.addCleanup(browser.close)
        args = dict(request_id='New', **request('A', 'PS01', 'tip_1000_ul'))
        with self.assertRaises(RequestError):
            browser.request('Other', args)
        for change in ({'station_id': 'RF02'}, {'station_id': 'Unknown'}, {'variant': 'tip_100_ul'},
                       {'rack_id': 'Injected'}):
            with self.assertRaises(TaskError):
                browser.request('IEGT', {**args, **change})
        self.assertNotIn('tips', browser.flow.state)
        browser.request('IEGT', args)
        with self.assertRaises(TaskError):
            browser.request('IEGT', {**args, 'station_id': 'PS02'})
        for key in ('Z', 'B'):
            browser.request('IEGT', {**args, 'order_id': key, 'request_id': key, 'station_id': 'PS02'})
        self.assertEqual(browser.read('Other')['orders'], [])
        with self.assertRaises(TaskError):
            browser.advance('Other', dict(order_id='A', request_id='Other', step='cancel'))
        advance(browser.flow, 'A', 'cancel')
        self.assertEqual(browser.flow.state['orders']['Z']['status'], 'reserved')
        self.assertEqual(browser.flow.state['orders']['B']['status'], 'waiting_for_stock')
        advance(browser.flow, 'Z', 'cancel')
        self.assertEqual(browser.flow.state['orders']['B']['status'], 'reserved')


if __name__ == '__main__':
    unittest.main()
