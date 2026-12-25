"""TB01 motion bounds, source coupling, browser FK and controller regressions."""
import json
import math
from pathlib import Path
import subprocess
import sys
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
import servo_tip_box as box
import servo_tip_box_simulation as sim


class SimulationTests(unittest.TestCase):
    def test_motion_uses_common_extrema_and_declared_units(self):
        compiled=sim.compile();caps=compiled['profile']['motion']
        for field,key in zip(sim.motion.FIELDS[1:],('velocity_deg_s','acceleration_deg_s2','jerk_deg_s3')):
            self.assertLessEqual(math.degrees(compiled['motion_bounds_rad'][field]['max_abs'][0]),caps[key]*(1+1e-9))
        self.assertLess(compiled['motion_duration_s'],1)
        curve=sim.motion.Curve(compiled['motion_points'])
        for t in (0,compiled['motion_duration_s']):
            result=curve.evaluate(t)
            self.assertAlmostEqual(result['velocities_rad_s'][0],0)
            self.assertAlmostEqual(result['accelerations_rad_s2'][0],0)

    def test_browser_joint_frames_match_the_common_definition(self):
        compiled=sim.compile();script="const v=require('./scripts/servo_tip_box_simulation_view.js');const fs=require('fs');const d=JSON.parse(fs.readFileSync(0,'utf8'));console.log(JSON.stringify(Object.fromEntries(Object.entries(d.poses).map(([name,p])=>[name,v.matrices(d.joints,p)]))));"
        result=json.loads(subprocess.check_output(['node','-e',script],input=json.dumps(compiled),text=True,cwd=ROOT))
        s=box.case_spec(box.load(),compiled['profile']['variant']);p=box.parameters(s);src=box.expanded(s,p)
        for name,values in compiled['poses'].items():
            for component in src['components']:
                ident=component['id'];expected=box.matrix(src,ident,p,values)
                actual=result[name][ident]
                for row in range(4):
                    for col in range(4):self.assertAlmostEqual(actual[col*4+row],expected[row][col],places=9)

    def test_zero_time_and_false_qualification_are_rejected(self):
        spec=sim.load();spec['controller']['tick_s']=0
        import tempfile
        with tempfile.TemporaryDirectory()as d:
            path=Path(d)/'profile.json';path.write_text(json.dumps(spec))
            with self.assertRaises(ValueError):sim.load(path)
            spec=sim.load();spec['qualification']['arduino_firmware']=True;path.write_text(json.dumps(spec))
            with self.assertRaises(ValueError):sim.load(path)

    def test_browser_controller(self):
        result=subprocess.run(['node','--test','tests/servo_tip_box_simulation.test.cjs'],cwd=ROOT,text=True,capture_output=True)
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)

    def test_profile_matches_schema(self):
        from jsonschema import Draft202012Validator
        schema=json.loads(sim.SCHEMA.read_text())
        Draft202012Validator.check_schema(schema)
        Draft202012Validator(schema).validate(sim.load())

    def test_feedback_endpoint_bands_cannot_overlap_or_miss_quantized_positions(self):
        for tolerance in (.001,100):
            spec=sim.load();spec['controller']['sensor_tolerance_deg']=tolerance
            with self.assertRaises(ValueError):sim.compile(spec)


if __name__=='__main__':unittest.main()
