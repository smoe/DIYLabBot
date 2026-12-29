"""Verify journalled consumption of identified deck tips in PreparePlate/2."""
from pathlib import Path
from shutil import copyfile
import sys
from tempfile import TemporaryDirectory
import unittest


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

from department_orders_view import owner
import iegt_tip_orders as tips
from manual_tasks import Journal, TaskError
import ps01_logistics as ps
from work_order_sources import TIP_DEMAND_SOURCE
from work_orders import WorkOrders


def request_plate(flow, principal, order_id):
    flow.act('request', principal, 'Request.' + order_id, order_id=order_id,
             routine_id='PreparePlate', map_id='PS01.Matrix96')


def supplies(state):
    return [row for row in state['orders'].values() if row['plan']['id'] == 'TipBoxReplenishment']


class PlateConsumptionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # All outcomes branch from the same closed, fully journalled test fixture.
        directory = TemporaryDirectory()
        cls.addClassCleanup(directory.cleanup)
        cls.started = Path(directory.name) / 'started.sqlite'
        with Journal(cls.started) as journal:
            flow = WorkOrders.create(journal, 'Usage', definition=TIP_DEMAND_SOURCE)
            cls.principal, cls.session = owner(flow.state), flow.session
            flow.act('admit', cls.principal, 'Admit')
            request_plate(flow, cls.principal, 'A')
            for index, row in enumerate(supplies(flow.state)):
                for step in ('supply', 'place', 'deliver', 'seat'):
                    flow.advance_tip_mock(cls.principal, f'Box.{index}.{step}',
                                          order_id=row['order_id'], step=step)
            for step in ('open_boxes', 'start_plate'):
                flow.act('result_step', cls.principal, step, order_id='A', step=step)

    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.journal = Journal(copyfile(self.started, Path(directory.name) / 'case.sqlite'))
        self.addCleanup(self.journal.close)
        self.flow = WorkOrders(self.journal, 'Usage', self.session)
        self.initial = self.flow.state['tips']
        self.uses = ps.plate_uses(self.initial, 'A')
        self.assertEqual(sorted(len(use['tip_ids']) for use in self.uses.values()), [28, 48, 96, 96])

    def step(self, step, *, order='A', request_id=None, **args):
        return self.flow.act('result_step', self.principal, request_id or step + '.' + order,
                             order_id=order, step=step, **args)

    def evidence(self, *, unused=(), unknown=(), extra=()):
        used = [tip for cid, use in self.uses.items() if cid not in unknown
                for tip in use['tip_ids'] if tip not in unused]
        return {'used_tip_ids': used + list(extra), 'unused_tip_ids': list(unused),
                'unknown_carriers': list(unknown)}

    def assert_stock(self, small, medium, large):
        stock = tips._logistics(self.flow.state)
        self.assertEqual(ps.free_tips(stock, 'PS01'),
                         {'tip_10_ul': small, 'tip_200_ul': medium, 'tip_1000_ul': large})

    def test_second_plate_counts_free_tips_on_busy_boxes_and_receipt_is_idempotent(self):
        request_plate(self.flow, self.principal, 'B')
        rows = supplies(self.flow.state)
        self.assertEqual([row['parameters']['variant'] for row in rows], ['tip_200_ul'] * 5)
        self.assertCountEqual([row['status'] for row in rows], ['completed'] * 2 + ['waiting_for_stock'] * 3)
        self.assert_stock(40, 0, 96)
        receipt = self.step('confirm_usage')
        revision = self.journal.get_current('Usage')[1]
        self.assertEqual(self.step('confirm_usage'), receipt)
        with self.assertRaises(TaskError):
            self.step('confirm_usage', request_id='OtherReceipt')
        self.assertEqual(self.journal.get_current('Usage')[1], revision)
        self.step('record_plate')
        self.step('receive_plate')
        self.assert_stock(40, 0, 96)
        report = self.flow.report()
        self.assertEqual(report['orders']['A']['status'], 'completed')
        self.assertEqual(len(supplies(report)), 5)

    def test_second_plate_after_acceptance_needs_only_three_medium_boxes(self):
        for step in ('confirm_usage', 'record_plate', 'receive_plate'):
            self.step(step)
        first = self.flow.report()
        self.assertTrue(first['passed'])
        self.assertEqual(len(supplies(first)), 2)
        self.assertEqual(first['tip_supply']['available_tips']['PS01'],
                         {'tip_10_ul': 40, 'tip_200_ul': 0, 'tip_1000_ul': 96})
        self.assertIs(first['orders']['A']['steps']['record_plate']['output']['stock_booked'], False)
        request_plate(self.flow, self.principal, 'B')
        report = self.flow.report()
        waiting = [row for row in supplies(report) if row['status'] != 'completed']
        self.assertEqual([(o['status'], o['parameters']['variant']) for o in waiting],
                         [('waiting_for_stock', 'tip_200_ul')] * 3)
        self.assertEqual(sorted(report['plate_demand']['B']['orders'].values()), [48, 96, 96])

    def test_partial_consumption_cannot_be_approved_or_refunded(self):
        cid = next(key for key, use in self.uses.items() if len(use['tip_ids']) == 48)
        unused = self.uses[cid]['tip_ids'][-3:]
        self.step('confirm_usage', evidence=self.evidence(unused=unused))
        self.assertEqual(self.flow.state['orders']['A']['status'], 'consumption_mismatch')
        self.assertCountEqual(ps.free_tip_ids(tips._logistics(self.flow.state), 'PS01')[cid], unused)
        self.assert_stock(40, 3, 96)
        with self.assertRaises(TaskError):
            self.step('receive_plate')
        self.step('reject_plate')
        self.assert_stock(40, 3, 96)
        self.assertEqual(self.flow.report()['orders']['A']['status'], 'rejected')

    def test_extra_tip_requires_explicit_reconciliation_and_a_real_unused_identity(self):
        stock = tips._logistics(self.flow.state)
        cid = next(key for key, use in self.uses.items() if len(use['tip_ids']) == 28)
        extra = ps.free_tip_ids(stock, 'PS01')[cid][0]
        observation = self.evidence(extra=[extra])
        with self.assertRaises(TaskError):
            self.step('confirm_usage', evidence=observation)
        with self.assertRaises(TaskError):
            self.step('reconcile_usage', evidence=self.evidence(extra=['Missing.A01']))
        self.assertEqual(self.flow.state['tips']['cargo'], self.initial['cargo'])
        self.step('reconcile_usage', evidence=observation)
        self.assert_stock(39, 0, 96)
        self.assertEqual(self.flow.report()['orders']['A']['status'], 'consumption_mismatch')

    def test_unknown_consumption_quarantines_delivered_box_without_a_guessed_debit(self):
        delivered = next(row for row in supplies(self.flow.state) if row['box_id'] == 'Fresh200A')
        cid = delivered['carrier_id']
        self.step('confirm_usage', evidence=self.evidence(unknown=[cid]))
        stock = self.flow.state['tips']
        self.assertEqual(stock['cargo'][cid]['manifest'], self.initial['cargo'][cid]['manifest'])
        self.assertEqual(ps.plate_uses(stock, 'A')[cid]['status'], 'unknown')
        self.assert_stock(40, 0, 96)
        with self.assertRaises(TaskError):
            self.step('receive_plate')
        report = self.flow.report()
        self.assertEqual(report['tip_supply']['quarantined'], [cid])
        self.assertEqual(report['orders'][delivered['order_id']]['status'], 'completed')

    def test_resume_holds_intents_until_the_owner_reconciles(self):
        self.flow = WorkOrders.open(self.journal, 'Usage', resume=True, principal=self.principal)
        request_plate(self.flow, self.principal, 'B')
        for step, order in [('confirm_usage', 'A'), ('start_plate', 'A'), ('cancel_plate', 'A'),
                            ('start_plate', 'B')]:
            with self.subTest(step=step, order=order), self.assertRaises(TaskError):
                self.step(step, order=order)
        held = self.flow.state['tips']
        self.assertEqual(held['cargo'], self.initial['cargo'])
        self.assertEqual(held['tip_uses'], self.initial['tip_uses'])
        self.assertEqual(held['transport']['jobs'], self.initial['transport']['jobs'])
        self.assertTrue(any(key.endswith(':PS01') for key in held['resources'] if key.startswith('zone:')))
        info = self.flow.report()['plate_demand']['A']
        self.assertEqual(info['intended_tip_ids'], {k: v['tip_ids'] for k, v in self.uses.items()})
        self.assertIsNone(info['consumption'])
        self.step('reconcile_usage', evidence=self.evidence())
        self.step('record_plate')
        self.step('receive_plate')
        self.assert_stock(40, 0, 96)
        self.assertEqual(self.flow.report()['orders']['A']['status'], 'completed')


if __name__ == '__main__':
    unittest.main()
