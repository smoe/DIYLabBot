"""Checks for the optional checked laboratory overlay and its viewer gates."""

import copy
import hashlib
import json
import math
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import building_fleet_lab3003 as lab
import export_building_walkthrough_freecad as native


class ColdStorageFixtureTest(unittest.TestCase):
    def fixture(self):
        identity = 'Lab3003.Fridge01.OuterDoor'
        def group(name, lo, hi):
            return {'id': name, 'bounds_mm': {'min': lo, 'max': hi}}
        def knot(time, y):
            return {'time_s': time, 'pose_mm_rad': [0, y, 0], 'velocity_mm_rad_s': [0, 0, 0],
                    'acceleration_mm_rad_s2': [0, 0, 0]}
        door = {'id': identity, 'asset': 'fridge_4c', 'initial_state': 'open', 'reference_state': 'open',
                'joint': {'type': 'revolute', 'axis': [0, 0, 1], 'origin_mm': [1000, 0, 0],
                          'limits_deg': [0, 90]}, 'states': {'closed': 0, 'open': 90},
                'moving_body_ids': ['leaf', 'handle']}
        lap = {'minimum_clearance_mm': 15, 'fixture_states': {identity: 'open'}, 'body_ids': ['truck'],
               'room_to_world': [[1,0,0,0],[0,1,0,0],[0,0,1,0],[0,0,0,1]],
               'points': [knot(0,0), knot(4,100)]}
        groups = [group('leaf', [1000,10,0], [1001,50,10]), group('handle', [1005,45,2], [1007,48,8]),
                  group('truck', [-10,-20,0], [10,20,20])]
        return {'objects': [door], 'tr01_lap': lap, 'scenes': {'building': {'groups': groups}}}

    def test_source_startup_does_not_change_native_footprint_or_original_qualification(self):
        data = self.fixture()
        before = copy.deepcopy(data)
        lab.qualify_interactive_lab_doors(data)
        door, = data['objects']
        self.assertEqual(door['initial_state'], 'closed')
        self.assertEqual(door['reference_state'], 'open')
        self.assertEqual(data['tr01_lap']['fixture_states'][door['id']], 'closed')
        self.assertEqual(before['scenes'], data['scenes'])
        evidence = data['interactive_lab_door_checks'][door['id']]
        self.assertGreater(evidence['lower_bounds_mm']['covered TR01 and cassette'], 15)
        self.assertEqual(data['tr01_lap']['minimum_clearance_mm'], 15)
        # A composing adapter checks the finished motion again.
        data['tr01_lap']['points'][-1]['pose_mm_rad'][0] = 1100
        with self.assertRaisesRegex(ValueError, 'lacks clearance'):
            lab.qualify_interactive_lab_doors(data)

    def test_room_door_swing_is_independent_of_its_open_startup_pose(self):
        data = self.fixture()
        door = data['objects'][0]
        del door['asset']
        door['mechanism'] = 'room_door'
        lab.qualify_interactive_lab_doors(data)
        self.assertIn(door['id'], data['interactive_lab_door_checks'])
        self.assertEqual(door['initial_state'], 'open')
        self.assertEqual(data['tr01_lap']['fixture_states'][door['id']], 'open')
        data['scenes']['building']['groups'][1]['bounds_mm'] = {'min': [0,1,1], 'max': [2,3,4]}
        lab.qualify_interactive_lab_doors(data)
        self.assertNotIn(door['id'], data['interactive_lab_door_checks'])

    def test_handle_sweep_can_veto_a_separated_door_leaf(self):
        data = self.fixture()
        handle = data['scenes']['building']['groups'][1]
        handle['bounds_mm'] = {'min': [0, 1, 1], 'max': [2, 3, 4]}
        with self.assertRaisesRegex(ValueError, 'lacks clearance'):
            lab.qualify_interactive_lab_doors(data)
        self.assertEqual(data['objects'][0]['initial_state'], 'open')

    def cabinet(self, path):
        data = self.fixture()
        door, = data['objects']
        del door['asset']
        door.update(id='Lab3003.IslandLeft.Door1', initial_state='closed', reference_state='closed')
        door['joint']['id'] = 'Door1'
        data['scenes']['building']['groups'][0]['role'] = 'hinged_cabinet_door'
        lap = data['tr01_lap']
        lap['fixture_states'] = {door['id']: 'closed'}
        knot = lap['points'][0]
        lap['points'] = [{**knot, 'time_s': t, 'pose_mm_rad': [x, y, 0]} for t, (x, y) in enumerate(path)]
        lap['duration_s'] = lap['points'][-1]['time_s']
        return data, door['id']

    def test_cabinet_inside_lap_but_clear_of_each_continuous_interval(self):
        data, ident = self.cabinet([(0, 0), (0, 300), (1200, 300), (0, 300), (0, 0)])
        lab.qualify_interactive_lab_doors(data)
        proof = data['interactive_lab_door_checks'][ident]
        self.assertGreater(proof['lower_bounds_mm']['covered TR01 and cassette'], 200)
        self.assertEqual(data['lab_door_blocked_intervals_s'], {})
        # A door-like joint name alone cannot authorize an unrelated mechanism.
        data['scenes']['building']['groups'][0]['role'] = 'device_lid'
        lab.qualify_interactive_lab_doors(data)
        self.assertNotIn(ident, data['interactive_lab_door_checks'])
        self.assertEqual(data['lab_door_blocked_intervals_s'], {})

    def test_cabinet_intervals_merge_only_adjacent_conflicts_and_recheck_other_motion(self):
        data, ident = self.cabinet([(0, 0), (0, 300), (1200, 300), (1200, 0), (0, 0),
                                   (1200, 0), (1200, 300), (1200, 0), (0, 0)])
        lab.qualify_interactive_lab_doors(data)
        self.assertNotIn(ident, data['interactive_lab_door_checks'])
        self.assertEqual(data['lab_door_blocked_intervals_s'], {ident: [[3, 5], [7, 8]]})
        self.assertIn('scripts/build_lab3003_tr01_walkthrough.py', data['interactive_lab_door_check_sources_sha256'])
        # Recomposition with an overlapping station must revoke the windows.
        data['scenes']['building']['groups'].append({
            'id': 'station', 'bounds_mm': {'min': [995, 0, 0], 'max': [1005, 10, 10]}})
        joint = {**data['objects'][0]['joint'], 'body_ids': ['station']}
        data['lab3003_cf01_cycle'] = {'steps': [], 'empty_rotor_body_ids': [],
                                      'joints': {'lid': joint, 'rotor': joint, 'latches': []}}
        lab.qualify_interactive_lab_doors(data)
        self.assertEqual(data['lab_door_blocked_intervals_s'], {})
        self.assertNotIn(ident, data['interactive_lab_door_checks'])

    def test_cabinet_windows_cover_between_knot_motion_and_require_a_free_interval(self):
        data, ident = self.cabinet([(0, 0)] * 4)
        lap = data['tr01_lap']
        # Identical endpoint poses hide an excursion towards the cabinet.
        lap['points'][1]['acceleration_mm_rad_s2'] = [64000, 0, 0]
        lab.qualify_interactive_lab_doors(data)
        self.assertEqual(data['lab_door_blocked_intervals_s'], {ident: [[0, 2]]})
        self.assertNotIn(ident, data['interactive_lab_door_checks'])
        lap['points'][2]['acceleration_mm_rad_s2'] = [64000, 0, 0]
        lab.qualify_interactive_lab_doors(data)
        self.assertEqual(data['lab_door_blocked_intervals_s'], {})
        self.assertNotIn(ident, data['interactive_lab_door_checks'])

    def test_only_a_returned_parked_arm_can_release_the_cabinet_for_driving(self):
        data, ident = self.cabinet([(0, 0), (0, 300), (1200, 300), (1200, 0), (0, 0)])
        lap = data['tr01_lap']
        lap['half_turn'] = {'delta_rad': math.pi}
        groups = data['scenes']['building']['groups']
        for name in ('tube1', 'tube2', 'link', 'jaw', 'Lab3003_ArmC_base'):
            groups.append({'id': name, 'bounds_mm': {'min': [0, 0, 0], 'max': [1, 1, 1]}})
        lap['body_ids'].extend(['tube1', 'tube2'])
        ids = ['tube2', 'tube1']
        home = [90, 0, 0, 0, 0, 0]
        joint = {'axis': [0, 0, 1], 'origin_mm': [0, 0, 0], 'body_ids': ['link']}
        arm = {'home_deg': home, 'reference_deg': [0]*6, 'joints': [joint]*6,
               'tool': {'reference_gap_mm': 9, 'bodies': [{'id': 'jaw'}]},
               'return_samples': [{'id': name, 'points': [{'positions_rad': list(map(math.radians, home))}],
                                   'jaw_points': [{'positions_mm': [9]}]} for name in ids]}
        end = {'time_s': 1, 'phase': 'transport_ready', 'transport_ready': True, 'arm_clear': True,
               'cover_removed': False, 'returned': ids, 'seated': []}
        data['lab3003_cf01_cycle'] = {
            'docked_start': {'fixture_states': lap['fixture_states']}, 'arm_motion_checked': True,
            'arm_motion': arm, 'steps': [end], 'duration_s': 1,
            'samples': [{'id': name, 'carrier_body_id': name} for name in ids[::-1]],
            'return_samples': [{'id': name} for name in ids]}
        whole = {'ArmC and carried tubes': (0, -50, 0, 1100, 50, 30),
                 'CF01 and supported tubes': (0, 0, 0, 10, 10, 10),
                 'covered TR01 and cassette': (-30, -30, 0, 1230, 330, 20)}
        with patch('building_fleet_lab3003_clearance.lab_envelopes', return_value=whole):
            def check(allowed):
                lab.qualify_interactive_lab_doors(data)
                self.assertNotIn(ident, data['interactive_lab_door_checks'])
                self.assertEqual(data['lab_door_blocked_intervals_s'], {ident: [[3, 4]]} if allowed else {})

            check(True)
            for record, changes in (
                    (end, {'arm_clear': False}), (end, {'returned': ids[::-1]}),
                    (end, {'cover_removed': True}), (arm, {'home_deg': []}),
                    (arm['tool'], {'reference_gap_mm': 10}), (lap, {'half_turn': None}),
                    (lap, {'body_ids': ['truck', 'tube1']})):
                with patch.dict(record, changes):
                    check(False)
            # The 90 degree home joint swings each of these bodies into the leaf.
            for name in ('link', 'jaw'):
                body = next(row for row in groups if row['id'] == name)
                with patch.dict(body, bounds_mm={'min': [0, -1001, 0], 'max': [1, -999, 1]}):
                    check(False)
            with patch.dict(groups[-1], bounds_mm={'min': [1000, 0, 0], 'max': [1001, 1, 1]}):
                check(False)


class LabOverlayTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(dir=ROOT)
        self.addCleanup(temp.cleanup)
        self.preview = Path(temp.name)
        self.source = self.preview / 'world-source.json'
        self.source.write_text('{}\n')
        name = self.source.relative_to(ROOT).as_posix()
        sha = native.digest(self.source)
        ref = {'source': name, 'source_sha256': sha}
        room = {'id': lab.LAB, 'level_id': 'OG3', 'area': 'R3_003',
                'transform': [[1, 0], [0, 1]], 'interior_polygon_mm': [[0, 0], [1, 1], [1, 0]]}
        stop = {'id': 'camera-wall', 'level_id': 'EG', 'scene': 'building'}
        fixture = {'id': 'Lab3003.fixture', 'reference_state': 'open', 'moving_body_ids': ['fixture']}
        camera = {'id': 'Lab3003.TR01.Overview', 'device_id': 'Lab3003.TR01', 'availability': 'available'}
        hall_camera = {'id': 'hall.camera', 'device_id': 'hall', 'mount_body_id': 'hall'}
        self.base = {'source_files_sha256': {name: sha}, 'scene_sources': {'building': ref},
                     'equipment_source': ref, 'laboratories': [room],
                     'scenes': {'building': self.scene('hall', 'fixture', 'stock')},
                     'objects': [fixture], 'robots': [], 'isolation': {'body_ids': ['hall', 'fixture', 'stock']},
                     'stops': [stop], 'hidden_body_ids': {'building': ['hall', 'stock'], 'other': ['marker']},
                     'camera_wall': {'cameras': [camera, hall_camera],
                                     'default_assignments': [camera['id'], hall_camera['id'], None]}}
        self.donor = copy.deepcopy(self.base)
        self.donor['scenes']['building'] = self.scene('hall', 'fixture', 'cover', 'tube1', 'tube2')
        self.donor['isolation']['body_ids'] = ['fixture', 'cover', 'tube1', 'tube2']
        self.donor['hidden_body_ids'] = {'building': ['tube1']}
        self.donor['camera_wall']['cameras'][0].update(id='Lab3003.TR01.Awareness', mount_body_id='cover')
        self.donor['stops'] += [{**stop, 'id': ident, 'level_id': 'OG3'} for ident in ('lap', 'cycle')]
        self.donor['tr01_lap'] = {'stop_id': 'lap', 'duration_s': 2, 'half_turn': {'delta_rad': 3.14},
                                 'cover_body_id': 'cover', 'body_ids': ['cover', 'tube1', 'tube2'],
                                 'route_certificate_sha256': 'c'*64,
                                 'laboratory_id': lab.LAB, 'level_id': 'OG3', 'scene': 'building',
                                 'fixture_states': {fixture['id']: 'open'}}
        self.donor['lab3003_cf01_cycle'] = {
            'stop_id': 'cycle', 'cover_body_id': 'cover', 'scene': 'building',
            'synthetic': True, 'hardware_qualified': False, 'arm_motion_checked': True,
            'arm_motion': {'program_sha256': 'a'*64, 'collision_report_sha256': 'b'*64},
            'docked_start': {'level_id': 'OG3', 'fixture_states': {fixture['id']: 'open'}},
            'samples': [{'id': ident, 'carrier_body_id': ident} for ident in ('tube1', 'tube2')],
            'return_samples': [{'id': ident} for ident in ('tube2', 'tube1')]}
        self.check = {'renderer': 'webgl2', 'console_errors': [], 'lap': {'pivot_s': 1, 'docked_s': 2},
                      'returned': [{'id': ident, 'native_body_id': ident} for ident in ('tube2', 'tube1')]}

    @staticmethod
    def scene(*ids):
        builder = native.MeshBuilder()
        for ident in ids:
            builder.add(ident, [(0, 0, 0), (1, 0, 0), (0, 1, 0)], [(0, 1, 2)],
                        {'color': [0.5, 0.5, 0.5], 'opacity': 1.0},
                        level_id='EG' if ident == 'hall' else 'OG3', role='fixture')
            if ident != 'hall':
                builder.groups[-1]['laboratory_id'] = lab.LAB
        return builder.result()

    def record_preview(self, **changes):
        html = '<script id="walkthrough-data" type="application/json">' + json.dumps(self.donor) + '</script>'
        (self.preview / 'index.html').write_text(html)
        sha = hashlib.sha256(html.encode()).hexdigest()
        build = {'passed': True, 'html_sha256': sha, 'arm_program_sha256': 'a'*64,
                 'collision_report_sha256': 'b'*64, 'tr01_return_lap_report_sha256': 'c'*64, **changes}
        (self.preview / 'preview-report.json').write_text(json.dumps(build))
        (self.preview / 'transfer-browser-check.json').write_text(
            json.dumps({'passed': True, 'html_sha256': sha, **self.check}))

    def test_overlay_replaces_only_lab_and_preserves_camera_assignments(self):
        self.record_preview()
        before = copy.deepcopy(self.base)
        result = lab.attach(self.base, self.preview)
        self.assertEqual(self.base, before)
        self.assertEqual(set(lab.by_id(result['scenes']['building']['groups'])),
                         {'hall', 'fixture', 'cover', 'tube1', 'tube2'})
        self.assertEqual(result['hidden_body_ids'], {'building': ['hall', 'tube1'], 'other': ['marker']})
        self.assertEqual(result['camera_wall']['default_assignments'],
                         ['Lab3003.TR01.Awareness', 'hall.camera', None])
        self.assertEqual([stop['id'] for stop in result['stops']], ['camera-wall', 'lap', 'cycle'])
        self.assertEqual(len(result['source_files_sha256']), 4)
        native.verify_pins(result['source_files_sha256'])

    def test_rejects_stale_shared_source_and_conflicting_frame(self):
        self.record_preview()
        self.source.write_text('changed')
        with self.assertRaisesRegex(ValueError, 'Changed or missing checked input'):
            lab.attach(self.base, self.preview)
        self.source.write_text('{}\n')
        self.donor['laboratories'][0]['area'] = 'different'
        self.record_preview()
        with self.assertRaisesRegex(ValueError, 'exact 3.003 room frame'):
            lab.attach(self.base, self.preview)

    def test_rejects_wrong_browser_return_and_route_receipt(self):
        self.check['returned'].reverse()
        self.record_preview()
        with self.assertRaisesRegex(ValueError, 'verified synthetic full transfer'):
            lab.attach(self.base, self.preview)
        self.check['returned'].reverse()
        self.record_preview(tr01_return_lap_report_sha256='d'*64)
        with self.assertRaisesRegex(ValueError, 'verified synthetic full transfer'):
            lab.attach(self.base, self.preview)
        self.record_preview()
        (self.preview / 'index.html').write_text('different')
        with self.assertRaisesRegex(ValueError, 'match its build and WebGL checks'):
            lab.attach(self.base, self.preview)

    @unittest.skipUnless(shutil.which('node'), 'Node.js is required for the viewer hook')
    def test_viewer_waits_for_ready_geometry_and_for_worker_receipt(self):
        template = (ROOT / 'scripts/building_walkthrough_viewer.html').read_text()
        viewer = lab.viewer(template)
        snippet = viewer[viewer.index('    const labTransport='):viewer.index('    const createCF01=')]
        result = subprocess.run(['node', '-'], input="""const assert = require('node:assert/strict');
const root={dataset:{}}, announcement={}, processThenLap=true, lapConfig={level_id:'OG3'};
const requestRender=()=>{};
let resolve, emissions=[], geometry=false, fixtures=true, ready=false;
const lap={arrived:false}, transportReady=()=>ready;
const progressiveGeometry={levelReady:level=>level==='OG3'&&geometry};
const window={__buildingFleet:{connected:false,frozen:false,time_s:0}};
const checkLapFixtures=()=>fixtures;
const cf01={start:(now,docked)=>{assert.equal(docked,true);emissions.push(now);return true;}};
const worker={state:{status:'ready',paused:false,lab3003_reserved:true,
                    lab3003_reservation_id:'reservation',session_id:'session'},
              reportLab3003Docked:id=>{emissions.push(id);return new Promise(r=>resolve=r);}};
globalThis.__bf01EarlyTransport={transport:worker};
""" + snippet + """
(async()=>{
  assert.equal(startReservedLab(1),false);
  Object.assign(window.__buildingFleet,{connected:true,time_s:2});
  assert.equal(startReservedLab(2),false);
  geometry=true;fixtures=false;
  assert.equal(startReservedLab(3),false);
  fixtures=true;worker.state.lab3003_reserved=false;
  assert.equal(startReservedLab(4),false);
  worker.state.lab3003_reserved=true;
  assert.equal(startReservedLab(5),true);
  confirmLabDock();assert.equal(root.dataset.lab3003Release,'reserved');
  lap.arrived=true;confirmLabDock();assert.equal(root.dataset.lab3003Release,'reserved');
  ready=true;confirmLabDock();confirmLabDock();
  assert.equal(root.dataset.lab3003Release,'pending');
  assert.deepEqual(emissions,[5,'reservation']);
  resolve({status:'confirmed',session_id:'session',reservation_id:'reservation',lab3003_reserved:false});
  await new Promise(setImmediate);
  assert.equal(root.dataset.lab3003Release,'confirmed');
})().catch(error=>{console.error(error);process.exitCode=1;});
""", text=True, capture_output=True, check=False)
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == '__main__':
    unittest.main()
