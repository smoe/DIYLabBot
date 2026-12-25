"""Check capacity, source limits and identity retention in the CF01 planner."""
import copy
import math
from pathlib import Path
import sys
import unittest


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

import centrifuge_model as station
import cf01_rack_batch as fixture
from lab_routine_centrifuge import plan_centrifuge


class CentrifugePlanningTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fixture = fixture.load()
        cls.capacity = len(cls.fixture['samples'])

    def parameters(self, count, **changes):
        samples = [{'sample_id': f'Sample{number}', 'vessel_id': f'Vessel{number}',
                    'rack_id': f'Rack{number // self.capacity}', 'slot_id': f'S{number % self.capacity}'}
                   for number in range(count)]
        return {'samples': samples, **self.fixture['spin'], 'overflow_policy': 'sequential_batches', **changes}

    def test_exact_load_uses_source_settings_and_preserves_input(self):
        parameters = self.parameters(self.capacity)
        saved = copy.deepcopy(parameters)
        plan = plan_centrifuge(parameters)
        spec = station.load()
        expected_rpm = station.rpm_for_rcf(parameters['rcf_x_g'], station.parameters(spec)['bottom_radius'])
        self.assertEqual(parameters, saved)
        self.assertEqual(plan['routine_id'], 'Centrifuge')
        self.assertEqual(plan['status'], 'planned')
        self.assertIs(plan['performed'], False)
        self.assertEqual(plan['blockers'], [])
        self.assertEqual(plan['capacity'], {'rotor_slots': spec['rotor']['slots'], 'mock_required_slots': self.capacity})
        self.assertEqual(plan['batches'][0]['samples'], parameters['samples'])
        self.assertEqual(plan['settings']['derived_rpm'], expected_rpm)
        self.assertEqual(plan['settings']['rcf_x_g'], parameters['rcf_x_g'])
        self.assertIsNone(plan['parameters']['acceleration_rpm_s'])
        self.assertIn('confirmed_opposite_pair_balance', plan['execution_prerequisites'])
        self.assertEqual(plan['sources'][fixture.SOURCE.relative_to(ROOT).as_posix()], station.digest(fixture.SOURCE))

    def test_sequential_loads_keep_a_remainder_visible_without_filling_it(self):
        parameters = self.parameters(self.capacity * 2 + 1)
        plan = plan_centrifuge(parameters)
        self.assertEqual(plan['status'], 'blocked')
        self.assertIsNone(plan['settings'])
        self.assertEqual([batch['status'] for batch in plan['batches']], ['planned', 'planned', 'waiting_for_full_load'])
        self.assertEqual([len(batch['samples']) for batch in plan['batches']], [self.capacity, self.capacity, 1])
        self.assertEqual([row for batch in plan['batches'] for row in batch['samples']], parameters['samples'])
        self.assertEqual(plan['blockers'][0]['code'], 'requires_full_rotor_load')
        self.assertEqual(plan['blockers'][0]['selected_count'], 1)
        self.assertEqual(plan['blockers'][0]['required_count'], self.capacity)

    def test_duplicate_samples_vessels_and_places_rejected(self):
        for fields in (('sample_id',), ('vessel_id',), ('rack_id', 'slot_id')):
            with self.subTest(fields=fields):
                parameters = self.parameters(self.capacity + 1)
                for name in fields:
                    parameters['samples'][-1][name] = parameters['samples'][0][name]
                with self.assertRaisesRegex(ValueError, 'must be unique'):
                    plan_centrifuge(parameters)

    def test_ramps_are_explicit_blockers(self):
        plan = plan_centrifuge(self.parameters(self.capacity, acceleration_rpm_s=1, braking_rpm_s=2))
        self.assertEqual(plan['status'], 'blocked')
        self.assertIsNone(plan['settings'])
        self.assertEqual(plan['batches'][0]['status'], 'blocked')
        self.assertEqual([(row['code'], row['parameter']) for row in plan['blockers']],
                         [('requires_supported_ramp', 'acceleration_rpm_s'), ('requires_supported_ramp', 'braking_rpm_s')])

    def test_single_load_does_not_split_overflow(self):
        parameters = self.parameters(self.capacity + 1, overflow_policy='single_load_required')
        plan = plan_centrifuge(parameters)
        self.assertEqual(plan['status'], 'blocked')
        self.assertEqual(plan['blockers'][0]['code'], 'requires_single_load_capacity')
        self.assertEqual(len(plan['batches']), 1)
        self.assertEqual(plan['batches'][0]['samples'], parameters['samples'])
        self.assertEqual(plan['batches'][0]['status'], 'blocked')

    def test_rejects_nonfinite_settings_and_blocks_out_of_range_rcf(self):
        for setting in (False, math.inf, math.nan, -1, 10 ** 400):
            with self.subTest(setting=setting):
                with self.assertRaisesRegex(ValueError, 'rcf_x_g must be a finite positive number'):
                    plan_centrifuge(self.parameters(self.capacity, rcf_x_g=setting))
        spec = station.load()
        plan = plan_centrifuge(self.parameters(self.capacity, rcf_x_g=spec['rotor']['target_rcf_x_g'] + 1))
        self.assertEqual(plan['blockers'][0]['code'], 'requires_supported_spin_setting')
        self.assertIsNone(plan['settings'])

    def test_chamber_requirement_is_separate_from_sample_staging(self):
        chamber = {'min_deg_c': 3, 'max_deg_c': 5}
        staging = {'policy': 'hold_on_vehicle', 'method': 'ice_bath', 'endpoint_id': None,
                   'sample_temperature': {'min_deg_c': 0, 'max_deg_c': 2}, 'max_wait_s': 90}
        parameters = self.parameters(self.capacity, temperature=chamber, staging=staging)
        saved = copy.deepcopy(parameters)
        plan = plan_centrifuge(parameters)
        self.assertEqual(parameters, saved)
        self.assertEqual(plan['parameters']['temperature'], chamber)
        self.assertEqual(plan['parameters']['staging'], staging)
        self.assertEqual(plan['staging']['vehicle_reservation'], 'retained')
        self.assertFalse(plan['staging']['vehicle_released'])
        self.assertFalse(plan['staging']['conditions_verified'])
        self.assertFalse(plan['performed'])
        self.assertEqual(plan['status'], 'blocked')
        self.assertEqual([row['code'] for row in plan['blockers']],
                         ['requires_centrifuge_temperature_control', 'requires_chamber_temperature_evidence',
                          'requires_confirmed_on_vehicle_staging', 'requires_staged_sample_temperature_evidence',
                          'requires_staging_elapsed_time_evidence'])
        self.assertIsNone(plan['settings'])

    def test_null_temperature_preserves_supported_plan_and_invalid_bounds_fail(self):
        legacy = plan_centrifuge(self.parameters(self.capacity))
        explicit = plan_centrifuge(self.parameters(self.capacity, temperature=None, staging=None))
        self.assertEqual(explicit['settings'], legacy['settings'])
        self.assertEqual(explicit['blockers'], [])
        self.assertIsNone(explicit['parameters']['temperature'])
        self.assertIsNone(explicit['parameters']['staging'])
        with self.assertRaisesRegex(ValueError, 'Finite ordered centrifuge chamber temperature'):
            plan_centrifuge(self.parameters(self.capacity, temperature={'min_deg_c': 5, 'max_deg_c': 4}))


if __name__ == '__main__':
    unittest.main()
