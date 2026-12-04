"""Verify sample transport planning and fail-closed environmental requirements."""
import copy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))

from async_transport_domain import DomainError
from lab_routine_transport import plan_transport


class SampleTransportPlanTests(unittest.TestCase):
    def setUp(self):
        self.parameters = {
            'mode': 'rack', 'carrier_id': 'Rack1', 'source_endpoint': 'LabA.S1', 'target_endpoint': 'LabB.S1',
            'samples': [{'sample_id': 'Sample2', 'vessel_id': 'Vessel2', 'rack_id': 'Rack1', 'slot_id': 'A02'},
                        {'sample_id': 'Sample1', 'vessel_id': 'Vessel1', 'rack_id': 'Rack1', 'slot_id': 'A01'}],
            'temperature': None,
        }

    def test_normalizes_rack_manifest_and_cannot_dispatch(self):
        before = copy.deepcopy(self.parameters)
        result = plan_transport(self.parameters)
        self.assertEqual(self.parameters, before)
        self.assertEqual([row['slot_id'] for row in result['parameters']['samples']], ['A01', 'A02'])
        self.assertEqual(result['parameters']['temperature'], None)
        self.assertEqual(result['mode'], 'planning_only')
        self.assertEqual(result['blockers'], ['physical_transport_unbound'])
        self.assertFalse(result['dispatch_allowed'])
        self.assertTrue(result['existing_t1_rack_demo_available'])

    def test_single_specimen_requires_separate_carrier_and_temperature_evidence(self):
        self.parameters.update(mode='single_sample', carrier_id='SingleCarrier01',
                               samples=self.parameters['samples'][:1],
                               temperature={'min_deg_c': 3.5, 'max_deg_c': 8.5})
        result = plan_transport(self.parameters)
        self.assertEqual(result['parameters'], self.parameters)
        self.assertEqual(result['blockers'], ['physical_transport_unbound', 'single_carrier_binding_unavailable',
                                             'temperature_evidence_required'])
        self.assertFalse(result['dispatch_allowed'])
        self.parameters['carrier_id'] = 'Vessel2'
        with self.assertRaisesRegex(DomainError, 'distinct'):
            plan_transport(self.parameters)

    def test_rejects_empty_or_inconsistent_manifests(self):
        original = copy.deepcopy(self.parameters)
        for field in ('sample_id', 'vessel_id', 'slot_id'):
            with self.subTest(field=field):
                altered = copy.deepcopy(original)
                altered['samples'][1][field] = altered['samples'][0][field]
                with self.assertRaisesRegex(DomainError, 'must be unique'):
                    plan_transport(altered)
        self.parameters['samples'][1]['rack_id'] = 'WrongRack'
        with self.assertRaisesRegex(DomainError, 'selected carrier rack'):
            plan_transport(self.parameters)
        with self.assertRaisesRegex(DomainError, 'exactly one vessel'):
            plan_transport({**original, 'mode': 'single_sample'})
        with self.assertRaisesRegex(DomainError, 'nonempty'):
            plan_transport({**original, 'samples': []})

    def test_rejects_invalid_endpoints_parameters_and_temperatures(self):
        with self.assertRaisesRegex(DomainError, 'distinct source and target'):
            plan_transport({**self.parameters, 'target_endpoint': self.parameters['source_endpoint']})
        with self.assertRaisesRegex(DomainError, 'Exact sample transport parameters'):
            plan_transport({**self.parameters, 'temperature_measured': True})
        for low, high in ((8, 4), (True, 8), (-274, -273), (0, float('nan')), (0, float('inf')), (0, 10**400)):
            with self.subTest(low=low, high=high):
                with self.assertRaisesRegex(DomainError, 'Finite ordered'):
                    plan_transport({**self.parameters, 'temperature': {'min_deg_c': low, 'max_deg_c': high}})
        result = plan_transport({**self.parameters, 'temperature': {'min_deg_c': 4, 'max_deg_c': 4}})
        self.assertIn('temperature_evidence_required', result['blockers'])
        self.assertFalse(result['dispatch_allowed'])


if __name__ == '__main__':
    unittest.main()
