"""Independent analytic cases for the TB01 mass/ground-wrench screening."""
import math
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import check_servo_tip_box_stability as stability


def point(center,component='Base',interval=None):
    return {'id':'test','component':component,'center_mm':center,
            'central_inertia_per_mass_mm2':[[0.0]*3 for _ in range(3)],
            'mass_g':interval or {'nominal':1000,'min':1000,'max':1000}}


class StabilityTests(unittest.TestCase):
    def setUp(self):
        self.p={'length':100,'width':80,'hingeY':0,'hingeZ':0}
        self.spec={'gravity_m_s2':10}

    def test_static_point_matches_weight_times_lever_arm(self):
        result=stability.evaluate([point([50,40,20])],self.p,self.spec,0)
        self.assertEqual(result['nominal_cop_mm'],[50,40])
        for edge,value in zip(stability.EDGES,(.4,.4,.5,.5)):
            self.assertAlmostEqual(result['worst_edge_moment_nm'][edge],value)
        self.assertEqual(result['conservative_edge_margin_mm'],dict(zip(stability.EDGES,(40,40,50,50))))

    def test_worst_mass_intervals_use_light_stabilizer_and_heavy_overhang(self):
        rows=[point([50,20,20],interval={'nominal':1500,'min':1000,'max':2000}),
              point([50,90,20],interval={'nominal':1500,'min':1000,'max':2000})]
        result=stability.evaluate(rows,self.p,self.spec,0)
        self.assertAlmostEqual(result['worst_edge_moment_nm']['rear'],1*10*.06-2*10*.01)
        self.assertAlmostEqual(result['conservative_edge_margin_mm']['rear'],10)

    def test_rotating_mass_includes_acceleration_and_central_inertia(self):
        body=point([0,50,0],'Lid');body['central_inertia_per_mass_mm2'][0][0]=100
        wrench,center=stability.unit_wrench(body,self.p,0,0,2,10)
        self.assertEqual(center,[0,.05,0])
        self.assertAlmostEqual(wrench[0],9.9)
        self.assertAlmostEqual(wrench[1],.05*9.9-.0001*2)

    def test_centroid_acceleration_agrees_with_independent_finite_differences(self):
        body=point([5,40,15],'Lid');q=.8;v=.4;a=.3;h=1e-4
        def position(t):
            angle=q+v*t+a*t*t/2
            return [.005,.04*math.cos(angle)+.015*math.sin(angle),-.04*math.sin(angle)+.015*math.cos(angle)]
        acceleration=[(position(h)[i]-2*position(0)[i]+position(-h)[i])/h**2 for i in range(3)]
        wrench,center=stability.unit_wrench(body,self.p,q,v,a,10)
        self.assertAlmostEqual(wrench[0],10+acceleration[2],places=7)
        self.assertAlmostEqual(wrench[1],center[1]*(10+acceleration[2])-center[2]*acceleration[1],places=7)

    def test_overhanging_load_reports_negative_margin(self):
        result=stability.evaluate([point([-10,40,20])],self.p,self.spec,0)
        self.assertLess(result['conservative_edge_margin_mm']['left'],0)

    def test_lost_normal_support_cannot_report_a_positive_margin(self):
        result=stability.evaluate([point([0,50,0],'Lid')],self.p,self.spec,0,0,300)
        self.assertLess(result['minimum_normal_n'],0)
        self.assertTrue(all(v is None for v in result['conservative_edge_margin_mm'].values()))

    def test_zero_ground_reaction_has_no_center_of_pressure(self):
        result = stability.evaluate([point([0,50,0], 'Lid')], self.p, self.spec, 0, 0, 200)
        self.assertIsNone(result['nominal_cop_mm'])
        self.assertTrue(all(v is None for v in result['conservative_edge_margin_mm'].values()))

    def test_mass_cases_match_exactly_the_passed_cross_cad_artifacts(self):
        case = {'id': 'tip_10_ul', 'native_cad': 'a.FCStd', 'native_sha256': 'x'}
        data = {'format': 'solidcraftbot.tb01-mass-properties/1', 'cases': [case]}
        built = {'id': case['id'], 'passed': True, 'files': {'freecad': 'a.FCStd'},
                 'artifact_sha256': {'freecad': 'x'}}
        report = {'format': 'solidcraftbot.servo-tip-box-build/1', 'passed': True,
                  'cross_cad_checked': True, 'cases': [built]}
        stability.validate_mass_cases(data, report)
        for cases in ([], [case, case], [{**case, 'id': 'tip_200_ul'}],
                      [{**case, 'native_sha256': 'y'}], [{**case, 'native_cad': 'b.FCStd'}]):
            with self.assertRaises(ValueError):
                stability.validate_mass_cases({**data, 'cases': cases}, report)
        for changes in ({'cross_cad_checked': False}, {'cases': [built, built]}, {'cases': []}):
            with self.assertRaises(ValueError):
                stability.validate_mass_cases(data, {**report, **changes})

    def test_mass_properties_cannot_duplicate_or_reassign_lid_bodies(self):
        lid = {'id': 'LidPlate', 'component': 'Lid', 'volume_mm3': 1}
        source = {'bodies': [lid]}
        stability.validate_mass_bodies([lid], source)
        for rows in ([], [lid, lid], [{**lid, 'component': 'Base'}], [{**lid, 'volume_mm3': 0}]):
            with self.assertRaises(ValueError):
                stability.validate_mass_bodies(rows, source)

    def test_profile_requires_empty_unqualified_native_mass_rules(self):
        spec=stability.load()
        import json
        from jsonschema import Draft202012Validator
        schema=json.loads(stability.SCHEMA.read_text());Draft202012Validator.check_schema(schema)
        Draft202012Validator(schema).validate(spec)
        self.assertEqual(spec['tip_load'],'empty');self.assertFalse(any(spec['qualification'].values()))
        import servo_tip_box as box
        for variant in box.load()['variants']:
            source=box.case_spec(box.load(),variant);p=box.parameters(source);p['variant']=variant
            bodies=box.expanded(source,p)['bodies']
            self.assertEqual({b['id']for b in bodies},set(spec['body_materials'])|set(spec['body_mass_g']))


if __name__=='__main__':unittest.main()
