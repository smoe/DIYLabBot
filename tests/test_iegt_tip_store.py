"""Verify the L01 compartment variant independently of plate execution."""
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

from build_department_order_browser import _runtime_archive
import iegt_tip_store as store
from manual_tasks import TaskError, digest
import ps01_logistics as ps


class TipStoreTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.binding = store.definition(logical_receivers=['PS02'])

    def test_variant_relocates_exactly_the_four_existing_reserve_boxes(self):
        base = ps.definition(logical_receivers=['PS02'], inventory_only=True)
        self.assertEqual(self.binding['initial_cargo'], base['initial_cargo'])
        self.assertEqual(base['source']['supply_station'], 'RF02')
        self.assertEqual(self.binding['source']['supply_station'], 'TipStore01')
        self.assertNotIn('RF02', json.dumps(self.binding['topology']))
        self.assertEqual([p for p in self.binding['topology']['endpoints'] if p['lab_id'] != 'TipStore01'],
                         [p for p in base['topology']['endpoints'] if p['lab_id'] != 'RF02'])
        stock = ps.initial_state('Store', 'Session', self.binding)
        ps.LogisticsReducer()._apply(stock, 'admit', {'evidence': 'test_fixture'},
                                    self.binding['topology']['owner_principal'])
        ps.sync(stock)
        ps.audit(stock)
        expected = {item['id']: item['initial_endpoint'].replace('RF02.', 'TipStore01.')
                    for item in base['source']['fixture']}
        self.assertEqual(sum(p.startswith('TipStore01.') for p in expected.values()), 4)
        self.assertEqual({key: p['endpoint_id'] for key, p in stock['transport']['rack_placements'].items()},
                         expected)
        self.assertEqual({row['id']: row['initial_endpoint'] for row in self.binding['source']['fixture']},
                         expected)
        self.assertEqual(ps.available_tips(stock, 'PS01'), {'tip_10_ul': 68, 'tip_200_ul': 48, 'tip_1000_ul': 96})

    def test_compartment_handoff_and_courier_are_distinct(self):
        source = self.binding['store']
        self.assertEqual(source['compartment'], 'RightBench.Bay1.Level1')
        self.assertEqual(source['joints'], ['RightBench_Door1', 'RightBench_Door2'])
        self.assertIs(source['use_confirmed'], False)
        self.assertIsNone(source['capacity_boxes'])
        self.assertIsNone(source['dimensions_mm'])
        self.assertNotIn('accessible', source)
        topology = self.binding['topology']
        self.assertEqual([a['id'] for a in topology['agents'] if a['kind'] == 'human'], [source['agent_id']])
        endpoints = {p['id']: p['holder_id'] for p in topology['endpoints'] if p['lab_id'] == source['id']}
        self.assertNotEqual(endpoints.pop('TipStore01.Outfeed'), source['compartment'])
        self.assertEqual(endpoints, {f'TipStore01.S0{i}': source['compartment'] for i in range(1, 5)})

    def test_invalid_store_references_assignments_and_access_are_rejected(self):
        (ROOT / 'exports').mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=ROOT / 'exports') as tmp:
            path = Path(tmp) / 'variant.json'
            for section, key, value in [
                ('base', 'source_sha256', '0' * 64), ('room', 'source_sha256', '0' * 64),
                ('store', 'compartment', 'RightBench.Bay1.Level8'), ('store', 'capacity_boxes', 4),
                ('store', 'door_open', True), ('store', 'id', 'PS02'), ('agent', 'kind', 'robot'),
                ('slots', 'Carrier.Fresh10', 'S02'), ('slots', 'Carrier.Stock10', 'S05'),
            ]:
                with self.subTest(section=section, key=key, value=value):
                    spec = json.loads(store.SOURCE.read_bytes())
                    spec[section][key] = value
                    path.write_text(json.dumps(spec), encoding='utf-8')
                    with self.assertRaises(TaskError):
                        store.definition(path, logical_receivers=['PS02'])

    def test_store_dependencies_resolve_in_the_isolated_browser_package(self):
        bundle, sources = _runtime_archive(self.binding)
        self.assertFalse(any(name.endswith('.step') for name in sources))
        pins = self.binding['source_files_sha256']
        for path in [store.SOURCE, ps.SOURCE, ROOT / 'model/lab-room-l01.shared.json',
                     ROOT / 'model/furnishings/l01.furnishings.json', ROOT / 'scripts/iegt_tip_store.py']:
            self.assertEqual(pins[path.relative_to(ROOT).as_posix()], digest(path.read_bytes()))
        with tempfile.TemporaryDirectory() as tmp, ZipFile(io.BytesIO(bundle)) as archive:
            archive.extractall(tmp)
            subprocess.run([sys.executable, '-IB', '-c', """
import sys
sys.path.insert(0, 'scripts')
from iegt_tip_store import definition
assert definition()['store']['joints'] == ['RightBench_Door1', 'RightBench_Door2']
"""], cwd=tmp, check=True)


if __name__ == '__main__':
    unittest.main()
