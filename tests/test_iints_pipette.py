"""Check the reversible syringe drive and distinguish usable stroke from nominal capacity."""

import copy
import json
import math
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import iints_pipette as model


VARIANTS = ('insulin_syringe', 'iints_reservoir')


class IintsPipetteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.spec = model.load()

    def case(self, variant):
        case = model.case_spec(self.spec, variant)
        return case, model.parameters(case)

    def test_syringe_variants_preserve_capacity_and_reserve_both_ends(self):
        for variant, nominal in zip(VARIANTS, (300, 3000)):
            with self.subTest(variant=variant):
                case, p = self.case(variant)
                area = math.pi * p['barrelInnerRadius'] ** 2
                self.assertEqual(case['nominal_capacity_ul'], nominal)
                self.assertAlmostEqual(area * p['sweptStroke'], nominal)
                self.assertGreater(p['endReserve'], 0)
                self.assertAlmostEqual(p['sweptStroke'] - p['workStroke'], 2 * p['endReserve'])
                self.assertLess(area * p['workStroke'], nominal)
                interface = model.expanded(case, p)['interfaces']
                self.assertAlmostEqual(interface['usable_geometric_displacement_ul'], area * p['workStroke'])
                self.assertLess(interface['full_step_geometric_displacement_ul'], nominal)
                self.assertIsNone(interface['verified_minimum_transfer_ul'])
                self.assertIs(interface['delivered_liquid_verified'], False)
        _, reservoir = self.case('iints_reservoir')
        self.assertAlmostEqual(2 * reservoir['barrelInnerRadius'], 9.5)

    def test_same_small_volume_moves_fine_plunger_farther_and_can_be_dispensed(self):
        strokes = {}
        for variant in VARIANTS:
            with self.subTest(variant=variant):
                case, p = self.case(variant)
                start = p['workStroke'] / 4
                aspirated = model.target_stroke(case, p, start, 'aspirate', 5)
                strokes[variant] = aspirated - start
                self.assertAlmostEqual(strokes[variant] * math.pi * p['barrelInnerRadius'] ** 2, 5)
                dispensed = model.target_stroke(case, p, aspirated, 'dispense', 5)
                self.assertAlmostEqual(dispensed, start)
        self.assertGreater(strokes['insulin_syringe'], strokes['iints_reservoir'])

    def test_stroke_conversion_rejects_empty_dispense_and_overfilled_aspiration(self):
        for variant in VARIANTS:
            case, p = self.case(variant)
            usable = math.pi * p['barrelInnerRadius'] ** 2 * p['workStroke']
            with self.subTest(variant=variant):
                self.assertAlmostEqual(model.target_stroke(case, p, 0, 'aspirate', usable), p['workStroke'])
                self.assertAlmostEqual(model.target_stroke(case, p, p['workStroke'], 'dispense', usable), 0)
                for start, action, volume in (
                    (0, 'dispense', 1),
                    (p['workStroke'], 'aspirate', 1),
                    (0, 'aspirate', case['nominal_capacity_ul']),
                    (-0.1, 'aspirate', 10),
                    (p['workStroke'] + 0.1, 'dispense', 10),
                ):
                    with self.subTest(start=start, action=action, volume=volume), self.assertRaises(ValueError):
                        model.target_stroke(case, p, start, action, volume)

    def test_stroke_conversion_rejects_invalid_quantities_and_actions(self):
        case, p = self.case('insulin_syringe')
        for start, action, volume in (
            (0, 'prime', 1),
            (0, 'aspirate', -1),
            (0, 'aspirate', True),
            (0, 'aspirate', float('nan')),
            (0, 'aspirate', float('inf')),
            (float('nan'), 'aspirate', 1),
        ):
            with self.subTest(start=start, action=action, volume=volume), self.assertRaises(ValueError):
                model.target_stroke(case, p, start, action, volume)

    def test_capture_translates_both_jaws_and_plunger_with_barrel_and_outlet_fixed(self):
        for variant in VARIANTS:
            case, p = self.case(variant)
            source = model.expanded(case, p)
            bodies = {body['id']: body['component'] for body in source['bodies']}
            step = p['workStroke'] / 2
            sample = {'PlungerTravel': step}
            model.validate_pose(source, sample)
            with self.subTest(variant=variant):
                for name in ('PlungerButton', 'PlungerSeal', 'FrontJaw', 'RearJaw', 'LeadNut'):
                    self.assertEqual(list(model.displacement(source, bodies[name], sample)), [0, step, 0], name)
                for name in ('Barrel', 'Outlet', 'Spindle'):
                    self.assertEqual(list(model.displacement(source, bodies[name], sample)), [0, 0, 0], name)

    def test_plunger_stays_inside_barrel_and_between_capture_faces(self):
        for variant in VARIANTS:
            case, p = self.case(variant)
            source = model.expanded(case, p)
            components = {body['id']: body['component'] for body in source['bodies']}
            solids = {operation['body']: operation['shape'] for operation in source['operations']
                      if operation['action'] == 'create'}

            def axial_span(body, values):
                shape = solids[body]
                translation = model.displacement(source, components[body], values)[1]
                start = model.evaluate(shape['origin'][1], p) + translation
                length = shape['size'][1] if shape['kind'] == 'box' else shape['height']
                return start, start + model.evaluate(length, p)

            for sample in model.samples(case, p):
                values = sample['values_mm']
                with self.subTest(variant=variant, sample=sample['id']):
                    barrel_start, barrel_end = axial_span('Barrel', values)
                    seal_start, seal_end = axial_span('PlungerSeal', values)
                    self.assertGreaterEqual(seal_start - barrel_start + 1e-9, p['endReserve'])
                    self.assertGreaterEqual(barrel_end - seal_end + 1e-9, p['endReserve'])
                    button_start, button_end = axial_span('PlungerButton', values)
                    _, pull_face = axial_span('FrontJaw', values)
                    push_face, _ = axial_span('RearJaw', values)
                    self.assertLessEqual(pull_face, button_start)
                    self.assertLessEqual(button_end, push_face)
                    self.assertLess(max(button_start - pull_face, push_face - button_end),
                                    button_end - button_start)

    def test_cartridge_variants_share_the_same_drive_and_mounting_footprint(self):
        fixed_drive = {'BasePlate', 'GuideRailLeft', 'GuideRailRight', 'Spindle', 'Motor',
                       'FrontRailSupportLeft', 'FrontRailSupportRight',
                       'RearRailSupportLeft', 'RearRailSupportRight'}
        capture = {'FrontJaw', 'RearJaw', 'JawBridge', 'LeadNut'}
        structures = []
        for variant in VARIANTS:
            case, p = self.case(variant)
            source = model.expanded(case, p)
            structures.append({
                op['id']: (op['action'], model.portable.numeric_shape(op['shape'], p))
                for op in source['operations'] if op['body'] in fixed_drive | capture
            })
        self.assertTrue(fixed_drive | capture <= structures[0].keys())
        self.assertEqual(*structures)

    def test_outlet_projects_its_full_length_beyond_the_frame(self):
        for variant in VARIANTS:
            case, p = self.case(variant)
            source = model.expanded(case, p)
            solids = {op['body']: op['shape'] for op in source['operations'] if op['action'] == 'create'}
            tip = model.evaluate(solids['Outlet']['origin'][1], p)
            self.assertAlmostEqual(tip, source['interfaces']['outlet']['point_mm'][1])
            self.assertGreaterEqual(
                min(model.evaluate(shape['origin'][1], p)
                    for body, shape in solids.items() if body != 'Outlet'),
                tip + p['outletLength'],
            )

    def test_sweep_covers_both_ends_and_native_commands_use_one_bounded_slider(self):
        for variant in VARIANTS:
            case, p = self.case(variant)
            source = model.expanded(case, p)
            values = [sample['values_mm'] for sample in model.samples(case, p)]
            for sample in values:
                model.validate_pose(source, sample)
            model.validate_pose(source, model.pose(case, p))
            with self.subTest(variant=variant):
                self.assertIn({'PlungerTravel': 0}, values)
                self.assertIn({'PlungerTravel': p['workStroke']}, values)
                self.assertEqual(len(source['joints']), 1)
                self.assertEqual(list(source['joints'][0]['limits_mm']), [0, p['workStroke']])
                for invalid in (-0.1, p['workStroke'] + 0.1, float('nan'), True):
                    with self.assertRaises(ValueError):
                        model.validate_pose(source, {'PlungerTravel': invalid})
                commands = model.solidcraft_commands(case, p)
                joints = [command['params'] for command in commands if command['command'] == 'joint.create']
                self.assertEqual([(joint['name'], joint['type']) for joint in joints], [('PlungerTravel', 'slider')])

    def test_schema_requires_a_concept_and_both_declared_variants(self):
        try:
            from jsonschema import Draft202012Validator
        except ImportError:
            self.skipTest('jsonschema unavailable')
        raw = json.loads(model.SOURCE.read_text(encoding='utf-8'))
        schema = json.loads(model.SCHEMA.read_text(encoding='utf-8'))
        Draft202012Validator.check_schema(schema)
        validator = Draft202012Validator(schema)
        validator.validate(raw)
        altered = copy.deepcopy(raw)
        del altered['variants']['insulin_syringe']
        self.assertFalse(validator.is_valid(altered))
        altered = copy.deepcopy(raw)
        first_flag = next(iter(altered['qualification']))
        altered['qualification'][first_flag] = True
        self.assertFalse(validator.is_valid(altered))


if __name__ == '__main__':
    unittest.main()
