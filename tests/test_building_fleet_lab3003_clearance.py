"""Continuous model-space checks for the Lab 3.003 cross-motion auditor."""

import gzip
import hashlib
import io
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'scripts'))
import building_fleet_lab3003_clearance as audit


def knot(time, x=10., velocity=0., acceleration=0.):
    return {'time_s':time, audit.PLANAR[0]:[x,0.,0.],
            audit.PLANAR[1]:[velocity,0.,0.], audit.PLANAR[2]:[acceleration,0.,0.]}


def episode(start, end, attached=False):
    return {'start_s':start, 'end_s':end, 'level_id':'EG', 'attached_cabin':attached,
            'points':[knot(start),knot(end)]}


class GeometryTest(unittest.TestCase):
    def test_bounds_between_knots_even_when_endpoints_are_clear(self):
        envelope = (-2.,-2.,-2.,2.,2.,2.)
        vehicle = (-.1,-.1,0.,.1,.1,1.)
        controls = audit.pva_control(knot(0, velocity=-60),knot(1, velocity=60),audit.PLANAR,3)
        self.assertGreater(audit.lower_distance(audit.fleet_box([controls[0]],0,0,vehicle),envelope), 0)
        self.assertGreater(audit.lower_distance(audit.fleet_box([controls[-1]],0,0,vehicle),envelope), 0)
        self.assertEqual(audit.lower_distance(audit.fleet_box(controls,0,0,vehicle),envelope), 0)

    def test_lift_interior_height_extrema(self):
        data = {'levels':[{'id':'EG','z_mm':0.}],
                'lift_initial_state':{'z_mm':0.},
                'lift_schedule':[
                    {'kind':'travel','start_s':1.,'end_s':2.,'from_z_mm':0.,'to_z_mm':4250.},
                    {'kind':'travel','start_s':3.,'end_s':4.,'from_z_mm':4250.,'to_z_mm':0.}],
                'trajectories':[{'vehicle_id':'BF01','episodes':[episode(0.,5.,True)]}]}
        part, = audit.vehicle_intervals(data,0,5,{'EG':0.},['BF01'])
        self.assertEqual(part[-2:], (0.,4250.))
        data['lift_schedule'][1]['start_s'] = 1.5
        with self.assertRaisesRegex(ValueError,'nonoverlapping lift travel'):
            list(audit.vehicle_intervals(data,0,5,{'EG':0.},['BF01']))

    def test_rejects_discontinuous_vehicle_coverage(self):
        data = {'levels':[{'id':'EG','z_mm':0.}],
                'trajectories':[{'vehicle_id':'BF01','episodes':[episode(0.,.8),episode(.9,1.)]}]}
        with self.assertRaisesRegex(ValueError,'Uncovered/overlapping'):
            list(audit.vehicle_intervals(data,0,1,{'EG':0.},['BF01']))


class TraceTest(unittest.TestCase):
    def fixture(self, first_window=0.):
        ids = ['BF01']
        state = {'session_id':'fixture-session','lab3003_reservation_id':'fixture-reservation',
                 'lab3003_reserved':True,'status':'ready','execution_host':'browser_wasm_worker',
                 'recording_fallback':False,'model_time_s':0.,
                 'source_files_sha256':{},'executed_window':None,
                 'states':[{'id':'BF01','level_id':'EG','pose_xyz_mm':[10.,0.,0.]}]}
        phase = {'levels':[{'id':'EG','z_mm':0.}], 'start_s':first_window, 'end_s':1.,
                 'trajectories':[{'vehicle_id':'BF01','episodes':[episode(first_window,1.)]}]}
        rows = [
            {'type':'header','format':'solidcraftbot.building-fleet-lab3003-motion-trace/1',
             'vehicle_count':len(ids),'qualification':{}},
            {'type':'worker_state','sequence':1,'wall_s':0.,'state':state},
            {'type':'worker_state','sequence':2,'wall_s':1.,
             'state':{**state,'model_time_s':1.,'executed_window':phase}},
            {'type':'worker_command','sequence':3,'wall_s':1.1,'command':{
                'id':12,'command':{'action':'lab3003_docked','reservation_id':'fixture-reservation'}}},
            {'type':'worker_state','sequence':4,'wall_s':1.2,
             'state':{**state,'model_time_s':1.,'lab3003_reserved':False,'executed_window':phase}},
            {'type':'worker_ack','sequence':5,'wall_s':1.3,'ack':{
                'action':'lab3003_docked','id':12,'reservation_id':'fixture-reservation',
                'session_id':'fixture-session','lab3003_reserved':False}},
            {'type':'presentation','sequence':6,'wall_s':1.4,'release':'confirmed',
             'drawn':1,'display_s':1.,'states':state['states']},
            {'type':'end','sequence':6,'passed':True,'worker_model_s':1.,'errors':[]},
        ]
        browser = {'end':rows[-2],'release_command':rows[3],'release_ack':rows[5],
                   'arm_overlap':True,'lap_overlap':True,'pivot':True,'worker_observations':3,
                   'worker_model_s':1.}
        return rows,browser

    def verify(self,rows,browser):
        observed = []
        stream = io.StringIO(''.join(json.dumps(row)+'\n' for row in rows))
        evidence = audit.trace_intervals(stream,browser,{},{},{},{'EG':0.},['BF01'],
                                         lambda *args: observed.append(args))
        return evidence,observed

    def test_exact_interval_and_session_release(self):
        report,observed = self.verify(*self.fixture())
        self.assertEqual(report['fleet_model_time_s'],[0.,1.])
        self.assertEqual(sum(row[-1]=='executed PVA' for row in observed),1)

    def test_real_missing_interval_disallows_a_pass(self):
        with self.assertRaisesRegex(ValueError,'PVA omitted'):
            self.verify(*self.fixture(.1))

    def test_wait_cannot_replace_a_matched_release(self):
        rows,browser = self.fixture()
        rows[5]['ack']['id'] = 13
        with self.assertRaisesRegex(ValueError,'complete released session'):
            self.verify(rows,browser)


class ArchivedEvidenceTest(unittest.TestCase):
    def test_published_run_preserves_exact_receipts_and_trace(self):
        archive = ROOT / 'docs/evidence/fleet-lab3003-f966bab'
        build_bytes = (archive / 'browser-build-report.json').read_bytes()
        manifest_bytes = (archive / 'runtime-manifest.json').read_bytes()
        webgl_bytes = (archive / 'live-webgl-report.json').read_bytes()
        trace = gzip.decompress((archive / 'live-motion-trace.jsonl.gz').read_bytes())
        build = json.loads(build_bytes)
        manifest = json.loads(manifest_bytes)
        webgl = json.loads(webgl_bytes)
        clearance = json.loads((archive / 'dynamic-clearance.json').read_bytes())
        lines = trace.splitlines()
        header, end = json.loads(lines[0]), json.loads(lines[-1])
        self.assertTrue(webgl['passed'] and clearance['passed'] and end['passed'])
        self.assertEqual(end['errors'], [])
        for field, data in (('build_report_sha256', build_bytes),
                            ('runtime_manifest_sha256', manifest_bytes)):
            expected = hashlib.sha256(data).hexdigest()
            self.assertEqual(webgl['inputs'][field], expected)
            self.assertEqual(clearance['inputs'][field], expected)
            self.assertEqual(header[field], expected)
        self.assertEqual(build['files']['index.html']['sha256'], webgl['inputs']['html_sha256'])
        self.assertEqual(build['runtime_manifest']['sha256'], webgl['inputs']['runtime_manifest_sha256'])
        self.assertEqual(clearance['inputs']['browser_report_sha256'], hashlib.sha256(webgl_bytes).hexdigest())
        self.assertEqual(clearance['inputs']['motion_trace_sha256'], webgl['trace_sha256'])
        self.assertEqual(webgl['trace_sha256'], hashlib.sha256(trace).hexdigest())
        self.assertEqual(header['qualification'], clearance['qualification'])
        self.assertEqual(manifest['qualification'], clearance['qualification'])
        self.assertTrue(clearance['qualification']['simulation_only'])
        self.assertFalse(clearance['qualification']['hardware_or_real_safety_qualified'])
        self.assertFalse(clearance['qualification']['full_mission_coverage_verified'])
        self.assertEqual(set(map(tuple, clearance['coverage']['occupied_levels'].values())), {('EG',)})


if __name__ == '__main__':
    unittest.main()
