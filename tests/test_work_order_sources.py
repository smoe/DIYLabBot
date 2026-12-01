"""Check that a new department and routine revision can join through the catalogue."""
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

from manual_tasks import TaskError, digest
from run_work_orders import DEMO_ORDER, run_demo
from work_order_sources import SOURCE, load_definition


class WorkOrderSourceTests(unittest.TestCase):
    def setUp(self):
        (ROOT / 'exports').mkdir(exist_ok=True)
        directory = tempfile.TemporaryDirectory(prefix='work-order-source-', dir=ROOT / 'exports')
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name)
        self.profile = json.loads(SOURCE.read_bytes())

    def write(self, name, value):
        path = self.directory / name
        path.write_text(json.dumps(value), encoding='utf-8')
        return path

    def test_another_site_and_a_revised_routine_join_from_sources(self):
        fixture = json.loads((ROOT / self.profile['transport']['source']).read_bytes())
        endpoint = 'SYN.ExternalLab.Handover.S1'
        receiver = 'SYN.ExternalLab.Receiver'
        fixture['endpoints'].append({'id': endpoint, 'site_id': 'SYN.Site02', 'lab_id': 'SYN.ExternalLab',
                                     'holder_id': 'SYN.ExternalLab.Handover', 'place_id': 'S1',
                                     'principal': receiver})
        fixture_path = self.write('transport.json', fixture)
        self.profile['transport'] = {'source': str(fixture_path.relative_to(ROOT)),
                                     'source_sha256': digest(fixture_path.read_bytes())}
        self.profile['departments'].append({
            'id': 'ExternalLab', 'label': 'External test department', 'kind': 'department',
            'status': 'confirmed', 'location': {'site_id': 'ExternalSite', 'area': 'Test lab'},
            'endpoint_ids': [endpoint], 'roles': ['target_endpoint'],
        })
        revision = copy.deepcopy(next(row for row in self.profile['routines'] if row['id'] == 'AcceptRack'))
        revision.update(version=2, department_id='ExternalLab')
        self.profile['routines'].append(revision)
        self.profile['workflow']['version'] = 2
        self.profile['workflow']['steps'][-1]['routine_version'] = 2
        self.profile['pilot']['target_endpoint'] = endpoint

        definition = load_definition(self.write('profile.json', self.profile))
        report = run_demo(self.directory / 'workflows.sqlite3', 'SYN.ExternalTest', definition)
        order = report['orders'][DEMO_ORDER]
        self.assertTrue(report['passed'])
        self.assertEqual(order['plan']['steps'][-1]['routine_version'], 2)
        self.assertEqual(order['acceptance']['principal'], receiver)
        self.assertEqual(order['acceptance']['endpoint_id'], endpoint)
        self.assertEqual({row['id'] for row in definition['departments']},
                         {'IEGT', 'Other', 'Logistics', 'ExternalLab'})

    def test_equal_typed_source_and_target_cannot_be_swapped(self):
        release = self.profile['workflow']['steps'][0]
        release['input_from']['source_endpoint'] = 'order.target_endpoint'
        with self.assertRaisesRegex(TaskError, 'Incompatible input binding'):
            load_definition(self.write('profile.json', self.profile))

    def test_one_endpoint_cannot_belong_to_two_departments(self):
        self.profile['departments'][1]['endpoint_ids'].append('LabA.S1')
        with self.assertRaisesRegex(TaskError, 'multiply assigned fixture endpoint'):
            load_definition(self.write('profile.json', self.profile))


if __name__ == '__main__':
    unittest.main()
