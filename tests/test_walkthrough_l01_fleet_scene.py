"""Frame, mesh ownership and display-only perimeter checks without CAD artifacts."""
import base64
import gzip
import struct
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import walkthrough_l01_fleet_scene as scene


class SceneBindingTests(unittest.TestCase):
    def setUp(self):
        self.offset = scene.load_fleet_protocol()['display_offset_mm']
        layout = {'source': 'synthetic'}
        frame = [[-1, 0, 0, 13000], [0, -1, 0, 7400], [0, 0, 1, 12750], [0, 0, 0, 1]]
        self.lab = {'id': 'Lab3003', 'area': 'R3_003', 'level_id': 'OG3', 'transform': frame,
                    'layout_source': layout, 'evaluated_parameters_mm': scene.layout.room.parameters(
                        scene.layout.room.load(), {'room_width': 6420, 'right_depth': 5876,
                                                  'left_depth': 7180, 'facade_bulge': 208})}
        self.preview = {'definition': {'layout': layout}}
        self.lap = {'laboratory_id': 'Lab3003', 'room_to_world': frame}

    def test_registration_is_a_single_rigid_translation_in_room_coordinates(self):
        frame = scene._frame(self.lab, self.lap, self.preview, self.offset)
        self.assertEqual(scene.transform(frame, [600, 5550, 1060]), [12400, 2250, 13810])
        self.assertEqual(scene.transform(frame, [0, 0, 0]), [13000, 7800, 12750])
        for bad in ({'level_id': 'OG1'}, {'area': 'R3_007'}, {'layout_source': {}},
                    {'transform': scene.identity()}):
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, 'rigid'):
                scene._frame({**self.lab, **bad}, self.lap, self.preview, self.offset)
        for value in (1, -1.01):
            self.lab['transform'][0][0] = value
            with self.assertRaisesRegex(ValueError, 'rigid'):
                scene._frame(self.lab, self.lap, self.preview, self.offset)

    def test_knot_screen_rejects_the_unshifted_route_and_excessive_shift(self):
        groups = {
            'Lab3003_Fridge01_OuterDoor': {'bounds_mm': {'min': [7156, 7018, 0], 'max': [7730, 7266, 1]}},
            'Lab3003_Stool3_Seat': {'bounds_mm': {'min': [7934, 1206, 0], 'max': [8334, 1657, 1]}},
        }
        parts = {7: ([[-256, -206, 0], [256, 206, 0]], [])}
        program = {'traffic': {'trajectories': [{'points': [(0, [4800, 5750, 0]), (1, [4000, 850, 0])]}]}}
        checks = scene._display_checks(self.lab, self.offset, parts, program, groups)
        self.assertEqual(checks['vehicle_knots'], 2)
        self.assertFalse(checks['native_building_clearance_checked'])
        for shift in ([0, 0, 0], [0, -700, 0]):
            with self.assertRaisesRegex(ValueError, 'perimeter'):
                scene._display_checks(self.lab, shift, parts, program, groups)

    def test_handoff_rack_retains_neighbor_and_leaves_first_slot_for_cargo(self):
        source = scene.MeshBuilder()
        original = scene._translation([20, 50, 900])
        building = self.lab['transform']
        rebind = scene.multiply(building, scene._translation([-90, 0, 0]))
        for label in ('Rack24', 'Tube01', 'Tube02'):
            source.add('Rack_' + label, [scene.transform(rebind, p) for p in
                       ((20, 50, 900), (21, 50, 900), (20, 51, 900))], [(0, 1, 2)],
                       {'color': [.5, .5, .5], 'opacity': 1}, role='rack')
        placed = scene.MeshBuilder()
        rack = {'id': 'Handoff', 'source_instance': 'Rack', 'xyz_mm': [500, 300, 900]}
        devices = {'Rack': {'id': 'Rack', 'body_prefix': 'Rack_', 'standalone_pose': original, 'transform': rebind}}
        world = scene._frame(self.lab, self.lap, self.preview, self.offset)
        scene._additional_racks(placed, source.result(), {'Rack': source.groups}, devices,
                                {'definition': {'additional_racks': [rack]}}, world)
        self.assertEqual([g['id'] for g in placed.groups],
                         ['Lab3003_L01_Handoff_Rack24', 'Lab3003_L01_Handoff_Tube02'])
        self.assertEqual(list(placed.positions[:3]), scene.transform(world, rack['xyz_mm']))

    def test_only_link_local_preview_groups_are_instanced_for_all_three_cars_and_arms(self):
        kinds = [*range(10), *(n+j for n in (100, 120, 140) for j in range(10))]
        raw = struct.pack('<II9h', 3, len(kinds), 0, 0, 0, 100, 0, 0, 0, 8, 0)
        raw += b''.join(struct.pack('<5I', k, 3, 0, 1, 2) for k in kinds)
        parts = scene._parts(base64.b64encode(gzip.compress(raw)))
        self.assertFalse(set(range(6)) & parts.keys())
        self.assertEqual(parts[7][0][1], [25, 0, 0])
        actors = {name: {'kind': kind, 'links': list('ABCDEFG')}
                  for name, kind in zip(('ArmDNA', 'ArmC', 'ArmA'), (100, 120, 140))}
        program = {'missions': [{'id': key} for key in scene.COLORS],
                   'traffic': {'settings': {'person': {'radius_mm': 250}},
                               'person_full_envelope': {'max': [0, 0, 1800]}}}
        mesh = scene.MeshBuilder()
        bodies = scene._moving_parts(mesh, parts, {'actors': actors}, program)
        self.assertEqual(set(bodies), {g['id'] for g in mesh.groups})
        self.assertEqual(len(set(bodies.values())), 40)
        for name, first in zip(('TR01', 'TR02', 'TR03'), (7, 227, 247)):
            self.assertEqual([bodies[f'Lab3003_L01_{name}_{part}'] for part in ('Chassis', 'Cover', 'Cargo')],
                             [first, first+1, first+2])
        for malformed in (raw[:-1], raw + b'!', raw[:-4] + struct.pack('<I', 3)):
            with self.assertRaises(ValueError):
                scene._parts(base64.b64encode(gzip.compress(malformed)))
