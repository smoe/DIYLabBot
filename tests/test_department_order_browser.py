"""Check the exact browser adapter's workflow state and SQLite handover."""
import io
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

from build_department_order_browser import _runtime_archive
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


if __name__ == '__main__':
    unittest.main()
