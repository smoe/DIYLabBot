"""IEGT return workflows share the T1 manifest, custody and recovery checks."""
import copy
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

import async_transport_domain as transport
from async_transport_adapters import HumanTeleportMock
from department_order_browser import BrowserOrders
from department_orders_view import RequestError, owner
from iegt_rack_orders import confirmation
from manual_tasks import TaskError, digest
from work_order_sources import HUMAN_STATION_SOURCE


class RackReturnTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        self.open_session()
        self.pilot = self.session.flow.state['definition']['pilot']
        self.rack = self.pilot['rack_id']

    def open_session(self, name='initial', database=None):
        self.session = BrowserOrders(self.directory / (name + '.sqlite'), HUMAN_STATION_SOURCE,
                                     digest(HUMAN_STATION_SOURCE.read_bytes()), database)
        self.addCleanup(self.session.close)
        self.flow = self.session.flow
        self.owner = owner(self.flow.state)

    def request(self, routine, order='OrderA', rack=None):
        return self.session.request('IEGT', {'order_id': order, 'request_id': 'Request.' + order,
                                            'rack_id': rack or self.rack, 'routine_id': routine})['order']

    def advance(self, step, order='OrderA'):
        return self.session.advance('IEGT', {'order_id': order, 'request_id': step + '.' + order,
                                            'step': step})['order']

    def deliver(self, routine='ReturnRack', order='OrderA'):
        self.assertEqual(self.request(routine, order)['status'], 'requested')
        self.assertEqual(self.advance('release', order)['status'], 'released')
        self.assertEqual(self.advance('transport', order)['status'], 'awaiting_acceptance')
        with self.assertRaises(TaskError):
            self.flow.act('dispatch_return', self.owner, 'Skip.' + order, order_id=order)
        return self.advance('accept', order)

    def test_round_trip_holds_home_and_accepts_both_deliveries_before_reuse(self):
        self.assertEqual(self.deliver()['status'], 'ready_for_return')
        state = self.flow.state
        home = transport._place_key(state['definition']['transport_definition'], self.pilot['source_endpoint'])
        self.assertIn(home, state['resources'])
        self.assertNotIn(home, state['transport']['resources'])
        self.assertFalse(self.flow.report()['passed'])
        with self.assertRaises((RequestError, TaskError)):
            self.request('ReturnRack', 'Busy')
        self.assertEqual(self.advance('dispatch_return')['status'], 'awaiting_return_receipt')
        self.advance('dispatch_return')
        self.assertFalse(self.flow.report()['passed'])
        env = self.flow.envelope('OrderA')
        self.assertEqual(env['target_endpoint'], self.pilot['source_endpoint'])
        for principal, manifest in ((env['source_principal'], env['manifest']),
                                    (env['target_principal'], env['manifest'][::-1])):
            with self.assertRaises(TaskError):
                self.flow.act('receive_return', principal, 'BadReceipt', order_id='OrderA',
                              rack_id=self.rack, endpoint_id=env['target_endpoint'], manifest=manifest)
        self.assertEqual(self.advance('receive_return')['status'], 'completed')
        report = self.flow.report()
        self.assertTrue(report['passed'])
        self.assertEqual(len(report['transport']['jobs']), 2)
        for job in report['transport']['jobs'].values():
            self.assertEqual(set(job['receipts']), set(transport.ROLES))
            self.assertEqual(job['manifest'], env['manifest'])
        self.assertEqual(report['transport']['inventory'], state['transport']['inventory'])
        self.assertEqual(self.deliver(order='OrderB')['status'], 'ready_for_return')
        self.assertEqual(self.flow.report()['orders']['OrderA']['status'], 'completed')

    def test_cycle_is_station_bound_and_must_match_each_vessel_and_slot(self):
        for invalid in ('SYN.Assist.Rack03', 'SYN.Assist.Supplies01'):
            with self.assertRaises(TaskError):
                self.flow.act('request', self.owner, 'Invalid', order_id='Invalid', routine_id='CentrifugeReturn',
                              rack_id=invalid, source_endpoint=self.flow.state['transport']['rack_placements'][invalid]['endpoint_id'])
        self.assertEqual(self.deliver('CentrifugeReturn')['status'], 'awaiting_cycle')
        env = self.flow.envelope('OrderA')
        observation = confirmation(self.flow.state['orders']['OrderA'])
        with self.assertRaises(TaskError):
            self.flow.act('dispatch_return', self.owner, 'Early', order_id='OrderA')
        with self.assertRaises(TaskError):
            self.flow.act('cycle', self.owner, 'WrongRole', order_id='OrderA', observation=observation)
        misplaced = copy.deepcopy(observation)
        misplaced['returned'][0]['place_id'], misplaced['returned'][1]['place_id'] = (
            misplaced['returned'][1]['place_id'], misplaced['returned'][0]['place_id'])
        for invalid in (misplaced, {**observation, 'cycle_completed': False},
                        {**observation, 'standstill': False}, {**observation, 'standstill': 1},
                        {**observation, 'loaded': []}, {**observation, 'order_id': 'Other'}):
            with self.assertRaises(TaskError):
                self.flow.act('cycle', env['target_principal'], 'BadCycle', order_id='OrderA', observation=invalid)
        self.assertEqual(self.advance('cycle')['status'], 'ready_for_return')
        self.open_session('restored', self.session.database())
        self.assertEqual(self.advance('dispatch_return')['status'], 'awaiting_return_receipt')
        self.assertEqual(self.advance('receive_return')['status'], 'completed')
        report = self.flow.report()
        self.assertTrue(report['passed'])
        cycle = report['orders']['OrderA']['steps']['cycle']['output']
        self.assertEqual(cycle['observation']['returned'], env['manifest'])
        self.assertEqual(cycle['principal'], env['target_principal'])

    def interrupt_delivery(self, operation):
        self.flow.act(operation, self.owner, 'Dispatch', order_id='OrderA')
        env = self.flow.envelope('OrderA')
        for message in HumanTeleportMock(env['agent_id']).submit(env):
            args = dict(message['args'])
            if args.get('observation', {}).get('role') == 'delivery_accept':
                continue
            args.pop('job_id')
            self.flow.act(message['operation'], message['principal'], message['request_id'], order_id='OrderA', **args)
        self.open_session('interrupted', self.session.database())
        self.assertEqual(self.flow.state['orders']['OrderA']['status'], 'reconciliation_required')
        with self.assertRaises(TaskError):
            self.flow.act(operation, self.owner, 'DoNotRepeat', order_id='OrderA')
        self.flow.act('reconcile', self.owner, 'TargetConfirmed', order_id='OrderA', outcome='performed',
                      location={'kind': 'endpoint', 'endpoint_id': env['target_endpoint']},
                      manifest=env['manifest'], reason='Explicit synthetic observation at the destination')

    def test_interrupted_return_requires_reconciliation_and_a_separate_receipt(self):
        self.deliver()
        self.interrupt_delivery('dispatch_return')
        self.assertEqual(self.flow.state['orders']['OrderA']['status'], 'awaiting_return_receipt')
        self.assertEqual(self.advance('receive_return')['status'], 'completed_after_reconciliation')
        report = self.flow.report()
        self.assertTrue(report['passed'])
        self.assertEqual(len(report['transport']['outbox']), 2)

    def test_outbound_reconciliation_still_requires_acceptance_cycle_and_return(self):
        self.request('CentrifugeReturn')
        self.advance('release')
        self.interrupt_delivery('dispatch')
        self.assertEqual(self.flow.state['orders']['OrderA']['status'], 'awaiting_reconciled_acceptance')
        with self.assertRaises(TaskError):
            self.advance('cycle')
        self.assertEqual(self.advance('accept')['status'], 'awaiting_cycle')
        self.advance('cycle')
        self.advance('dispatch_return')
        self.assertEqual(self.advance('receive_return')['status'], 'completed_after_reconciliation')
        self.assertTrue(self.flow.report()['passed'])


if __name__ == '__main__':
    unittest.main()
