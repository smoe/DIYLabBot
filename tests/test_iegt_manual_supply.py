"""Confirm custody in two separate manual actions, without assuming access through a door."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import iegt_tip_orders as tips
import iegt_tip_store as store
from manual_tasks import Journal, TaskError, digest
from work_order_sources import SOURCE
from work_orders import WorkOrders


class CabinetSupplyTests(unittest.TestCase):
    def setUp(self):
        (ROOT / 'exports').mkdir(exist_ok=True)
        folder = tempfile.TemporaryDirectory(dir=ROOT / 'exports')
        self.addCleanup(folder.cleanup)
        base = json.loads(SOURCE.read_bytes())
        base['services']['logistics'] = {'source': store.SOURCE.relative_to(ROOT).as_posix(),
                                         'source_sha256': digest(store.SOURCE.read_bytes())}
        profile = Path(folder.name) / 'test.json'
        profile.write_text(json.dumps(base))
        self.journal = Journal(Path(folder.name) / 'store.sqlite')
        self.addCleanup(self.journal.close)
        self.flow = WorkOrders.create(self.journal, 'Manual', profile)
        self.owner = self.flow.state['definition']['transport_definition']['owner_principal']
        self.flow.act('admit', self.owner, 'Admit')
        for key in ('A', 'B'):
            self.flow.act('request', self.owner, key, order_id=key, routine_id=tips.ID,
                          station_id='PS01', variant='tip_200_ul')

    def advance(self, step, key='A'):
        self.flow.advance_tip_mock(self.owner, key + '.' + step, order_id=key, step=step)
        return self.flow.state['orders'][key]

    def test_collection_and_placement_with_occupied_port(self):
        with self.assertRaises(TaskError):
            self.advance('place')
        picked = self.advance('supply')
        self.assertEqual(picked['location'], {'kind': 'agent', 'agent_id': 'TipStore01.Courier'})
        job = self.flow.report()['tip_supply']['jobs'][picked['job_id']]
        self.assertEqual(set(job['receipts']), {'pickup_release', 'pickup_accept'})
        self.assertEqual(self.advance('supply'), picked)
        self.assertEqual(self.advance('place')['location']['endpoint_id'], 'TipStore01.Outfeed')
        self.assertEqual(self.advance('place')['status'], 'staged')
        with self.assertRaisesRegex(TaskError, 'outfeed_occupied'):
            self.advance('supply', 'B')
        self.assertEqual(self.advance('deliver')['location']['endpoint_id'], 'PS01.InfeedTips')
        self.assertEqual(self.advance('seat')['status'], 'completed')
        report = self.flow.report()
        self.assertEqual(len(report['tip_supply']['jobs']), 3)
        self.assertEqual(report['tip_supply']['available_tips']['PS01']['tip_200_ul'], 144)

    def test_manual_restart_does_not_repeat_pickup_or_assume_arrival(self):
        picked = self.advance('supply')
        self.flow = WorkOrders.open(self.journal, self.flow.run_id, resume=True, principal=self.owner)
        with self.assertRaises(TaskError):
            self.advance('place')
        self.assertEqual(self.advance('supply')['status'], 'reconciliation_required')
        report = self.flow.report()
        self.assertEqual(report['orders']['A']['location'], picked['location'])
        self.assertEqual(len(report['tip_supply']['jobs']), 1)

    def test_wrong_carrier_is_held_without_adding_stock(self):
        self.flow.act('tip_step', self.owner, 'Dispatch', order_id='A', step='supply')
        messages = tips.mock_messages(self.flow.state, 'A')
        messages[-1]['args']['observation']['rack_id'] = self.flow.state['orders']['B']['carrier_id']
        self.flow.act('tip_receipts', self.owner, 'Wrong', order_id='A', messages=messages)
        report = self.flow.report()
        self.assertEqual(report['orders']['A']['status'], 'reconciliation_required')
        self.assertEqual(report['tip_supply']['available_tips']['PS01']['tip_200_ul'], 48)
        self.assertEqual(report['orders']['A']['location']['endpoint_id'], 'TipStore01.S02')

    def test_receipt_batch_cannot_skip_manual_custody(self):
        self.flow.act('tip_step', self.owner, 'Dispatch', order_id='A', step='supply')
        messages = tips.mock_messages(self.flow.state, 'A')
        self.assertEqual(len(messages), 3)
        from copy import deepcopy
        combined = messages + deepcopy(messages[1:])
        for row, role in zip(combined[3:], ('delivery_release', 'delivery_accept')):
            row['args']['observation']['role'] = role
        with self.assertRaisesRegex(TaskError, 'separately'):
            self.flow.act('tip_receipts', self.owner, 'Combined', order_id='A', messages=combined)
        self.assertEqual(self.flow.report()['orders']['A']['location']['endpoint_id'], 'TipStore01.S02')
