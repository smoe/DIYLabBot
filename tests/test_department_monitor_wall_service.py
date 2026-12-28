"""Exercise the monitor wall against one real synthetic work-order root."""
from contextlib import contextmanager
from http.client import HTTPConnection
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from threading import Thread
import unittest


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

from manual_tasks import Journal, TaskError, digest
from serve_department_monitor_walls import DepartmentMonitorServer, DepartmentOrders, HOST, RequestError, _preview
from work_order_sources import SOURCE
from work_orders import WorkOrders


DEPARTMENTS = '/__department_orders/'
RUN = 'TestMonitorWall'
REQUEST = {'request_id': 'Browser.Request01', 'order_id': 'Monitor.Order01'}
PREVIEW = b'<!doctype html><title>Local synthetic monitor wall</title>'


class DepartmentMonitorWallTest(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.store = Path(temporary.name) / 'pilot.sqlite'

    @contextmanager
    def serve(self, mode='create'):
        orders = DepartmentOrders(self.store, RUN, mode)
        try:
            server = DepartmentMonitorServer(0, orders, PREVIEW)
        except PermissionError as error:
            self.skipTest(f'Loopback sockets unavailable: {error}')
        with server:
            thread = Thread(target=server.serve_forever, kwargs={'poll_interval': 0.02})
            thread.start()
            try:
                yield server
            finally:
                server.shutdown()
                thread.join()

    def fetch(self, server, path, *, method='GET', body=None, headers=None):
        connection = HTTPConnection(HOST, server.server_port, timeout=5)
        request_headers = {'Content-Type': 'application/json', 'Origin': server.origin} if method == 'POST' else {}
        request_headers.update(headers or {})
        if isinstance(body, dict):
            body = json.dumps(body)
        try:
            connection.request(method, path, body, request_headers)
            response = connection.getresponse()
            document = response.read()
            if response.headers.get_content_type() == 'application/json':
                document = json.loads(document)
            return response.status, response.headers, document
        finally:
            connection.close()

    def get(self, server, department='IEGT'):
        status, headers, document = self.fetch(server, DEPARTMENTS + department)
        self.assertEqual(status, 200, document)
        self.assertEqual(headers['Cache-Control'], 'no-store')
        return document

    def post(self, server, body, department='IEGT', headers=None):
        status, _, document = self.fetch(server, DEPARTMENTS + department, method='POST', body=body, headers=headers)
        return status, document

    def history(self):
        with Journal(self.store) as journal:
            return journal.history(RUN)

    def test_order_creation_refresh_and_idempotency_survive_restart(self):
        with self.serve() as server:
            status, headers, document = self.fetch(server, '/')
            self.assertEqual((status, headers.get_content_type(), document), (200, 'text/html', PREVIEW))
            initial = self.get(server)
            self.assertTrue(initial['write_enabled'])
            self.assertEqual(initial['orders'], [])
            self.assertEqual([row['routine_id'] for row in initial['create_options']['plans']],
                             [None, 'ReleaseRack', 'TipBoxReplenishment', 'ReturnRack', 'CentrifugeReturn',
                              'MeasurementReport', 'PreparePlate'])
            status, created = self.post(server, REQUEST)
            self.assertEqual(status, 200, created)
            self.assertEqual(self.post(server, REQUEST), (200, created))
            status, response = self.post(server, {**REQUEST, 'order_id': 'AnotherOrder'})
            self.assertEqual(status, 409, response)
            self.assertEqual(self.get(server)['orders'], [created['order']])
            self.assertEqual(self.get(server, 'Other')['orders'], [created['order']])
            self.assertEqual(created['order']['status'], 'requested')
            self.assertEqual([row['status'] for row in created['order']['steps']], ['pending'] * 3)
            with Journal(self.store) as journal:
                state = WorkOrders.open(journal, RUN).state
                self.assertEqual(state['transport']['jobs'], {})
                self.assertEqual(state['transport']['outbox'], {})
            event_count = len(self.history())
            self.assertEqual(event_count, 3)

        with self.serve('read_only') as server:
            self.assertEqual(self.get(server)['orders'], [created['order']])
            self.assertFalse(self.get(server)['write_enabled'])
            self.assertEqual(self.post(server, REQUEST)[0], 403)
        self.assertEqual(len(self.history()), event_count)

        with self.serve('resume') as server:
            self.assertTrue(self.get(server)['write_enabled'])
            self.assertEqual(self.post(server, REQUEST), (200, created))
        self.assertEqual(len(self.history()), event_count + 1)

    def test_scope_and_rejections_leave_journal_unchanged(self):
        with self.serve() as server:
            event_count = len(self.history())
            self.assertEqual(self.fetch(server, DEPARTMENTS + 'Missing')[0], 404)
            self.assertEqual(self.fetch(server, DEPARTMENTS + 'Logistics')[0], 404)
            self.assertEqual(self.fetch(server, '/pilot.sqlite')[0], 404)
            self.assertEqual(self.fetch(server, DEPARTMENTS + 'IEGT', headers={'Host': 'example.invalid'})[0], 403)
            self.assertEqual(self.post(server, REQUEST, headers={'Origin': 'https://example.invalid'})[0], 403)
            self.assertEqual(self.post(server, REQUEST, headers={'Sec-Fetch-Site': 'cross-site'})[0], 403)
            self.assertEqual(self.post(server, REQUEST, headers={'Content-Type': 'text/plain'})[0], 415)
            self.assertEqual(self.post(server, '{"request_id":"a","request_id":"b","order_id":"a"}')[0], 400)
            self.assertEqual(self.post(server, {**REQUEST, 'principal': 'owner'})[0], 400)
            self.assertEqual(self.post(server, {**REQUEST, 'operation': 'dispatch'})[0], 400)
            self.assertEqual(self.post(server, ' ' * 4097)[0], 413)
            self.assertEqual(self.post(server, {**REQUEST, 'routine_id': 'ReleaseRack'}, 'Other')[0], 403)
            self.assertEqual(self.post(server, {**REQUEST, 'routine_id': 'AcceptRack'})[0], 403)
            self.assertEqual(self.post(server, {**REQUEST, 'rack_id': 'Unknown'})[0], 409)
            self.assertEqual(len(self.history()), event_count)

            second_rack = 'SYN.Async.Rack02'
            status, reply = self.post(server, {**REQUEST, 'routine_id': 'ReleaseRack', 'rack_id': second_rack})
            self.assertEqual(status, 200, reply)
            self.assertEqual(self.get(server, 'Other')['orders'], [])
            self.assertEqual(self.get(server)['orders'], [reply['order']])
            with Journal(self.store) as journal:
                state = WorkOrders.open(journal, RUN).state
                order = state['orders'][REQUEST['order_id']]
                self.assertEqual(order['parameters']['source_endpoint'], 'LabA.S2')
                flow = WorkOrders.open(journal, RUN, resume=True,
                                       principal=state['definition']['transport_definition']['owner_principal'])
                source = next(row['principal'] for row in state['definition']['transport_definition']['endpoints']
                              if row['id'] == 'LabA.S2')
                flow.act('release', source, 'Test.Release', order_id=REQUEST['order_id'])
            self.assertEqual(self.get(server)['orders'], [])
            self.assertFalse(self.get(server)['write_enabled'])
            self.assertEqual(self.post(server, REQUEST)[0], 403)

    def test_resume_requires_existing_root(self):
        with self.assertRaisesRegex(TaskError, 'Existing work-order journal required'):
            DepartmentOrders(self.store, RUN, 'resume')
        self.assertFalse(self.store.exists())

    def test_alternate_profile_is_bound_only_at_creation(self):
        output = ROOT / 'exports'
        output.mkdir(exist_ok=True)
        with TemporaryDirectory(dir=output) as temporary:
            profile = Path(temporary) / 'other-department.json'
            definition = json.loads(SOURCE.read_bytes())
            other = next(row for row in definition['departments'] if row['id'] == 'Other')
            other['id'] = 'Partner'
            next(row for row in definition['routines'] if row['id'] == 'AcceptRack')['department_id'] = other['id']
            profile.write_text(json.dumps(definition), encoding='utf-8')
            wall = DepartmentOrders(self.store, RUN, 'create', profile=profile)
            self.assertEqual(wall.read('Partner')['department_id'], 'Partner')
            with self.assertRaisesRegex(RequestError, 'Unknown department'):
                wall.read('Other')
            with self.assertRaisesRegex(TaskError, 'Only a newly created root'):
                DepartmentOrders(self.store, RUN, 'resume', profile=SOURCE)
            reopened = DepartmentOrders(self.store, RUN)
            self.assertFalse(reopened.read('Partner')['write_enabled'])

    def test_preview_receipt_and_journal_require_same_profile_revision(self):
        output = ROOT / 'exports'
        output.mkdir(exist_ok=True)
        expected_sha = digest(SOURCE.read_bytes())
        with TemporaryDirectory(dir=output) as temporary:
            path = Path(temporary) / 'index.html'
            path.write_bytes(PREVIEW)
            receipt = path.with_name('placement-report.json')
            receipt.write_text(json.dumps({'format': 'solidcraftbot.department-wall-preview/1',
                                           'preview_html_sha256': digest(PREVIEW),
                                           'work_order_profile_sha256': expected_sha}), encoding='utf-8')
            self.assertEqual(_preview(path), (PREVIEW, expected_sha))
            path.write_bytes(PREVIEW + b'changed')
            with self.assertRaisesRegex(TaskError, 'differs from its checked preview receipt'):
                _preview(path)

        with self.assertRaisesRegex(TaskError, 'different profile revisions'):
            DepartmentOrders(self.store, RUN, 'create', preview_profile_sha256='0' * 64)
        self.assertFalse(self.store.exists())
        wall = DepartmentOrders(self.store, RUN, 'create', preview_profile_sha256=expected_sha)
        self.assertTrue(wall.read('IEGT')['write_enabled'])
        with self.assertRaisesRegex(TaskError, 'different profile revisions'):
            DepartmentOrders(self.store, RUN, 'resume', preview_profile_sha256='0' * 64)
        self.assertEqual(len(self.history()), 2)


if __name__ == '__main__':
    unittest.main()
