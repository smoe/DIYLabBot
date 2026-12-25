"""Verify that the planning entry point exposes lab routines and their steps."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

from plan_lab_routine import compile_request, load_catalog


class LabRoutinePlanningTests(unittest.TestCase):
    def test_only_lab_routines_are_requestable(self):
        routines = load_catalog()['routines']
        self.assertEqual([routine['label'] for routine in routines], ['Zentrifugieren', 'Probentransport'])
        transport_steps = routines[1]['steps']
        for step in ('release', 'handover'):
            kind = next(row['kind'] for row in transport_steps if row['id'] == step)
            self.assertEqual(kind, 'synchronization')
        with self.assertRaisesRegex(ValueError, 'Unknown laboratory routine revision'):
            compile_request({'routine_id': 'ReleaseRack', 'routine_version': 1, 'parameters': {}})

    def test_cli_previews_a_centrifuge_load_and_keeps_each_step_pending(self):
        fixture = json.loads((ROOT / 'model/cf01-rack-batch.protocol.json').read_bytes())
        samples = [{'sample_id': row['id'], 'vessel_id': 'Tube.' + row['id'],
                    'rack_id': 'TestRack', 'slot_id': f"S{row['rack_slot']}"}
                   for row in fixture['samples']]
        request = {'routine_id': 'Centrifuge', 'routine_version': 1,
                   'parameters': {'samples': samples, **fixture['spin'],
                                  'overflow_policy': 'sequential_batches'}}
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'request.json'
            path.write_text(json.dumps(request), encoding='utf-8')
            output = subprocess.run([sys.executable, 'scripts/plan_lab_routine.py', 'plan', str(path)],
                                    cwd=ROOT, check=True, capture_output=True, text=True)
        plan = json.loads(output.stdout)
        self.assertEqual(plan['mode'], 'planning_only')
        self.assertEqual(plan['routine']['id'], 'Centrifuge')
        self.assertEqual([step['status'] for step in plan['steps']], ['pending'] * len(plan['steps']))
        self.assertEqual(plan['plan']['batches'][0]['samples'], samples)
        self.assertFalse(plan['plan']['performed'])
        self.assertEqual(plan['routine']['version'], 1)
        self.assertNotIn('verify_temperature', [step['id'] for step in plan['steps']])
        updated = compile_request({**request, 'routine_version': 2})
        self.assertEqual(updated['routine']['version'], 2)
        self.assertIn('verify_temperature', [step['id'] for step in updated['steps']])
        self.assertEqual(updated['plan'], plan['plan'])
        with self.assertRaisesRegex(ValueError, 'Parameters must match'):
            compile_request({**request, 'parameters': {**request['parameters'], 'temperature': None}})

    def test_version_two_plans_set_down_without_releasing_the_vehicle(self):
        parameters = {
            'mode': 'rack', 'carrier_id': 'Rack1', 'source_endpoint': 'LabA.Infeed',
            'target_endpoint': 'LabB.Infeed',
            'samples': [{'sample_id': 'Sample1', 'vessel_id': 'Tube1', 'rack_id': 'Rack1', 'slot_id': 'S1'}],
            'temperature': None,
            'staging': {'policy': 'set_down', 'method': 'ice_bath', 'endpoint_id': 'LabB.ColdStage',
                        'sample_temperature': None, 'max_wait_s': None},
        }
        request = {'routine_id': 'SampleTransport', 'routine_version': 2, 'parameters': parameters}
        plan = compile_request(request)['plan']
        self.assertEqual(plan['staging']['vehicle_reservation'], 'release_after_confirmed_handoff')
        self.assertIn('confirmed_empty_vehicle_load_bay', plan['staging']['prerequisites'])
        self.assertFalse(plan['staging']['vehicle_released'])
        with self.assertRaisesRegex(ValueError, 'Parameters must match'):
            compile_request({**request, 'routine_version': 1})


if __name__ == '__main__':
    unittest.main()
