"""Synthetic IEGT result orders over the same journal as department rack transfers."""
from base64 import b64decode, b64encode
import copy
import io
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

from build_department_order_browser import _runtime_archive
from department_order_browser import BrowserOrders
from department_orders_view import RequestError, owner
import iegt_results as results
from manual_tasks import TaskError, digest
from work_order_sources import SOURCE


class ResultOrderTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)
        self.open_session('original')

    def open_session(self, name, database=None):
        self.session = BrowserOrders(self.folder / (name + '.sqlite'), SOURCE, digest(SOURCE.read_bytes()), database)
        self.addCleanup(self.session.close)
        self.flow = self.session.flow
        self.owner = owner(self.flow.state)

    def request(self, order_id, routine, **args):
        return self.session.request('IEGT', {'order_id': order_id, 'request_id': 'Request.' + order_id,
                                             'routine_id': routine, **args})['order']

    def advance(self, order_id, step):
        return self.session.advance('IEGT', {'order_id': order_id, 'request_id': step + '.' + order_id,
                                             'step': step})['order']

    def test_isolated_browser_archive_resolves_plate_without_vendor_motor_cad(self):
        archive, pins = _runtime_archive(self.flow.state['definition'])
        self.assertFalse(any(name.endswith('.step') for name in pins))
        with ZipFile(io.BytesIO(archive)) as bundle:
            bundle.extractall(self.folder)
        subprocess.run([sys.executable, '-IB', '-c', """
import sys
sys.path.insert(0, 'scripts')
from department_order_browser import BrowserOrders
from manual_tasks import digest
from work_order_sources import SOURCE
browser = BrowserOrders('isolated.sqlite', SOURCE, digest(SOURCE.read_bytes()))
browser.request('IEGT', {'order_id': 'A', 'request_id': 'Request', 'routine_id': 'PreparePlate',
                         'map_id': 'PS01.Matrix96'})
row = browser.advance('IEGT', {'order_id': 'A', 'request_id': 'Record', 'step': 'record_plate'})['order']
assert len(row['result']['wells']) == 96 and not row['result']['issues']
browser.close()
"""], cwd=self.folder, check=True)

    def test_scoped_report_and_plate_options(self):
        plans = self.session.read('IEGT')['create_options']['plans']
        fields = {p['routine_id']: p['fields'][0] for p in plans if p['routine_id'] in results.IDS}
        self.assertEqual({row['id'] for row in fields['MeasurementReport']['options']}, {'Qubit', 'NanoDrop'})
        self.assertEqual(fields['PreparePlate']['options'][0]['id'], 'PS01.Matrix96')
        other = self.session.read('Other')['create_options']['plans']
        self.assertFalse(any(row['routine_id'] in results.IDS for row in other))
        with self.assertRaises((RequestError, TaskError)):
            self.session.request('Other', {'order_id': 'A', 'request_id': 'Request.A',
                                           'routine_id': 'MeasurementReport', 'instrument_id': 'NanoDrop'})
        for args in ({}, {'instrument_id': 'Other'}, {'instrument_id': 'NanoDrop', 'rack_id': 'A'}):
            with self.assertRaises((RequestError, TaskError)):
                self.request('Bad', 'MeasurementReport', **args)
        self.assertFalse(self.flow.state['orders'])

    def test_both_fixture_files_join_on_ids_and_require_explicit_review(self):
        for instrument, file in [('NanoDrop', 'nanodrop/one-synthetic.csv'),
                                 ('Qubit', 'qubit-4/synthetic-report.csv')]:
            order = self.request(instrument, 'MeasurementReport', instrument_id=instrument)
            self.assertEqual(order['next_step'], 'import_report')
            with self.assertRaises(TaskError):
                self.flow.act('result_step', self.owner, 'Skip', order_id=instrument, step='review_report')
            imported = self.advance(instrument, 'import_report')
            self.assertEqual(imported['status'], 'awaiting_review')
            self.assertNotIn('file_base64', imported['result'])
            self.assertFalse(self.flow.report()['passed'])
            record = self.flow.state['orders'][instrument]['steps']['import_report']['output']
            content = (ROOT / 'tests/fixtures' / file).read_bytes()
            self.assertEqual(b64decode(record['file_base64']), content)
            self.assertEqual(record['file_sha256'], digest(content))
            self.assertEqual(set(record['results']), {'Sample01', 'Sample02', 'Sample03'})
            if instrument == 'NanoDrop':
                self.assertEqual(record['results']['Sample01']['metrics']['concentration']['value'], 11)
                self.assertEqual(record['results']['Sample03']['source_row'], 4)
            else:
                self.assertEqual(record['results']['Sample01']['measurement_id'], 'SYN-QB-FIXTURE.A01.P0003.M01')
                self.assertEqual(record['results']['Sample02']['original_concentration']['value'], 10)
            with self.assertRaises(TaskError):
                self.flow.act('result_step', 'Alien', 'WrongRole', order_id=instrument, step='review_report')
            with self.assertRaises(TaskError):
                self.flow.act('result_step', self.owner, 'WrongReceipt', order_id=instrument, step='review_report',
                              evidence={'decision': 'accepted'})
            self.assertEqual(self.advance(instrument, 'review_report')['status'], 'completed')
        self.assertTrue(self.flow.report()['passed'])
        self.assertEqual(self.flow.state['transport']['jobs'], {})

    def test_conflicting_csv_keeps_original_and_blocks_review_across_restart(self):
        self.request('Report', 'MeasurementReport', instrument_id='NanoDrop')
        csv = (ROOT / 'tests/fixtures/nanodrop/one-synthetic.csv').read_bytes().replace(b'M002', b'M001')
        bad = {'file_base64': b64encode(csv).decode('ascii')}
        self.flow.act('result_step', self.owner, 'BadFile', order_id='Report', step='import_report', evidence=bad)
        self.open_session('restored', self.session.database())
        row = self.session.read('IEGT')['orders'][0]
        self.assertEqual(row['status'], 'reconciliation_required')
        self.assertIn('duplicate_measurement', row['result']['issues'])
        self.assertIn('measurement_identity_mismatch', row['result']['issues'])
        self.assertFalse(row['result']['results'])
        with self.assertRaises(TaskError):
            self.flow.act('result_step', self.owner, 'Force', order_id='Report', step='review_report')
        resolved = self.advance('Report', 'reconcile_result')
        self.assertEqual(resolved['status'], 'awaiting_review')
        self.assertEqual(self.advance('Report', 'review_report')['status'], 'completed')
        self.assertEqual(self.flow.state['requests']['BadFile']['arguments']['evidence'], bad)
        issue = self.flow.report()['orders']['Report']['discrepancies'][0]
        self.assertEqual(issue['request_id'], 'BadFile')
        self.assertIsNotNone(issue['resolved_by'])

    def test_plate_plan_replay_and_submitted_permutation_preserve_identity_and_stock(self):
        self.request('Plate', 'PreparePlate', map_id='PS01.Matrix96')
        first = self.advance('Plate', 'record_plate')['result']
        self.assertEqual(len(first['wells']), 96)
        self.assertEqual(first['requested_wells'], first['wells'])
        self.assertEqual(first['tips_used'], {'tip_10_ul': 28, 'tip_200_ul': 240, 'tip_1000_ul': 0})
        self.assertFalse(first['stock_booked'])
        self.assertEqual(self.advance('Plate', 'receive_plate')['status'], 'completed')
        args = {'order_id': 'Reordered', 'routine_id': 'PreparePlate', 'map_id': 'PS01.Matrix96'}
        mapping = {well: well for well in first['wells']}
        with self.assertRaises(TaskError):
            self.flow.act('request', self.owner, 'BadMap', **args, submitted_map={**mapping, 'A01': 'H12'})
        mapping['H12'], mapping['A01'] = 'A01', 'H12'
        self.flow.act('request', self.owner, 'Reorder', **args, submitted_map=mapping)
        reordered = self.advance('Reordered', 'record_plate')['result']
        self.assertNotEqual(first['plate_id'], reordered['plate_id'])
        self.assertEqual(reordered['wells']['A01'], first['wells']['H12'])
        self.assertEqual(reordered['wells']['H12'], first['wells']['A01'])
        self.advance('Reordered', 'receive_plate')
        self.assertTrue(self.flow.report()['passed'])

    def test_wrong_plate_map_and_consumables_cannot_be_accepted_or_hidden(self):
        self.request('Plate', 'PreparePlate', map_id='PS01.Matrix96')
        bad = {'plate_id': 'WrongPlate', 'wells': {}, 'tips_used': {}}
        self.flow.act('result_step', self.owner, 'Mismatch', order_id='Plate', step='record_plate', evidence=bad)
        row = self.session.read('IEGT')['orders'][0]
        self.assertEqual(row['result']['issues'], ['wrong_plate', 'well_map_mismatch', 'consumables_mismatch'])
        with self.assertRaises(TaskError):
            self.flow.act('result_step', self.owner, 'Force', order_id='Plate', step='receive_plate')
        self.advance('Plate', 'reconcile_result')
        self.advance('Plate', 'receive_plate')
        state = self.flow.state
        changed = copy.deepcopy(state['orders']['Plate'])
        changed['steps']['record_plate']['output']['wells']['A01'] = {}
        with self.assertRaises(TaskError):
            results.audit(state, changed)
        self.assertTrue(self.flow.report()['passed'])


if __name__ == '__main__':
    unittest.main()
