"""Static bindings and clearance guards for the optional Lab 3.003 preview."""
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from build_station_monitor_preview import attach, bind_planned_pipetting
from export_building_walkthrough_freecad import MeshBuilder
import lab3003_pipetting_placement as placement


POSE = [[-1, 0, 0, 13288], [0, -1, 0, 7461], [0, 0, 1, 12750], [0, 0, 0, 1]]


class PipettingPlacementTests(unittest.TestCase):
    def setUp(self):
        self.spec = json.loads(placement.SOURCE.read_bytes())

    def test_setup_connector_and_room_bindings_are_pinned(self):
        setup, route = placement._source_bindings(self.spec)
        self.assertEqual(setup.name, 'pipetting-station-ps01.setup.json')
        self.assertEqual(route['host']['area'], 'R3_003')
        for field, checksum in [('robot_setup', 'source_sha256'), ('aisle_source', 'sha256')]:
            changed = copy.deepcopy(self.spec)
            changed[field][checksum] = '0' * 64
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, 'Pinned|pinned'):
                placement._source_bindings(changed)
        self.spec['laboratory_id'] = 'another'
        with self.assertRaisesRegex(ValueError, 'laboratory'):
            placement._source_bindings(self.spec)

    def test_source_forbids_shared_lane_or_removed_work_area(self):
        self.spec['manual_station']['aisle'] = self.spec['robot_station']['aisle']
        with self.assertRaisesRegex(ValueError, 'lane'):
            placement._source_bindings(self.spec)
        self.spec['manual_station']['aisle'] = 'left'
        for value in (0, -1, True, float('nan')):
            self.spec['manual_station']['bench_zone_from_aisle_mm'] = value
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, 'bench exclusion'):
                placement._source_bindings(self.spec)

    def test_docks_use_aisle_centre_and_handover_depth_with_no_scaling(self):
        layout = {'bound_lane_values_mm': {'right': 4300, 'left': 1500},
                  'local_points_xy_mm': [[4300, -300], [4300, 250]],
                  'vehicle': {'half_length_mm': 250, 'half_width_mm': 200, 'reserve_mm': 85}}
        builder = MeshBuilder()
        for station, x in [('robot_station', 4300), ('manual_station', 1500)]:
            spec = self.spec[station]
            zone = placement._zone(spec['id'], {'min': [2000, 1100], 'max': [2700, 1700]},
                                   spec['bench_zone_from_aisle_mm'], POSE)
            self.assertEqual(zone['state'], 'occupied_or_unknown')
            self.assertEqual(zone['local_polygon_mm'][0], [2000 - spec['bench_zone_from_aisle_mm'], 1100])
            dock = placement._dock(spec, [3000, 1400, 900], layout, POSE, zone, builder, 'OG3')
            self.assertEqual(dock['approach_mm'], [[13288-x, 7211, 12750], [13288-x, 6061, 12750]])
            self.assertTrue(dock['requires_clear_workplace_for_handover'])
            with self.assertRaisesRegex(ValueError, 'front connector'):
                placement._dock(spec, [3000, 250, 900], layout, POSE, zone, builder, 'OG3')
        self.assertEqual(len({row['id'] for row in builder.groups}), 6)

    def test_parked_mesh_requires_the_complete_native_equipment(self):
        surface = {'min': [0, 0, 0], 'max': [1000, 600, 900]}
        body = {'id': 'ArmBase', 'bounds_mm': {'min': [5, 5, 900], 'max': [90, 90, 950]}}
        self.assertTrue(placement._inside_worktop(body['bounds_mm'], surface))
        self.assertFalse(placement._inside_worktop({'min': [-1, 5, 900], 'max': [90, 90, 950]}, surface))
        report = {'passed': True, 'reopened_valid': True, 'parked_pose_interference': {'passed': True},
                  'bodies': {'ArmBase': {'bbox': body['bounds_mm']}, 'PlateForecast.Well': {'bbox': surface}}}
        with tempfile.TemporaryDirectory(dir=placement.ROOT) as folder:
            path = Path(folder) / 'freecad-report.json'
            path.write_text(json.dumps(report), encoding='utf-8')
            exporter = 'scripts/export_ps01_walkthrough_freecad.py'
            pins = {path.relative_to(placement.ROOT).as_posix(): placement.digest(path),
                    exporter: placement.digest(placement.ROOT / exporter)}
            native = {'source_files_sha256': pins, 'mesh': {'groups': [body]}}
            self.assertEqual(placement._parked_bounds(native), {'ArmBase': body['bounds_mm']})
            for groups in ([], [body, body], [{**body, 'bounds_mm': surface}]):
                native['mesh']['groups'] = groups
                with self.assertRaisesRegex(ValueError, 'bodies and bounds'):
                    placement._parked_bounds(native)

    def test_undated_work_binds_to_the_installed_station_instead_of_the_display_id(self):
        walls = [{'id': 'StationMonitor.' + identity, 'station_id': identity, 'routine_kind': 'pipetting'}
                 for identity in ('PS01', 'PipettingManual01')]
        bind_planned_pipetting(walls, {'current_order_id': 'Planning',
            'workflow_steps': [{'id': 'Step', 'kind': 'pipetting', 'label': 'Test', 'station_id': 'PS01'}]})
        self.assertEqual(walls[0]['planned_steps'], [{'order_id': 'Planning', 'step_id': 'Step', 'label': 'Test'}])
        self.assertNotIn('planned_steps', walls[1])

    def test_only_the_installed_robot_links_to_its_inventory_department(self):
        payload = {'laboratories': [{'id': 'Lab3003', 'room': '3.003'}], 'scenes': {'building': {}}}
        cf01, robot, manual = [{'station_id': key, 'laboratory_id': 'Lab3003'}
                               for key in ('CF01', 'PS01', 'PipettingManual01')]
        with patch('build_station_monitor_preview.compile_monitors', return_value=[cf01]), \
                patch.object(placement, 'attach', return_value=(payload, [robot, manual])), \
                patch('build_station_monitor_preview.append_display_mesh', return_value={}):
            preview = attach(payload, ps01_mesh='parked.json')
        self.assertEqual(preview['station_monitors'], [cf01, robot, manual])
        self.assertEqual(robot['inventory_department_id'], 'IEGT')
        self.assertIsNone(robot['schedule'])
        for station in (cf01, manual, *preview['pending_station_monitors']):
            self.assertNotIn('inventory_department_id', station)
