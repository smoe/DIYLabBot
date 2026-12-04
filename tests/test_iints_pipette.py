"""Check the reversible syringe drive and distinguish usable stroke from nominal capacity."""

import copy
import json
import math
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import iints_pipette as model


VARIANTS = ('insulin_syringe', 'iints_reservoir')
DRIVE_JOINTS = ('MotorRotation', 'LeftScrewRotation', 'RightScrewRotation')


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
                ratio = interface['synchronized_drive']['signed_motor_to_screw_ratio']
                self.assertAlmostEqual(interface['full_step_geometric_displacement_ul'],
                                       area * p['screwLead'] * abs(ratio) / case['full_steps_per_revolution'])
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
            sample = model.joint_values(p, step)
            model.validate_pose(source, sample)
            with self.subTest(variant=variant):
                for name in ('PlungerButton', 'PlungerSeal', 'FrontJaw', 'RearJaw',
                             'PlungerPadShim', 'PlungerPressurePad', 'LeadNutLeft', 'LeadNutRight'):
                    self.assertEqual(bodies[name], 'Carriage', name)
                for name in ('Barrel', 'Outlet', 'GuideRailLeft', 'GuideRailRight'):
                    self.assertEqual(bodies[name], 'Frame', name)
                slider = next(joint for joint in source['joints'] if joint['id'] == 'PlungerTravel')
                self.assertEqual(slider['child'], 'Carriage')
                self.assertEqual(slider['axis'], [0, 1, 0])

    def test_plunger_stays_inside_barrel_and_between_capture_faces(self):
        for variant in VARIANTS:
            case, p = self.case(variant)
            source = model.expanded(case, p)
            components = {body['id']: body['component'] for body in source['bodies']}
            solids = {operation['body']: operation['shape'] for operation in source['operations']
                      if operation['action'] == 'create'}

            def axial_span(body, values):
                shape = solids[body]
                translation = values['PlungerTravel'] if components[body] == 'Carriage' else 0
                start = model.evaluate(shape['origin'][1], p) + translation
                length = shape['size'][1] if shape['kind'] == 'box' else shape['height']
                return start, start + model.evaluate(length, p)

            for sample in model.samples(case, p):
                values = sample['joint_values']
                with self.subTest(variant=variant, sample=sample['id']):
                    barrel_start, barrel_end = axial_span('Barrel', values)
                    seal_start, seal_end = axial_span('PlungerSeal', values)
                    self.assertGreaterEqual(seal_start - barrel_start + 1e-9, p['endReserve'])
                    self.assertGreaterEqual(barrel_end - seal_end + 1e-9, p['endReserve'])
                    button_start, button_end = axial_span('PlungerButton', values)
                    _, pull_face = axial_span('FrontJaw', values)
                    push_face, _ = axial_span('PlungerPadShim', values)
                    self.assertAlmostEqual(pull_face, button_start, delta=1e-8)
                    self.assertAlmostEqual(button_end, push_face, delta=1e-8)

    def test_cartridge_variants_share_the_same_drive_and_mounting_footprint(self):
        fixed_drive = {'BasePlate', 'GuideRailLeft', 'GuideRailRight', 'Motor',
                       'FrontRailSupportLeft', 'FrontRailSupportRight',
                       'RearRailSupportLeft', 'RearRailSupportRight'}
        drive = {'SpindleLeft', 'SpindleRight', 'MotorGear', 'LeftGear', 'RightGear'}
        capture = {'FrontJaw', 'RearJaw', 'JawBridgeLeft', 'JawBridgeRight',
                   'PlungerPadShim', 'PlungerPressurePad', 'LeadNutLeft', 'LeadNutRight',
                   'GuideBushingFrontLeft', 'GuideBushingFrontRight',
                   'GuideBushingRearLeft', 'GuideBushingRearRight'}
        shared = fixed_drive | drive | capture
        structures = []
        for variant in VARIANTS:
            case, p = self.case(variant)
            source = model.expanded(case, p)
            structures.append({
                op['id']: (op['action'], model.portable.numeric_shape(op['shape'], p))
                for op in source['operations'] if op['body'] in shared
            })
        self.assertTrue(shared <= structures[0].keys())
        self.assertEqual(*structures)

    def test_outlet_projects_its_full_length_beyond_the_frame(self):
        for variant in VARIANTS:
            case, p = self.case(variant)
            source = model.expanded(case, p)
            solids = {op['body']: op['shape'] for op in source['operations'] if op['action'] == 'create'}
            tip = model.evaluate(solids['Outlet']['origin'][1], p)
            self.assertAlmostEqual(tip, source['interfaces']['outlet']['point_mm'][1])

            def axial_start(shape):
                if shape['kind'] == 'polygon_prism' and shape['plane'] == 'XZ':
                    return model.evaluate(shape['offset'], p)
                return model.evaluate(shape['origin'][1], p)

            self.assertGreaterEqual(
                min(axial_start(shape) for body, shape in solids.items() if body != 'Outlet'),
                tip + p['outletLength'],
            )

    def test_opposed_motor_and_equal_screw_rotation_follows_aspirate_and_dispense(self):
        for variant in VARIANTS:
            case, p = self.case(variant)
            start = p['workStroke'] / 3
            aspired = model.target_stroke(case, p, start, 'aspirate', 5)
            dispensed = model.target_stroke(case, p, aspired, 'dispense', 5)
            initial, forward, reverse = [model.joint_values(p, travel)
                                         for travel in (start, aspired, dispensed)]
            with self.subTest(variant=variant):
                motor_change = forward['MotorRotation'] - initial['MotorRotation']
                self.assertGreater(motor_change, 0)
                for name in DRIVE_JOINTS[1:]:
                    screw_change = forward[name] - initial[name]
                    self.assertAlmostEqual(screw_change, -motor_change)
                    self.assertAlmostEqual(-screw_change / 360 * p['screwLead'], aspired - start)
                    self.assertGreater(reverse[name] - forward[name], 0)
                self.assertLess(reverse['MotorRotation'] - forward['MotorRotation'], 0)
                for name in initial:
                    self.assertAlmostEqual(reverse[name], initial[name])

    def test_both_screw_thrust_axes_are_centered_about_the_plunger(self):
        for variant in VARIANTS:
            case, p = self.case(variant)
            source = model.expanded(case, p)
            bodies = {body['id']: body['component'] for body in source['bodies']}
            solids = {op['body']: model.portable.numeric_shape(op['shape'], p)
                      for op in source['operations'] if op['action'] == 'create'}
            bores = {op['body']: model.portable.numeric_shape(op['shape'], p)
                     for op in source['operations'] if op['action'] == 'cut'
                     and op['body'] in {'LeadNutLeft', 'LeadNutRight'}}
            joints = {joint['id']: joint for joint in source['joints']}
            plunger_x, _, plunger_z = solids['PlungerSeal']['origin']
            offsets = []
            for side, sign in (('Left', -1), ('Right', 1)):
                with self.subTest(variant=variant, side=side):
                    screw = solids['Spindle' + side]
                    nut_bore = bores['LeadNut' + side]
                    joint = joints[side + 'ScrewRotation']
                    x, _, z = screw['origin']
                    self.assertAlmostEqual(z, plunger_z)
                    self.assertGreater(sign * (x - plunger_x), 0)
                    self.assertAlmostEqual(x, nut_bore['origin'][0])
                    self.assertAlmostEqual(z, nut_bore['origin'][2])
                    self.assertEqual(screw['axis'], [0, 1, 0])
                    self.assertEqual(nut_bore['axis'], screw['axis'])
                    self.assertGreater(nut_bore['radius'], screw['radius'])
                    self.assertEqual(joint['axis'], screw['axis'])
                    self.assertAlmostEqual(model.evaluate(joint['origin'][0], p), x)
                    self.assertAlmostEqual(model.evaluate(joint['origin'][2], p), z)
                    self.assertEqual(bodies['Spindle' + side], joint['child'])
                    self.assertEqual(bodies[side + 'Gear'], joint['child'])
                    nut_body = solids['LeadNut' + side]
                    nut_start = nut_body['origin'][1]
                    self.assertGreaterEqual(nut_start, screw['origin'][1])
                    self.assertLessEqual(nut_start + nut_body['size'][1] + p['workStroke'],
                                         screw['origin'][1] + screw['height'])
                    offsets.append(x - plunger_x)
            self.assertAlmostEqual(sum(offsets), 0)
            self.assertEqual(bodies['MotorGear'], joints['MotorRotation']['child'])

    def test_two_bushings_per_side_remain_supported_over_the_working_stroke(self):
        for variant in VARIANTS:
            case, p = self.case(variant)
            source = model.expanded(case, p)
            bodies = {body['id']: body['component'] for body in source['bodies']}
            solids = {op['body']: model.portable.numeric_shape(op['shape'], p)
                      for op in source['operations'] if op['action'] == 'create'}
            for side in ('Left', 'Right'):
                with self.subTest(variant=variant, side=side):
                    rail_name = 'GuideRail' + side
                    rail = solids[rail_name]
                    self.assertEqual(bodies[rail_name], 'Frame')
                    self.assertEqual(rail['axis'], [0, 1, 0])
                    x, rail_start, z = rail['origin']
                    rail_end = rail_start + rail['height']
                    spans = []
                    for end in ('Front', 'Rear'):
                        name = 'GuideBushing' + end + side
                        bushing = solids[name]
                        self.assertEqual(bodies[name], 'Carriage')
                        self.assertEqual(bushing['axis'], rail['axis'])
                        self.assertAlmostEqual(bushing['origin'][0], x)
                        self.assertAlmostEqual(bushing['origin'][2], z)
                        bores = [model.portable.numeric_shape(op['shape'], p) for op in source['operations']
                                 if op['body'] == name and op['action'] == 'cut'
                                 and op['shape']['kind'] == 'cylinder']
                        offsets = sorted(bore['origin'][0] - x for bore in bores)
                        if side == 'Left':
                            self.assertEqual(offsets, [0])
                        else:
                            self.assertEqual(len(offsets), 2)
                            self.assertGreater(offsets[1], 0)
                            self.assertAlmostEqual(offsets[0], -offsets[1])
                        for bore in bores:
                            self.assertEqual(bore['axis'], rail['axis'])
                            self.assertAlmostEqual(bore['origin'][2], z)
                            # In the relieved pair each circle covers the rail half on its side.
                            offset = abs(bore['origin'][0] - x)
                            self.assertGreater(bore['radius'], math.hypot(rail['radius'], offset))
                            self.assertLess(bore['radius'] + offset, bushing['radius'])
                        start = bushing['origin'][1]
                        stop = start + bushing['height']
                        self.assertGreaterEqual(start, rail_start)
                        self.assertLessEqual(stop + p['workStroke'], rail_end)
                        spans.append((start, stop))
                    self.assertLess(spans[0][1], spans[1][0])

    def test_installed_gear_teeth_match_the_mesh_spacing_and_phase(self):
        case, p = self.case('insulin_syringe')
        source = model.expanded(case, p)
        mesh = model.gear_mesh(case, p)
        self.assertTrue(mesh['passed'])
        self.assertGreater(mesh['continuous_clearance_lower_bound_mm'], 0)
        pitch = 360 / case['gear_teeth']
        joints = {joint['id']: joint for joint in source['joints']}
        shapes = {op['body']: op['shape'] for op in source['operations'] if op['action'] == 'create'}
        for gear, joint_name, phase in (
            ('MotorGear', 'MotorRotation', 0),
            ('LeftGear', 'LeftScrewRotation', mesh['output_phase_deg']),
            ('RightGear', 'RightScrewRotation', mesh['output_phase_deg']),
        ):
            with self.subTest(gear=gear):
                x, _, z = [model.evaluate(coord, p) for coord in joints[joint_name]['origin']]
                self.assertAlmostEqual(abs(x), 0 if gear == 'MotorGear' else mesh['centre_distance_mm'])
                self.assertEqual(shapes[gear]['plane'], 'XZ')
                outline = [(xx - x, zz - z) for xx, zz in shapes[gear]['points']]
                tip = mesh['addendum_radius_mm']
                at_tip = [math.isclose(math.hypot(xx, zz), tip, abs_tol=1e-8) for xx, zz in outline]
                # The middle of each three-point addendum arc gives its tooth phase.
                centres = [math.degrees(math.atan2(zz, xx)) for i, (xx, zz) in enumerate(outline)
                           if at_tip[i - 1] and at_tip[i] and at_tip[(i + 1) % len(at_tip)]]
                self.assertEqual(len(centres), case['gear_teeth'])
                for angle in centres:
                    self.assertAlmostEqual(math.remainder(angle - phase, pitch), 0)

        reverse_mesh = [row['joint_values']['MotorRotation'] for row in model.samples(case, p)
                        if row['id'].startswith('return_mesh_phase_')]
        self.assertTrue(all(b < a for a, b in zip(reverse_mesh, reverse_mesh[1:])))
        self.assertAlmostEqual(reverse_mesh[0] - reverse_mesh[-1], pitch)

    def test_sweep_covers_both_ends_with_native_slider_and_three_rotors(self):
        for variant in VARIANTS:
            case, p = self.case(variant)
            source = model.expanded(case, p)
            values = [sample['joint_values'] for sample in model.samples(case, p)]
            for sample in values:
                model.validate_pose(source, sample)
            model.validate_pose(source, model.pose(case, p))
            with self.subTest(variant=variant):
                self.assertIn(model.joint_values(p, 0), values)
                self.assertIn(model.joint_values(p, p['workStroke']), values)
                joint_types = {'PlungerTravel': 'slider', **dict.fromkeys(DRIVE_JOINTS, 'revolute')}
                actual = {joint['id']: joint['type'] for joint in source['joints']}
                self.assertEqual(actual, joint_types)
                slider = next(joint for joint in source['joints'] if joint['id'] == 'PlungerTravel')
                self.assertEqual(list(slider['limits_mm']), [0, p['workStroke']])
                commands = model.solidcraft_commands(case, p)
                joints = [command['params'] for command in commands if command['command'] == 'joint.create']
                self.assertEqual({joint['name']: joint['type'] for joint in joints}, joint_types)

    def test_pose_rejects_manipulated_angles_even_at_valid_plunger_travel(self):
        case, p = self.case('insulin_syringe')
        source = model.expanded(case, p)
        nominal = model.joint_values(p, p['workStroke'] / 2)
        model.validate_pose(source, nominal)
        invalid = [
            {**nominal, 'PlungerTravel': value}
            for value in (-0.1, p['workStroke'] + 0.1, float('nan'), True)
        ] + [
            {**nominal, 'LeftScrewRotation': nominal['LeftScrewRotation'] + 1},
            {**nominal, 'RightScrewRotation': -nominal['RightScrewRotation']},
            {**nominal, 'LeftScrewRotation': 0, 'RightScrewRotation': 0},
            {**nominal, 'MotorRotation': nominal['MotorRotation'] - 360},
            {name: value for name, value in nominal.items() if name != 'LeftScrewRotation'},
        ]
        for values in invalid:
            with self.subTest(values=values), self.assertRaises(ValueError):
                model.validate_pose(source, values)

    def test_tolerance_budget_distinguishes_geometric_terms_from_measured_play(self):
        for variant in VARIANTS:
            case, p = self.case(variant)
            drive = model.expanded(case, p)['interfaces']['synchronized_drive']
            budget = drive['tolerance_budget']
            pitch_radius = p['gearModule'] * case['gear_teeth'] / 2
            pitch_contribution = p['gearBacklash'] / (2 * math.pi * pitch_radius) * p['screwLead']
            with self.subTest(variant=variant):
                self.assertEqual(budget['nominal_button_free_travel_mm'], 0)
                self.assertEqual(budget['nominal_flange_free_travel_mm'], 0)
                self.assertAlmostEqual(budget['ideal_pitch_backlash_only_mm'], pitch_contribution)
                self.assertAlmostEqual(budget['ideal_pitch_backlash_only_ul'],
                                       pitch_contribution * math.pi * p['barrelInnerRadius'] ** 2)
                self.assertAlmostEqual(budget['one_tooth_assembly_index_mm'], p['screwLead'] / case['gear_teeth'])
                for category in ('measured', 'limits'):
                    self.assertEqual(budget[category], self.spec['tolerance_budget'][category])
                    self.assertTrue(budget[category])
                    self.assertTrue(all(value is None for value in budget[category].values()))
                self.assertIsNone(budget['total_axial_reversal_mm'])
                self.assertIsNone(budget['total_differential_skew_mm'])

    def test_right_nut_trim_changes_only_its_axial_setup(self):
        variant = 'iints_reservoir'
        case, p = self.case(variant)
        baseline = model.expanded(case, p)
        changed = copy.deepcopy(self.spec)
        trim = 0.125
        changed['drive']['fit']['nut_trim_right_mm'] = trim
        changed_case = model.case_spec(changed, variant)
        changed_p = model.parameters(changed_case)
        alternative = model.expanded(changed_case, changed_p)

        def origins(source, values):
            return {op['body']: [model.evaluate(coord, values) for coord in op['shape']['origin']]
                    for op in source['operations'] if op['action'] == 'create'
                    and op['body'] in ('LeadNutLeft', 'LeadNutRight', 'PlungerButton')}

        before, after = origins(baseline, p), origins(alternative, changed_p)
        self.assertEqual(after['LeadNutLeft'], before['LeadNutLeft'])
        self.assertEqual(after['PlungerButton'], before['PlungerButton'])
        self.assertEqual(after['LeadNutRight'][::2], before['LeadNutRight'][::2])
        self.assertAlmostEqual(after['LeadNutRight'][1] - before['LeadNutRight'][1], trim)
        self.assertEqual(model.joint_values(changed_p, changed_p['workStroke']),
                         model.joint_values(p, p['workStroke']))
        self.assertTrue(model.assembly_checks(alternative)['passed'])

    def test_axial_contact_pairs_cover_capture_shims_and_both_thrust_directions(self):
        expected = {
            ('FrontJaw', 'PlungerButton'), ('PlungerButton', 'PlungerPadShim'),
            ('PlungerPadShim', 'PlungerPressurePad'), ('PlungerPressurePad', 'RearJaw'),
            ('FlangeFrontStop', 'BarrelFlange'), ('BarrelFlange', 'FlangeClampShim'),
            ('FlangeClampShim', 'FlangeRearStop'),
        }
        for side in ('Left', 'Right'):
            expected.update({
                ('InnerThrustCollar'+side, 'RearScrewInnerRace'+side),
                ('RearScrewInnerRace'+side, 'OuterThrustCollar'+side),
                ('RearRailSupport'+side, 'RearScrewBearing'+side),
                ('RearScrewBearing'+side, 'RearScrewRetainer'+side),
                ('RearJaw', 'NutFrontShim'+side), ('NutFrontShim'+side, 'LeadNut'+side),
                ('LeadNut'+side, 'NutRearShim'+side), ('NutRearShim'+side, 'NutKeeper'+side),
            })
        for variant in VARIANTS:
            case, p = self.case(variant)
            source = model.expanded(case, p)
            contacts = source['interfaces']['synchronized_drive']['axial_contact_pairs']
            actual = {(pair['upstream_body'], pair['downstream_body']) for pair in contacts}
            with self.subTest(variant=variant):
                self.assertEqual(len(actual), len(contacts))
                self.assertEqual(expected - actual, set())
                self.assertTrue(model.assembly_checks(source)['passed'])

    def test_thrust_chain_check_rejects_missing_bearings_and_open_collar_contacts(self):
        case, p = self.case('iints_reservoir')
        source = model.expanded(case, p)
        self.assertTrue(model.assembly_checks(source)['passed'])
        for body in ('RearScrewBearingLeft', 'RearScrewRetainerRight'):
            broken = copy.deepcopy(source)
            broken['bodies'] = [row for row in broken['bodies'] if row['id'] != body]
            broken['operations'] = [row for row in broken['operations'] if row['body'] != body]
            with self.subTest(missing=body):
                self.assertFalse(model.assembly_checks(broken)['passed'])

        broken = copy.deepcopy(source)
        for op in broken['operations']:
            if op['body'] == 'OuterThrustCollarRight':
                y = op['shape']['origin'][1]
                op['shape']['origin'][1] = f'({y})+0.125'
        self.assertFalse(model.assembly_checks(broken)['passed'])

    def test_assembly_check_rejects_an_incorrect_screw_axis_or_gear_index(self):
        case, p = self.case('insulin_syringe')
        source = model.expanded(case, p)
        self.assertTrue(model.assembly_checks(source)['passed'])
        broken = copy.deepcopy(source)
        joint = next(row for row in broken['joints'] if row['id'] == 'RightScrewRotation')
        joint['axis'] = [0, -1, 0]
        self.assertFalse(model.assembly_checks(broken)['passed'])

        broken = copy.deepcopy(source)
        outline = next(op['shape']['points'] for op in broken['operations']
                       if op['body'] == 'RightGear' and op['action'] == 'create')
        centre_x, centre_z = p['gearSpacing'], p['axisZ']
        phase = math.pi / case['gear_teeth']
        cosine, sine = math.cos(phase), math.sin(phase)
        for point in outline:
            x, z = point[0] - centre_x, point[1] - centre_z
            point[:] = [centre_x + x * cosine - z * sine, centre_z + x * sine + z * cosine]
        self.assertFalse(model.assembly_checks(broken)['passed'])

    def test_build_loader_refuses_independent_drive_fields_and_invalid_shared_values(self):
        raw = json.loads(model.SOURCE.read_text(encoding='utf-8'))
        mutations = (
            (('drive',), 'screw_hand', 'left'),
            (('drive',), 'right_screw_hand', 'left'),
            (('drive', 'gear_train'), 'teeth_each', 25),
            (('drive', 'gear_train'), 'teeth_right', 22),
            (('drive', 'guides'), 'guide_count_right', 1),
            (('drive', 'fit'), 'physical_preload_verified', True),
            (('tolerance_budget', 'measured'), 'preload_n', 0),
            (('tolerance_budget', 'limits'), 'transfer_bias_ul', 1),
        )
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'source.json'
            path.write_text(json.dumps(raw), encoding='utf-8')
            self.assertEqual(model.load(path)['id'], raw['id'])
            for scope, name, value in mutations:
                altered = copy.deepcopy(raw)
                target = altered
                for segment in scope:
                    target = target[segment]
                target[name] = value
                path.write_text(json.dumps(altered), encoding='utf-8')
                with self.subTest(scope=scope, name=name), self.assertRaises(ValueError):
                    model.load(path)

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
        for flag in raw['qualification']:
            altered = copy.deepcopy(raw)
            altered['qualification'][flag] = True
            with self.subTest(flag=flag):
                self.assertFalse(validator.is_valid(altered))
        self.assertIs(raw['qualification']['anti_racking_under_load_verified'], False)
        altered = copy.deepcopy(raw)
        del altered['drive']['gear_train']
        self.assertFalse(validator.is_valid(altered))
        altered = copy.deepcopy(raw)
        altered['drive']['screw_hand'] = 'left'
        self.assertFalse(validator.is_valid(altered))


if __name__ == '__main__':
    unittest.main()
