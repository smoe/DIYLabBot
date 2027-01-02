"""Check the exact browser adapter's workflow state and SQLite handover."""
import io
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from copy import deepcopy
from zipfile import ZipFile


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

from build_department_order_browser import _runtime_archive
import department_order_browser as adapter
import lab3003_orders as lab
from department_order_browser import BrowserOrders, RUN_ID
from department_orders_view import RequestError, owner
from manual_tasks import TaskError, digest
from work_order_sources import SOURCE, load_definition


class DepartmentOrderBrowserTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)

    def run_session(self, name='initial', database=None):
        session = BrowserOrders(self.directory / f'{name}.sqlite', SOURCE, digest(SOURCE.read_bytes()), database)
        self.addCleanup(session.close)
        return session

    def request(self, session, order_id='OrderA', rack_id='SYN.Async.Rack01'):
        return session.request('IEGT', {'request_id': 'request.' + order_id, 'order_id': order_id, 'rack_id': rack_id})['order']

    def advance(self, session, step, order_id='OrderA'):
        return session.advance('IEGT', {'request_id': step + '.' + order_id, 'order_id': order_id, 'step': step})['order']

    def test_explicit_flow_replays_and_cross_page_release_checkpoint(self):
        first = self.run_session()
        self.assertEqual(self.request(first)['next_step'], 'release')
        self.assertEqual(self.request(first)['status'], 'requested')
        with self.assertRaisesRegex(TaskError, 'is not ready'):
            self.advance(first, 'transport')
        self.assertEqual(self.advance(first, 'release')['next_step'], 'transport')
        self.assertEqual(first.flow.state['transport']['outbox']['OrderA']['status'], 'pending')
        revision = len(first.journal.history(RUN_ID))

        next_page = self.run_session('next-page', first.database())
        self.assertEqual(len(next_page.journal.history(RUN_ID)), revision)
        self.assertEqual(next_page.read('IEGT')['orders'][0]['next_step'], 'transport')
        self.assertEqual(self.advance(next_page, 'transport')['status'], 'awaiting_acceptance')
        revision = len(next_page.journal.history(RUN_ID))
        self.assertEqual(self.advance(next_page, 'transport')['next_step'], 'accept')
        self.assertEqual(len(next_page.journal.history(RUN_ID)), revision)
        self.assertEqual(self.advance(next_page, 'accept')['status'], 'completed')
        self.assertIsNone(self.advance(next_page, 'accept')['next_step'])

        restored = self.run_session('completed', next_page.database())
        self.assertEqual(restored.read('Other')['orders'][0]['status'], 'completed')
        self.assertEqual(len(restored.flow.state['transport']['jobs']['OrderA']['receipts']), 4)
        self.assertEqual(self.request(restored, 'OrderB', 'SYN.Async.Rack02')['status'], 'requested')
        with self.assertRaisesRegex(TaskError, '[Oo]ccupied'):
            self.advance(restored, 'release', 'OrderB')
        self.assertEqual(restored.flow.state['orders']['OrderB']['status'], 'requested')
        self.assertEqual(set(restored.flow.state['transport']['jobs']), {'OrderA'})

    def test_interrupted_dispatch_restores_native_hold(self):
        original = self.run_session()
        self.request(original)
        self.advance(original, 'release')
        original.flow.act('dispatch', owner(original.flow.state), 'Interrupted', order_id='OrderA')
        restored = self.run_session('interrupted', original.database())
        order = restored.read('IEGT')['orders'][0]
        self.assertEqual(order['status'], 'reconciliation_required')
        self.assertIsNone(order['next_step'])
        with self.assertRaisesRegex(TaskError, 'is not ready'):
            self.advance(restored, 'transport')
        self.assertEqual(restored.flow.state['transport']['jobs']['OrderA']['receipts'], {})

    def test_standalone_is_scoped_and_finishes_without_transport(self):
        session = self.run_session()
        args = {'request_id': 'request.standalone', 'order_id': 'Standalone', 'routine_id': 'ReleaseRack'}
        with self.assertRaisesRegex(RequestError, 'no matching'):
            session.request('Other', args)
        session.request('IEGT', args)
        with self.assertRaisesRegex(TaskError, 'outside this department'):
            session.advance('Other', {'order_id': 'Standalone', 'request_id': 'step', 'step': 'release'})
        self.assertEqual(self.advance(session, 'release', 'Standalone')['status'], 'completed')
        self.assertEqual(session.flow.state['transport']['outbox'], {})

    def test_archive_has_unchanged_sources_and_import_dependencies(self):
        definition = load_definition()
        content, sources = _runtime_archive(definition)
        self.assertEqual(content, _runtime_archive(definition)[0])
        self.assertEqual(definition['source_files_sha256'], {name: sources[name] for name in definition['source_files_sha256']})
        with ZipFile(io.BytesIO(content)) as archive:
            self.assertEqual(set(sources), set(archive.namelist()))
            for name in ('scripts/department_order_browser.py', 'scripts/assembly_model.py', 'model/labware-logistics.transport.json'):
                self.assertEqual(digest(archive.read(name)), sources[name])

    def test_journal_identity_survives_an_unbound_display_update(self):
        definition = load_definition()
        target = ROOT / 'scripts/department_orders_view.py'
        self.assertNotIn(target.relative_to(ROOT).as_posix(), definition['source_files_sha256'])
        identity = json.loads(adapter.journal_contract(SOURCE, digest(SOURCE.read_bytes())))['identity']
        original, _ = _runtime_archive(definition)
        read = Path.read_bytes
        def display_update(path):
            data = read(path)
            return data + b'\n' if path == target else data
        with patch.object(Path, 'read_bytes', display_update):
            changed, _ = _runtime_archive(definition)
            self.assertNotEqual(digest(original), digest(changed))
            self.assertEqual(json.loads(adapter.journal_contract(SOURCE, digest(SOURCE.read_bytes())))['identity'], identity)

    def test_probe_preserves_clean_and_interrupted_journals_without_resuming(self):
        session = self.run_session()
        self.request(session)
        self.advance(session, 'release')
        for interrupted in (False, True):
            with self.subTest(interrupted=interrupted):
                if interrupted:
                    session.flow.act('dispatch', owner(session.flow.state), 'Interrupted', order_id='OrderA')
                before = session.database()
                revision = len(session.journal.history(RUN_ID))
                result = json.loads(adapter.inspect_journal(SOURCE, digest(SOURCE.read_bytes()), before))
                self.assertTrue(result['compatible'], result)
                self.assertEqual(result['order_ids'], ['OrderA'])
                self.assertEqual(session.database(), before)
                self.assertEqual(len(session.journal.history(RUN_ID)), revision)
                if interrupted:
                    self.assertEqual(session.flow.state['orders']['OrderA']['status'], 'transporting')

    def test_browser_profile_paths_are_relative_to_the_runtime_root(self):
        session = self.run_session()
        profile = SOURCE.relative_to(ROOT).as_posix()
        sha256 = digest(SOURCE.read_bytes())
        expected = json.loads(adapter.journal_contract(SOURCE, sha256))
        with patch('os.getcwd', return_value=str(self.directory)):
            self.assertEqual(json.loads(adapter.journal_contract(profile, sha256)), expected)
            self.assertTrue(json.loads(adapter.inspect_journal(profile, sha256, session.database()))['compatible'])

    def test_bound_source_change_rejects_reuse_even_with_the_same_profile_file(self):
        session = self.run_session()
        before = session.database()
        definition = load_definition()
        identity = json.loads(adapter.journal_contract(SOURCE, digest(SOURCE.read_bytes())))['identity']
        changed = deepcopy(definition)
        changed['source_files_sha256']['scripts/work_orders.py'] = '0' * 64
        with patch.object(adapter, 'load_definition', return_value=changed):
            self.assertNotEqual(json.loads(adapter.journal_contract(SOURCE, digest(SOURCE.read_bytes())))['identity'], identity)
            result = json.loads(adapter.inspect_journal(SOURCE, digest(SOURCE.read_bytes()), before))
        self.assertFalse(result['compatible'])
        self.assertEqual(result['kind'], 'incompatible')
        self.assertEqual(session.database(), before)

    def test_laboratory_protocol_is_part_of_journal_compatibility(self):
        session = self.run_session()
        before = session.database()
        identity = json.loads(adapter.journal_contract(SOURCE, digest(SOURCE.read_bytes())))['identity']
        changed = deepcopy(session.lab.protocol)
        changed['source_files_sha256']['model/lab3003-cf01-cycle.shared.json'] = '0' * 64
        with patch.object(adapter, 'load_protocol', return_value=changed):
            self.assertNotEqual(json.loads(adapter.journal_contract(SOURCE, digest(SOURCE.read_bytes())))['identity'], identity)
            result = json.loads(adapter.inspect_journal(SOURCE, digest(SOURCE.read_bytes()), before))
        self.assertFalse(result['compatible'])
        self.assertEqual(result['kind'], 'incompatible')
        self.assertEqual(session.database(), before)

    def test_fleet_contract_binds_both_protocols_and_preserves_the_single_protocol_key(self):
        session = self.run_session()
        before = session.database()
        inputs = SOURCE, digest(SOURCE.read_bytes())
        contract = json.loads(adapter.journal_contract(*inputs))
        old = adapter.encoded({'orders': load_definition(), 'laboratory': lab.load_protocol()})
        self.assertEqual(contract['previous_identity'], digest(old.encode()))
        changed = lab.load_fleet_protocol()
        changed['source_files_sha256']['model/lab3003-fleet.protocol.json'] = '0' * 64
        with patch.object(lab, 'load_fleet_protocol', return_value=changed):
            other = json.loads(adapter.journal_contract(*inputs))
            self.assertNotEqual(other['identity'], contract['identity'])
            self.assertEqual(other['previous_identity'], contract['previous_identity'])
            result = json.loads(adapter.inspect_journal(*inputs, before))
        self.assertEqual(result['kind'], 'incompatible')
        self.assertEqual(session.database(), before)

    def test_single_protocol_session_is_checked_and_reopened_without_migration(self):
        path = self.directory / 'legacy.sqlite'
        with adapter.Journal(path) as journal:
            flow = adapter.WorkOrders.create(journal, RUN_ID, load_definition())
            flow.act('admit', owner(flow.state), 'Browser.Admit')
            journal.create(lab.RUN_ID, {'definition': lab.load_protocol(), 'orders': {}, 'requests': {},
                                        'resources': []}, immutable_definition=True)
        before = adapter.base64.b64encode(path.read_bytes()).decode('ascii')
        checked = json.loads(adapter.inspect_journal(SOURCE, digest(SOURCE.read_bytes()), before))
        self.assertTrue(checked['compatible'], checked)
        restored = self.run_session('legacy-restored', before)
        plans = restored.read('IEGT')['create_options']['plans']
        self.assertEqual([row['routine_id'] for row in plans if row.get('protocol')], [lab.load_protocol()['id']])
        self.assertEqual(restored.database(), before)

    def test_cached_identity_cannot_bypass_actual_source_verification(self):
        session = self.run_session()
        before = session.database()
        definition = load_definition()
        target = ROOT / 'scripts/work_orders.py'
        self.assertIn(target.relative_to(ROOT).as_posix(), definition['source_files_sha256'])
        read = Path.read_bytes
        def changed_source(path):
            data = read(path)
            return data + b'\n' if path == target else data
        with patch.object(adapter, 'load_definition', return_value=definition), patch.object(Path, 'read_bytes', changed_source):
            result = json.loads(adapter.inspect_journal(SOURCE, digest(SOURCE.read_bytes()), before))
        self.assertFalse(result['compatible'], result)
        self.assertEqual(session.database(), before)

    def test_corrupt_database_and_implicit_sqlite_changes_are_rejected(self):
        session = self.run_session()
        before = session.database()
        result = json.loads(adapter.inspect_journal(SOURCE, digest(SOURCE.read_bytes()), 'not base64'))
        self.assertFalse(result['compatible'])
        self.assertEqual(result['kind'], 'invalid')
        initialize = adapter.Journal._initialize
        def changed_schema(journal):
            initialize(journal)
            journal.connection.execute('PRAGMA user_version=1')
        with patch.object(adapter.Journal, '_initialize', changed_schema):
            result = json.loads(adapter.inspect_journal(SOURCE, digest(SOURCE.read_bytes()), before))
        self.assertFalse(result['compatible'])
        self.assertEqual(result['kind'], 'invalid')
        self.assertEqual(session.database(), before)

    def test_browser_storage_contract(self):
        node = shutil.which('node')
        self.assertIsNotNone(node, 'Node is required for browser journal storage checks')
        result = subprocess.run([node, str(ROOT / 'tests/check_department_order_sessions.cjs')],
                                cwd=ROOT, capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr or result.stdout)


if __name__ == '__main__':
    unittest.main()
