"""Exercise the browser protocol through its normal department order API."""
import io
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

from build_department_order_browser import _runtime_archive
from department_order_browser import BrowserOrders, RUN_ID as PILOT
import lab3003_orders as lab
from manual_tasks import Journal, TaskError, digest
from work_order_sources import HUMAN_STATION_SOURCE, load_definition


class LabOrdersTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        self.session = self.open_session('original')
        self.request = {'order_id': 'Lab.1', 'request_id': 'Request.1', 'routine_id': 'Lab3003.TR01.CF01'}

    def open_session(self, name, database=None):
        session = BrowserOrders(self.directory / name, HUMAN_STATION_SOURCE,
                                digest(HUMAN_STATION_SOURCE.read_bytes()), database)
        self.addCleanup(session.close)
        return session

    def advance(self, step, request_id=None, **extra):
        return self.session.advance('IEGT', {'order_id': self.request['order_id'], 'step': step,
                                            'request_id': request_id or 'Step.' + step, **extra})['order']

    def test_explicit_run_and_replay_leave_transport_untouched(self):
        before = self.session.journal.history(PILOT)
        snapshot = self.session.read('IEGT')
        plans = [plan['routine_id'] for plan in snapshot['create_options']['plans'] if plan.get('protocol')]
        self.assertEqual(plans, [self.request['routine_id'], 'Lab3003.L01.Fleet'])
        self.assertFalse(any(row.get('protocol') for row in self.session.read('Other')['create_options']['plans']))
        initial = self.session.request('IEGT', self.request)
        self.assertEqual(initial['order']['next_step'], 'start')
        self.assertEqual(initial, self.session.request('IEGT', self.request))
        self.assertEqual(self.session.read('Other')['orders'], [])
        running = self.advance('start')
        self.assertEqual(running, self.advance('start'))
        self.assertIsNone(running['next_step'])
        self.assertEqual([row['id'] for row in running['steps']], ['load', 'cycle', 'return', 'drive'])
        self.assertEqual(running['steps'][0]['status'], 'running')
        self.advance('load', evidence={'seated': ['B2_Tube01', 'B2_Tube07']})
        self.advance('cycle', evidence={'standstill': True})
        self.advance('return', evidence={'returned': ['B2_Tube07', 'B2_Tube01'], 'cover_on': True})
        final = self.advance('drive', evidence={'docked': True})
        self.assertEqual(final['status'], 'completed')
        self.assertTrue(all(step['status'] == 'completed' for step in final['steps']))
        self.assertEqual(final, self.advance('drive', evidence={'docked': True}))
        self.assertEqual(self.session.journal.history(PILOT), before)
        self.assertEqual(len(self.session.journal.history(lab.RUN_ID)), 7)
        restored = self.open_session('finished', self.session.database())
        self.assertEqual(restored.read('IEGT')['orders'], [final])

    def test_fleet_milestones_require_the_original_cargo_and_destinations(self):
        before = self.session.journal.history(PILOT)
        protocol = lab.load_fleet_protocol()
        self.request['routine_id'] = protocol['id']
        requested = self.session.request('IEGT', self.request)
        self.assertEqual(requested['order']['routine_id'], 'Lab3003.L01.Fleet')
        self.assertEqual(requested, self.session.request('IEGT', self.request))
        self.assertEqual([row['id'] for row in self.advance('start')['steps']], ['load', 'arrive', 'unload'])
        evidence = protocol['evidence']
        with self.assertRaises(TaskError):
            self.advance('load', evidence={'seated': ['B2_Tube01', 'B2_Tube07']})
        with self.assertRaises(TaskError):
            self.advance('arrive', evidence=evidence['arrive'])
        loaded = self.advance('load', evidence=evidence['load'])
        self.assertEqual(self.advance('load', evidence=evidence['load']), loaded)
        self.session = self.open_session('in-transit', self.session.database())
        self.assertEqual(self.session.read('IEGT')['orders'], [loaded])
        self.assertEqual(evidence['arrive'], {'TR01': 'CF01', 'TR02': 'QC', 'TR03': 'DNA'})
        with self.assertRaises(TaskError):
            self.advance('arrive', evidence={**evidence['arrive'], 'TR01': 'DNA'})
        self.advance('arrive', evidence=evidence['arrive'])
        with self.assertRaises(TaskError):
            self.advance('unload', evidence={**evidence['unload'], 'TR02': evidence['unload']['TR01']})
        final = self.advance('unload', evidence=evidence['unload'])
        self.assertEqual(final['status'], 'completed')
        self.assertEqual(self.advance('unload', evidence=evidence['unload']), final)
        self.assertEqual(len(self.session.journal.history(lab.RUN_ID)), 6)
        self.assertEqual(before, self.session.journal.history(PILOT))

    def test_fleet_and_cf01_share_the_single_lab_order_slot(self):
        other = self.request
        self.request = {'order_id': 'Fleet', 'request_id': 'Fleet.Request', 'routine_id': 'Lab3003.L01.Fleet'}
        with self.assertRaises(TaskError):
            self.session.request('Other', self.request)
        self.session.request('IEGT', self.request)
        self.advance('start')
        with self.assertRaisesRegex(TaskError, 'already exists|active'):
            self.session.request('IEGT', other)
        self.assertEqual(self.advance('cancel')['status'], 'cancelled')
        self.assertEqual(self.session.request('IEGT', other)['order']['status'], 'requested')
        with self.assertRaisesRegex(TaskError, 'active'):
            self.session.request('IEGT', {**self.request, 'order_id': 'Next', 'request_id': 'Next.Request'})

    def test_single_protocol_journal_retains_original_definition(self):
        journal = Journal(self.directory / 'legacy')
        self.addCleanup(journal.close)
        journal.create(lab.RUN_ID, {'definition': lab.load_protocol(), 'requests': {}, 'resources': [],
                                    'orders': {'Old': {'status': 'requested', 'done': 0}}}, immutable_definition=True)
        before = journal.history(lab.RUN_ID)
        saved = lab.LabOrders(journal, create=False)
        self.assertEqual(list(saved.protocols), [self.request['routine_id']])
        self.assertEqual(journal.history(lab.RUN_ID), before)
        reply = saved.act('IEGT', {'order_id': 'Old', 'request_id': 'Old.Cancel', 'step': 'cancel'})
        self.assertEqual(reply['order']['routine_id'], self.request['routine_id'])

    def test_rejects_out_of_order_missing_mismatched_and_reused_evidence(self):
        self.session.request('IEGT', self.request)
        with self.assertRaises(TaskError):
            self.advance('load', evidence={'seated': ['B2_Tube01', 'B2_Tube07']})
        self.advance('start')
        for step, evidence in [('cycle', {'standstill': True}), ('load', {'seated': ['B2_Tube07', 'B2_Tube01']}),
                               ('load', {'seated': ['B2_Tube01', 'B2_Tube01']})]:
            with self.assertRaises(TaskError):
                self.advance(step, evidence=evidence)
        with self.assertRaises(TaskError):
            self.advance('load')
        self.advance('load', evidence={'seated': ['B2_Tube01', 'B2_Tube07']})
        with self.assertRaises(TaskError):
            self.advance('cycle', 'Step.load', evidence={'standstill': True})
        with self.assertRaises(TaskError):
            self.advance('cycle', evidence={'standstill': 1})
        self.advance('cycle', evidence={'standstill': True})
        with self.assertRaises(TaskError):
            self.advance('return', evidence={'returned': ['B2_Tube07', 'B2_Tube01'], 'cover_on': False})
        self.assertEqual(self.session.read('IEGT')['orders'][0]['steps'][2]['status'], 'running')
        self.assertEqual(len(self.session.journal.history(lab.RUN_ID)), 5)

    def test_restore_never_restarts_and_cancel_allows_another_order(self):
        self.session.request('IEGT', self.request)
        running = self.advance('start')
        self.session = self.open_session('restored', self.session.database())
        self.assertEqual(self.session.read('IEGT')['orders'], [running])
        self.assertEqual(len(self.session.journal.history(lab.RUN_ID)), 3)
        with self.assertRaises(TaskError):
            self.advance('start', 'Restart')
        another = {**self.request, 'order_id': 'Lab.2', 'request_id': 'Request.2'}
        with self.assertRaises(TaskError):
            self.session.request('IEGT', another)
        cancelled = self.advance('cancel')
        self.assertEqual(cancelled['status'], 'cancelled')
        self.assertIsNone(cancelled['next_step'])
        with self.assertRaises(TaskError):
            self.advance('load', evidence={'seated': ['B2_Tube01', 'B2_Tube07']})
        self.assertEqual(self.session.request('IEGT', another)['order']['status'], 'requested')

    def test_department_and_identity_boundaries(self):
        with self.assertRaises(TaskError):
            self.session.request('Other', self.request)
        with self.assertRaises(TaskError):
            self.session.request('IEGT', {**self.request, 'rack_id': 'AnInventedRack'})
        self.session.request('IEGT', self.request)
        with self.assertRaises(TaskError):
            self.session.advance('Other', {'order_id': 'Lab.1', 'step': 'start', 'request_id': 'X'})
        with self.assertRaises(TaskError):
            self.session.request('IEGT', {'order_id': 'Lab.1', 'request_id': 'T1'})
        self.session.request('IEGT', {'order_id': 'Rack.1', 'request_id': 'T1'})
        self.advance('cancel')
        with self.assertRaises(TaskError):
            self.session.request('IEGT', {**self.request, 'order_id': 'Rack.1', 'request_id': 'Duplicate'})
        with self.assertRaises(TaskError):
            self.session.request('IEGT', {**self.request, 'order_id': 'Lab.2'})

    def test_archive_is_self_contained_and_detects_stale_sources(self):
        bundle, pins = _runtime_archive(load_definition(HUMAN_STATION_SOURCE))
        with ZipFile(io.BytesIO(bundle)) as archive:
            for name in ('scripts/lab3003_orders.py', 'model/lab3003-transport.protocol.json',
                         'model/lab3003-cf01-cycle.shared.json', 'model/lab3003-tr01-return-lap.motion.json',
                         *lab.load_fleet_protocol()['source_files_sha256']):
                self.assertEqual(digest(archive.read(name)), pins[name])
            self.assertNotIn('scripts/lab3003_cf01_cycle.py', archive.namelist())
            self.assertNotIn('scripts/l01_independent_fleet.py', archive.namelist())
            archive.extractall(self.directory)
        subprocess.run([sys.executable, '-IB', '-c', """
import sys
sys.path.insert(0, 'scripts')
from department_order_browser import BrowserOrders
from work_order_sources import HUMAN_STATION_SOURCE
from manual_tasks import digest
browser = BrowserOrders('isolated.sqlite', HUMAN_STATION_SOURCE, digest(HUMAN_STATION_SOURCE.read_bytes()))
assert any(plan.get('routine_id') == 'Lab3003.L01.Fleet' for plan in browser.read('IEGT')['create_options']['plans'])
browser.close()
"""], cwd=self.directory, check=True)
        fleet_source = self.directory / lab.FLEET_SOURCE.relative_to(ROOT)
        with patch.object(lab, 'ROOT', self.directory), patch.object(lab, 'FLEET_SOURCE', fleet_source):
            fleet = json.loads(fleet_source.read_bytes())
            fleet_source.write_text(json.dumps({**fleet, 'display_offset_mm': [0, 0, 1]}))
            with self.assertRaisesRegex(TaskError, 'horizontal'):
                lab.load_fleet_protocol()
            fleet_source.write_text(json.dumps(fleet))
            (self.directory / 'model/l01-opposing-traffic.demo.json').write_bytes(b'{}')
            with self.assertRaisesRegex(TaskError, 'source changed'):
                lab.load_fleet_protocol()
        source = self.directory / lab.SOURCE.relative_to(ROOT)
        with patch.object(lab, 'ROOT', self.directory), patch.object(lab, 'SOURCE', source):
            protocol = json.loads(source.read_bytes())
            protocol['steps'].reverse()
            source.write_text(json.dumps(protocol))
            with self.assertRaisesRegex(TaskError, 'step order'):
                lab.load_protocol()
            source.write_bytes((ROOT / 'model/lab3003-transport.protocol.json').read_bytes())
            (self.directory / protocol['sources']['cycle']['source']).write_bytes(b'{}')
            with self.assertRaisesRegex(TaskError, 'source changed'):
                lab.load_protocol()


if __name__ == '__main__':
    unittest.main()
