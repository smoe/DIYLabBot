"""Evidence for the local synthetic rack work-order pilot."""
import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

import async_transport_domain as transport
from async_transport_adapters import HumanTeleportMock, RobotTeleportMock
from manual_tasks import Journal, TaskError
from run_work_orders import DEMO_ORDER, recover_demo, start_demo
from work_order_sources import load_definition
from work_orders import WorkOrders


class WorkOrderTests(unittest.TestCase):
    def setUp(self):
        (ROOT / 'exports').mkdir(exist_ok=True)
        self.directory = tempfile.TemporaryDirectory(prefix='work-orders-', dir=ROOT / 'exports')
        self.addCleanup(self.directory.cleanup)
        self.store = Path(self.directory.name) / 'workflows.sqlite3'
        self.run_id = 'SYN.WorkOrders.Test'
        self.definition = load_definition()
        topology = self.definition['transport_definition']
        self.owner = topology['owner_principal']
        endpoints = {endpoint['id']: endpoint['principal'] for endpoint in topology['endpoints']}
        self.pilot = self.definition['pilot']
        self.source = endpoints[self.pilot['source_endpoint']]
        self.receiver = endpoints[self.pilot['target_endpoint']]

    def create(self, journal):
        flow = WorkOrders.create(journal, self.run_id, definition=self.definition)
        flow.act('admit', self.owner, 'Test.Admit')
        flow.act('request', self.owner, 'Test.Request', order_id=DEMO_ORDER)
        return flow

    def status(self, flow, order=DEMO_ORDER):
        return flow.state['orders'][order]['status']

    def accept(self, flow, envelope, request_id='Test.Accept', principal=None):
        return flow.act('accept', principal or self.receiver, request_id,
                        order_id=DEMO_ORDER, endpoint_id=envelope['target_endpoint'],
                        rack_id=envelope['rack_id'], manifest=envelope['manifest'])

    def cli(self, *arguments, success=True):
        completed = subprocess.run(
            [sys.executable, str(ROOT / 'scripts/run_work_orders.py'),
             '--store', str(self.store), *arguments],
            cwd=ROOT, text=True, capture_output=True, check=False)
        self.assertEqual(completed.returncode, 0 if success else 2,
                         completed.stdout + completed.stderr)
        return json.loads(completed.stdout if success else completed.stderr)

    def test_workflow_waits_for_acceptance_and_books_no_material_changes(self):
        with Journal(self.store) as journal:
            flow = self.create(journal)
            starting_inventory = copy.deepcopy(flow.state['transport']['inventory'])
            flow.act('release', self.source, 'Test.Release', order_id=DEMO_ORDER)
            flow.act('dispatch', self.owner, 'Test.Dispatch', order_id=DEMO_ORDER)
            envelope = flow.envelope(DEMO_ORDER)
            batch = HumanTeleportMock(envelope['agent_id']).submit(envelope)
            claim = batch[0]
            flow.act('worker_claim', claim['principal'], claim['request_id'], order_id=DEMO_ORDER,
                     claim=claim['args']['claim'])
            self.assertEqual(self.status(flow), 'transporting')
            self.assertEqual(flow.state['transport']['rack_placements'][envelope['rack_id']],
                             {'kind': 'endpoint', 'endpoint_id': envelope['source_endpoint']})
            with self.assertRaises(TaskError):
                self.accept(flow, envelope, 'Test.AcceptBeforeObservations')
            for role in transport.ROLES:
                observation = transport.observation_for(envelope, role, 'Test.' + role)
                flow.act('observe', transport.principal_for(envelope, role),
                         'Test.Observe.' + role, order_id=DEMO_ORDER, observation=observation)
            self.assertEqual(self.status(flow), 'awaiting_acceptance')
            self.assertFalse(flow.report()['passed'])
            self.accept(flow, envelope)
            self.assertEqual(self.status(flow), 'completed')
            self.assertTrue(flow.report()['passed'])
            self.assertEqual(flow.state['transport']['inventory'], starting_inventory)
            self.assertEqual(flow.state['transport']['rack_placements'][envelope['rack_id']],
                             {'kind': 'endpoint', 'endpoint_id': envelope['target_endpoint']})

    def test_request_and_dispatch_replay_preserve_the_journal_and_outbox(self):
        with Journal(self.store) as journal:
            flow = self.create(journal)
            before = journal.get_current(self.run_id)
            flow.act('request', self.owner, 'Test.Request', order_id=DEMO_ORDER)
            self.assertEqual(journal.get_current(self.run_id), before)
            with self.assertRaises(TaskError):
                flow.act('request', self.owner, 'Test.Request', order_id='Different')
            self.assertEqual(journal.get_current(self.run_id), before)

            flow.act('release', self.source, 'Test.Release', order_id=DEMO_ORDER)
            receipt = flow.act('dispatch', self.owner, 'Test.Dispatch', order_id=DEMO_ORDER)
            dispatched = journal.get_current(self.run_id)
            self.assertEqual(flow.act('dispatch', self.owner, 'Test.Dispatch',
                                      order_id=DEMO_ORDER), receipt)
            with self.assertRaises(TaskError):
                flow.act('dispatch', self.owner, 'Test.DuplicateDispatch', order_id=DEMO_ORDER)
            self.assertEqual(journal.get_current(self.run_id), dispatched)
            self.assertEqual(len(flow.state['transport']['outbox']), 1)

    def test_department_and_agent_roles_are_enforced(self):
        with Journal(self.store) as journal:
            flow = self.create(journal)
            before = journal.get_current(self.run_id)
            with self.assertRaises(TaskError):
                flow.act('release', self.receiver, 'Test.WrongRelease', order_id=DEMO_ORDER)
            self.assertEqual(journal.get_current(self.run_id), before)
            flow.act('release', self.source, 'Test.Release', order_id=DEMO_ORDER)
            with self.assertRaises(TaskError):
                flow.act('dispatch', self.source, 'Test.WrongDispatch', order_id=DEMO_ORDER)
            flow.act('dispatch', self.owner, 'Test.Dispatch', order_id=DEMO_ORDER)
            envelope = flow.envelope(DEMO_ORDER)
            before = journal.get_current(self.run_id)
            with self.assertRaises(TaskError):
                flow.act('worker_claim', self.receiver, 'Test.WrongClaim', order_id=DEMO_ORDER,
                         claim=transport.claim_for(envelope, 'Test.WrongClaim'))
            with self.assertRaises(TaskError):
                flow.act('observe', self.receiver, 'Test.WrongObservation', order_id=DEMO_ORDER,
                         observation=transport.observation_for(
                             envelope, 'pickup_accept', 'Test.WrongObservation'))
            self.assertEqual(journal.get_current(self.run_id), before)
            for role in transport.ROLES:
                flow.act('observe', transport.principal_for(envelope, role), 'Test.' + role,
                         order_id=DEMO_ORDER,
                         observation=transport.observation_for(envelope, role, 'Obs.' + role))
            waiting = journal.get_current(self.run_id)
            with self.assertRaises(TaskError):
                self.accept(flow, envelope, 'Test.WrongAccept', principal=self.owner)
            self.assertEqual(journal.get_current(self.run_id), waiting)

    def test_occupied_target_does_not_leave_a_partial_release_or_transport(self):
        with Journal(self.store) as journal:
            flow, envelope = start_demo(journal, self.run_id, self.definition, missing_receipt=False)
            self.accept(flow, envelope)
            rack = next(rack for rack in self.definition['transport_definition']['racks']
                        if rack['id'] != envelope['rack_id'] and rack['initial_endpoint'] == 'LabA.S2')
            flow.act('request', self.owner, 'Second.Request', order_id='Second',
                     rack_id=rack['id'], source_endpoint=rack['initial_endpoint'])
            before = journal.get_current(self.run_id)
            with self.assertRaisesRegex(TaskError, 'occupied'):
                flow.act('release', self.source, 'Second.Release', order_id='Second')
            self.assertEqual(journal.get_current(self.run_id), before)
            self.assertEqual(self.status(flow, 'Second'), 'requested')
            self.assertNotIn('Second', flow.state['transport']['jobs'])
            self.assertNotIn('Second', flow.state['transport']['outbox'])

    def test_restart_requires_owner_reconciliation_and_receiver_acceptance(self):
        with Journal(self.store) as journal:
            flow, envelope = start_demo(journal, self.run_id, self.definition, missing_receipt=True)
            before = flow.state['transport']
            previous_session = flow.session
            self.assertEqual(before['jobs'][DEMO_ORDER]['phase'], 'delivery_pending')
        with Journal(self.store) as journal:
            stale_writer = WorkOrders(journal, self.run_id, session=previous_session)
            flow = WorkOrders.open(journal, self.run_id, resume=True,
                                   principal=self.owner, request_id='Test.Resume')
            self.assertEqual(self.status(flow), 'reconciliation_required')
            held = journal.get_current(self.run_id)
            self.assertEqual(flow.state['transport']['jobs'][DEMO_ORDER]['claims'],
                             before['jobs'][DEMO_ORDER]['claims'])
            with self.assertRaises(TaskError):
                self.accept(flow, envelope, 'Test.EarlyAccept')
            with self.assertRaises(TaskError):
                flow.act('dispatch', self.owner, 'Test.Redispatch', order_id=DEMO_ORDER)
            with self.assertRaisesRegex(TaskError, 'Stale'):
                stale_writer.act('dispatch', self.owner, 'Demo.Dispatch', order_id=DEMO_ORDER)
            self.assertEqual(journal.get_current(self.run_id), held)

            arguments = {'order_id': DEMO_ORDER, 'outcome': 'performed',
                         'location': {'kind': 'endpoint', 'endpoint_id': envelope['target_endpoint']},
                         'manifest': envelope['manifest'], 'reason': 'Synthetic rack location observed'}
            with self.assertRaises(TaskError):
                flow.act('reconcile', self.receiver, 'Test.WrongReconcile', **arguments)
            self.assertEqual(journal.get_current(self.run_id), held)
            flow.act('reconcile', self.owner, 'Test.Reconcile', **arguments)
            self.assertEqual(self.status(flow), 'awaiting_reconciled_acceptance')
            self.assertFalse(flow.report()['passed'])
            self.accept(flow, envelope)
            self.assertEqual(self.status(flow), 'completed_after_reconciliation')
            self.assertTrue(flow.report()['passed'])
            after = flow.state['transport']
            self.assertEqual(after['outbox'][DEMO_ORDER]['envelope'], before['outbox'][DEMO_ORDER]['envelope'])
            self.assertNotIn('delivery_accept', after['jobs'][DEMO_ORDER]['receipts'])
            self.assertEqual(after['inventory'], before['inventory'])

    def test_process_exit_recovery_does_not_invoke_a_courier_again(self):
        script = """
import os
from pathlib import Path
import sys
sys.path.insert(0, str(Path.cwd() / 'scripts'))
from manual_tasks import Journal
from run_work_orders import start_demo
from work_order_sources import load_definition

with Journal(Path(sys.argv[1])) as journal:
    start_demo(journal, sys.argv[2], load_definition(), missing_receipt=True)
    os._exit(73)
"""
        child = subprocess.run([sys.executable, '-c', script, str(self.store), self.run_id],
                               cwd=ROOT, text=True, capture_output=True, check=False, timeout=15)
        self.assertEqual(child.returncode, 73, child.stdout + child.stderr)
        with Journal(self.store) as journal:
            persisted = WorkOrders.open(journal, self.run_id).state['transport']
            self.assertEqual(persisted['jobs'][DEMO_ORDER]['phase'], 'delivery_pending')
            self.assertEqual(set(persisted['jobs'][DEMO_ORDER]['receipts']), set(transport.ROLES[:-1]))
            self.assertIsNotNone(persisted['outbox'][DEMO_ORDER]['claim'])
            with mock.patch.object(HumanTeleportMock, 'submit') as human, \
                    mock.patch.object(RobotTeleportMock, 'submit') as robot:
                result = recover_demo(journal, self.run_id, self.owner)
            human.assert_not_called()
            robot.assert_not_called()
            self.assertTrue(result['passed'])
            self.assertEqual(result['orders'][DEMO_ORDER]['status'], 'completed_after_reconciliation')
            self.assertEqual(set(result['transport']['outbox']), {DEMO_ORDER})
            self.assertEqual(result['transport']['outbox'][DEMO_ORDER]['claim'],
                             persisted['outbox'][DEMO_ORDER]['claim'])

    def test_standalone_release_finishes_without_a_transport(self):
        with Journal(self.store) as journal:
            flow = WorkOrders.create(journal, self.run_id, definition=self.definition)
            flow.act('admit', self.owner, 'Test.Admit')
            routine = self.definition['workflow']['steps'][0]['routine_id']
            flow.act('request', self.owner, 'Test.Request', order_id=DEMO_ORDER, routine_id=routine)
            flow.act('release', self.source, 'Test.Release', order_id=DEMO_ORDER)
            order = flow.state['orders'][DEMO_ORDER]
            self.assertEqual(order['plan']['kind'], 'routine')
            self.assertEqual(set(order['steps']), {'release'})
            self.assertEqual(self.status(flow), 'completed')
            self.assertEqual(flow.state['transport']['jobs'], {})
            self.assertTrue(flow.report()['passed'])

    def test_cli_both_demos_and_read_only_report(self):
        for suffix, flags in (('Normal', ()), ('Recovery', ('--missing-receipt',))):
            with self.subTest(scenario=suffix):
                run_id = 'SYN.WorkOrders.' + suffix
                self.store = Path(self.directory.name) / (suffix + '.sqlite3')
                demo = self.cli('demo', '--run-id', run_id, *flags)
                self.assertTrue(demo['passed'])
                if flags:
                    self.assertEqual(demo.pop('demo_recovery'),
                                     {'checkpoint': 'reconciliation_required', 'redispatch_blocked': True})
                self.assertEqual(self.cli('status', run_id), demo)
                destination = Path(self.directory.name) / (suffix + '.json')
                self.assertEqual(self.cli('report', run_id, '--out', str(destination)), demo)
                previous = destination.read_bytes()
                self.cli('report', run_id, '--out', str(destination), success=False)
                self.cli('demo', '--run-id', run_id, success=False)
                self.assertEqual(destination.read_bytes(), previous)
                self.assertEqual(self.cli('status', run_id), demo)

    def test_cli_create_and_explicit_session(self):
        self.cli('status', self.run_id, success=False)
        self.assertFalse(self.store.exists())
        initial = self.cli('create', '--run-id', self.run_id)
        self.assertFalse(initial['passed'])
        actions = Path(self.directory.name) / 'actions.jsonl'
        session = ('session', self.run_id, '--principal', self.owner,
                   '--request-id', 'CLI.Resume', '--actions', str(actions))
        self.cli(*session, '--resume', success=False)
        self.assertEqual(self.cli('status', self.run_id), initial)
        actions.write_text(json.dumps({'operation': 'admit', 'principal': self.owner,
                                       'request_id': 'CLI.Admit', 'args': {}}) + '\n', encoding='utf-8')
        self.cli(*session, success=False)
        self.assertEqual(self.cli('status', self.run_id), initial)
        self.cli(*session, '--resume')
        with Journal(self.store) as journal:
            self.assertTrue(WorkOrders.open(journal, self.run_id).state['transport']['admitted'])


if __name__ == '__main__':
    unittest.main()
