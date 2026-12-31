"""Verify PreparePlate/2 through the monitor server and the isolated browser package."""
from io import BytesIO
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

from build_department_order_browser import _runtime_archive
from manual_tasks import digest
from serve_department_monitor_walls import DepartmentOrders
from work_order_sources import TIP_DEMAND_SOURCE, load_definition


class PlateMonitorTests(unittest.TestCase):
    def test_preview_selects_profile_and_returns_live_assignments(self):
        with TemporaryDirectory() as folder:
            server = DepartmentOrders(Path(folder) / 'monitor.sqlite', 'IEGT.Monitor', 'create',
                                      preview_profile_sha256=digest(TIP_DEMAND_SOURCE.read_bytes()))
            created = server.request('IEGT', {'request_id': 'Request', 'order_id': 'A',
                                              'routine_id': 'PreparePlate', 'map_id': 'PS01.Matrix96'})['order']
            snapshot = server.read('IEGT')
            rows = {r['order_id']: r for r in snapshot['orders']}
            inventory = {r['station_id']: r for r in snapshot['inventory']}
            medium = next(r for r in inventory['PS01']['tips'] if r['variant'] == 'tip_200_ul')
            self.assertEqual((medium['free'], medium['deficit'], medium['pending_boxes'], medium['order_boxes']),
                             (48, 192, 2, 0))
            self.assertEqual({r['order_id'] for r in inventory['PS01']['orders']}, set(rows) - {'A'})
            self.assertNotIn('inventory', server.read('Other'))
            self.assertEqual(created, rows.pop('A'))
            demand = created['tip_demand']
            self.assertEqual(demand['deficit']['tip_200_ul'], 192)
            self.assertEqual(demand['orders'], {key: 96 for key in rows})
            self.assertEqual(len(rows), 2)
            for row in rows.values():
                self.assertEqual(row['plate_allocations'], {'A': 96})
                self.assertIn('RightBench.Bay1.Level1', row['detail'])
                self.assertEqual([action['id'] for action in row['actions']], ['supply'])
            self.assertEqual(server.read('Other')['orders'], [])
            first, second = rows
            for step in ('supply', 'place'):
                server.advance('IEGT', {'request_id': step, 'order_id': first, 'step': step})
            waiting = next(r for r in server.read('IEGT')['orders'] if r['order_id'] == second)
            self.assertEqual(waiting['waiting_reason'], 'outfeed_occupied')
            self.assertEqual(waiting['actions'], [])

    def test_isolated_browser_can_finish_a_plate_and_holds_interrupted_usage(self):
        archive, pins = _runtime_archive(load_definition(TIP_DEMAND_SOURCE))
        self.assertIn('scripts/station_inventory.py', pins)
        self.assertIn('model/station-monitors.json', pins)
        self.assertFalse(any(path.lower().endswith(('.step', '.stp')) for path in pins))
        with TemporaryDirectory() as folder, ZipFile(BytesIO(archive)) as bundle:
            bundle.extractall(folder)
            subprocess.run([sys.executable, '-IB', '-c', """
import sys
sys.path.insert(0, 'scripts')
from department_order_browser import BrowserOrders
from iegt_plate_demand import PREFIX
from manual_tasks import TaskError, digest
from work_order_sources import TIP_DEMAND_SOURCE as profile

stamp = digest(profile.read_bytes())
browser = BrowserOrders('isolated.sqlite', profile, stamp)
inventory = {r['station_id']: r for r in browser.read('IEGT')['inventory']}
assert {k for k, r in inventory.items() if r['kind'] == 'unbound'} == {
    'CF01', 'DNAAnalytics', 'TapeStation', 'PipettingManual01'}
assert not inventory['PS01']['orders']
assert 'inventory' not in browser.read('Other')

def step(key, action):
    return browser.advance('IEGT', {'request_id': key + '.' + action, 'order_id': key, 'step': action})['order']

try:
    browser.request('IEGT', {'order_id': PREFIX + 'Reserved', 'request_id': 'Lab',
                             'routine_id': browser.lab.protocol['id']})
except TaskError:
    pass
else:
    raise AssertionError('The laboratory protocol accepted a reserved order ID')

order = browser.request('IEGT', {'order_id': 'A', 'request_id': 'Request',
                                 'routine_id': 'PreparePlate', 'map_id': 'PS01.Matrix96'})['order']
boxes = list(order['tip_demand']['orders'])
assert len(boxes) == 2
for box in boxes:
    picked = step(box, 'supply')
    assert 'place' in {a['id'] for a in picked['actions']}
    for action in ('place', 'deliver', 'seat'):
        step(box, action)
step('A', 'open_boxes')
step('A', 'start_plate')

# Exercise recovery on a detached snapshot without interrupting the successful run.
restored = BrowserOrders('restored.sqlite', profile, stamp, browser.database())
held = next(row for row in restored.read('IEGT')['orders'] if row['order_id'] == 'A')
assert held['tip_demand']['waiting_reason'] == 'reconciliation_required'
assert 'confirm_usage' not in {a['id'] for a in held['actions']}
assert restored.flow.state['tips']['tip_uses'] == browser.flow.state['tips']['tip_uses']
restored.flow.report()
restored.close()

step('A', 'confirm_usage')
step('A', 'record_plate')
completed = step('A', 'receive_plate')
assert completed['status'] == 'completed' and len(completed['result']['wells']) == 96
assert completed['result']['stock_booked'] is False
assert completed['tip_demand']['free'] == {'tip_10_ul': 40, 'tip_200_ul': 0, 'tip_1000_ul': 96}
station = next(r for r in browser.read('IEGT')['inventory'] if r['station_id'] == 'PS01')
assert {r['variant']: r['free'] for r in station['tips']} == completed['tip_demand']['free']
assert all(r['demand'] == r['reserved'] == r['order_boxes'] == 0 for r in station['tips'])
assert completed['tip_demand']['consumption']['confirmed'] == {'tip_10_ul': 28, 'tip_200_ul': 240, 'tip_1000_ul': 0}
assert browser.flow.report()['passed']
browser.close()
"""], cwd=folder, check=True)


if __name__ == '__main__':
    unittest.main()
