"""Exercise grouped tip reservations over the actual PS01 cargo manifests."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import iegt_tip_orders as orders
import ps01_logistics as ps
from manual_tasks import TaskError


class PlateInventoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.binding = ps.definition(inventory_only=True)

    def setUp(self):
        self.state = ps.initial_state('Inventory', 'Session', self.binding)
        self.act('admit', evidence='test_fixture')
        self.act('access', station='PS01', workspace_clear=True, pipetting_parked=True,
                 transfer_parked=True, evidence='test_fixture')
        self.first, self.second, self.other = [next(cid for cid in ps.free_tip_ids(self.state, 'PS01')
            if self.state['cargo'][cid]['manifest']['variant'] == variant) for variant in ps.VARIANTS]
        self.ids = ps.free_tip_ids(self.state, 'PS01')
        self.batch = {cid: self.ids[cid][:3] for cid in (self.first, self.second)}

    def act(self, operation, **args):
        orders._apply(self.state, operation, **args)
        ps.sync(self.state)
        ps.audit(self.state)

    def open(self, *boxes):
        for cid in boxes:
            self.act('condition', carrier_id=cid, closure='open', quality='usable', evidence='test_fixture')

    def begin(self):
        self.act('begin_plate_use', plate_order_id='A', station='PS01', selections=self.batch)

    def finish(self, used, unused, unknown=None, *, reconcile=False):
        self.act('reconcile_plate_use' if reconcile else 'confirm_plate_use', plate_order_id='A',
                 used_tip_ids=used, unused_tip_ids=unused, unknown_carriers=unknown or [], evidence='test_fixture')

    def test_group_is_atomic_counts_only_intended_tips_and_is_exclusive(self):
        self.open(self.first)
        original = deepcopy(self.state)
        with self.assertRaises(TaskError):
            self.begin()
        self.assertEqual(self.state, original)
        self.open(self.second)
        self.begin()
        self.assertEqual(list(ps.free_tips(self.state, 'PS01').values()), [65, 45, 96])
        self.assertEqual(list(ps.available_tips(self.state, 'PS01').values()), [0, 0, 96])
        with self.assertRaises(TaskError):
            self.act('begin_plate_use', plate_order_id='B', station='PS01',
                     selections={self.first: self.ids[self.first][5:6]})
        with self.assertRaises(TaskError):
            self.finish(self.batch[self.first], [])
        self.finish(self.batch[self.first] + self.batch[self.second][:1], self.batch[self.second][1:])
        self.assertEqual(list(ps.free_tips(self.state, 'PS01').values()), [65, 47, 96])
        with self.assertRaises(TaskError):
            self.finish(self.batch[self.first], self.batch[self.second])

    def test_extra_ids_require_explicit_reconciliation_and_a_local_open_box(self):
        self.open(self.first, self.second)
        self.begin()
        used = self.batch[self.first] + self.batch[self.second]
        extra = self.ids[self.other][0]
        for unknown in (extra, 'Missing.A01', 'Fresh200A.A01', used[0]):
            with self.assertRaises(TaskError):
                self.finish(used + [unknown], [], reconcile=True)
        self.open(self.other)
        with self.assertRaises(TaskError):
            self.finish(used + [extra], [])
        self.finish(used + [extra], [], reconcile=True)
        self.assertEqual(list(ps.free_tips(self.state, 'PS01').values()), [65, 45, 95])

    def test_unknown_does_not_invent_debits_and_quarantines_only_one_box(self):
        self.open(self.first, self.second)
        before = deepcopy(self.state['cargo'][self.second]['manifest'])
        self.begin()
        self.finish(self.batch[self.first], [], [self.second])
        self.assertEqual(self.state['cargo'][self.second]['manifest'], before)
        self.assertEqual(self.state['cargo'][self.second]['quality'], 'quarantined')
        self.assertEqual(list(ps.free_tips(self.state, 'PS01').values()), [65, 0, 96])

    def test_last_deck_position_is_needed_by_the_box_in_transit(self):
        order = {'status': 'reserved', 'parameters': {'station_id': 'PS01'}}
        state = deepcopy(self.state)
        queue = state['transport']
        slots = orders._free_deck(state, 'PS01')
        # A capacity probe, with one remaining seat and a shipment already at the inlet.
        for endpoint in slots[:-1]:
            queue['rack_placements'][endpoint] = {'kind': 'endpoint', 'endpoint_id': endpoint}
        self.assertIsNone(orders.dispatch_wait(state, order))
        state['demands']['Previous'] = {'station': 'PS01', 'allocations': {'Inbound': ['Stage', 'Deliver']}}
        queue['jobs']['Deliver'] = {'phase': 'completed', 'control': 'active'}
        self.assertEqual(orders.dispatch_wait(state, order), 'insufficient_deck_space')
        with self.assertRaisesRegex(TaskError, 'insufficient_deck_space'):
            orders._dispatch(state, order, 'supply')
