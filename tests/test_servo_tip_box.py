"""TB01 reference bindings, removable-drive interlocks and mixed-joint geometry."""
import copy
import json
import math
from pathlib import Path
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
import robot_spec
import servo_tip_box as box
import tip_supply_model as tips


class ServoTipBoxTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.spec=box.load()

    def case(self,variant='tip_200_ul',**overrides):
        spec=box.case_spec(self.spec,variant,overrides)
        return spec,box.parameters(spec)

    def test_reference_grid_and_tip_dependent_heights(self):
        heights=[]
        reference=tips.load()
        for variant in self.spec['variants']:
            spec,p=self.case(variant)
            slots=box.slot_frames(spec,p)
            self.assertEqual([s['id']for s in slots],tips.slot_ids(reference,variant))
            self.assertEqual(len(slots),96)
            self.assertEqual([p['length'],p['width']],[120,84])
            self.assertAlmostEqual(p['seatZ']-p['tipLength']-p['base'],5)
            for slot in slots:
                row,col=ord(slot['id'][0])-65,int(slot['id'][1:])-1
                self.assertEqual(slot['mouth_mm'],[p['wall']+p['edgeMargin']+9*col,p['wall']+p['edgeMargin']+9*row,p['seatZ']])
            heights.append(p['height'])
        self.assertEqual(heights,[48,66.7,84.7])
        self.assertTrue(all(v is None for k,v in reference['geometry']['box'].items()if k.endswith('_mm')))

    def test_dimensional_variant_updates_hinge_and_lid(self):
        spec,p=self.case(edgeMargin=10,wall=3)
        self.assertEqual([p['length'],p['width']],[125,89])
        self.assertEqual(box.interfaces(spec,p)['hinge_origin_mm'],[0,p['width']+4.5,p['height']-1])
        self.assertEqual(box.expanded(spec,p)['joints'][0]['origin'],[0,'hingeY','hingeZ'])
        with self.assertRaises(ValueError):self.case(tipLength=25)
        with self.assertRaises(ValueError):self.case(length=120)
        with self.assertRaises(ValueError):self.case(edgeMargin=6)

    def test_drive_commands_require_docked_retained_module(self):
        spec,p=self.case()
        closed=box.pose(spec,p,'closed')
        self.assertEqual(box.command_plan(spec,p,closed,'open'),[box.pose(spec,p,'open')])
        for name in ('released','detached','cleaning_access'):
            with self.subTest(name=name),self.assertRaises(ValueError):
                box.command_plan(spec,p,box.pose(spec,p,name),'open')
        with self.assertRaises(ValueError):box.command_plan(spec,p,closed,'invented')

    def test_removal_sequence_closes_releases_and_separates(self):
        spec,p=self.case()
        expected=[box.pose(spec,p,'released'),box.pose(spec,p,'detached')]
        self.assertEqual(box.command_plan(spec,p,box.pose(spec,p,'closed'),'remove'),expected)
        with self.assertRaises(ValueError):box.command_plan(spec,p,box.pose(spec,p,'open'),'remove')
        self.assertEqual(box.command_plan(spec,p,expected[-1],'attach'),[expected[0],box.pose(spec,p,'closed')])
        for values in ({**expected[-1],'ReleaseScrew':0},
                       {**expected[0],'CassetteSlide':2,'LidHinge':20,'ServoOutput':20},
                       {**box.pose(spec,p,'closed'),'ServoOutput':20}):
            with self.subTest(values=values),self.assertRaises(ValueError):
                box.validate_pose(box.expanded(spec,p),values)

    def test_entire_electronics_assembly_translates_together(self):
        spec,p=self.case()
        src=box.expanded(spec,p)
        before=box.pose(spec,p,'released');after=box.pose(spec,p,'detached')
        for component in spec['removal']['removed_components']:
            moved=box.pose_change_point(src,component,[0,p['hingeY'],p['hingeZ']],p,before,after)
            self.assertEqual(moved,[-p['detachTravel'],p['hingeY'],p['hingeZ']])
        for component in spec['removal']['remaining_components']:
            self.assertEqual(box.matrix(src,component,p,before),box.matrix(src,component,p,after))
        component={b['id']:b['component']for b in src['bodies']}
        for name in ('ServoEnvelope','DriveKey','CableAndPlug','CaptiveScrew'):
            self.assertIn(component[name],spec['removal']['removed_components'])

    def test_quick_release_keeps_wiring_and_magnet_on_the_removed_module(self):
        spec,p=self.case();src=box.expanded(spec,p)
        self.assertEqual(p['releaseTravel'],4)
        self.assertEqual(spec['removal']['electrical_connections_to_box'],0)
        self.assertFalse(spec['removal']['requires_tools'])
        self.assertFalse(spec['removal']['requires_thread_rotation'])
        self.assertNotIn('isolate_power_and_unplug',spec['removal']['sequence'])
        bodies={b['id']:b for b in src['bodies']}
        self.assertEqual(bodies['RetainerMagnet']['component'],'Cassette')
        self.assertEqual(bodies['CaptiveScrew']['role'],'captive_thumb_pull_pin')
        self.assertEqual(box.interfaces(spec,p)['retention']['withdrawn_pin_to_rail_clearance_mm'],1.5)
        self.assertIsNone(spec['reuse']['qualified_cycle_count'])
        self.assertIsNone(spec['retention']['magnet_holding_force_n'])

    def test_open_lid_moves_behind_the_last_tip_row(self):
        spec,p=self.case()
        src=box.expanded(spec,p);opened=box.pose(spec,p,'open')
        for x,y,z in ([0,0,p['height']+p['lidGap']], [p['length'],p['width']-1,p['height']+p['lidGap']]):
            point=robot_spec.transform(box.matrix(src,'Lid',p,opened),[x,y,z])
            self.assertGreater(point[1],p['width'])
        for sample in box.samples(spec,p):box.validate_pose(src,sample['joint_values'])

    def test_schema_and_qualification(self):
        from jsonschema import Draft202012Validator
        schema=json.loads(box.SCHEMA.read_text())
        Draft202012Validator(schema).validate(self.spec)
        altered=copy.deepcopy(self.spec);altered['materials']['sterilization_qualified']=True
        self.assertTrue(list(Draft202012Validator(schema).iter_errors(altered)))
        self.assertFalse(any(self.spec['qualification'].values()))
        self.assertIsNone(self.spec['servo_reference']['continuous_torque_nm'])
        altered=copy.deepcopy(self.spec);del altered['removal']['coupling_clear_after_mm']
        self.assertTrue(list(Draft202012Validator(schema).iter_errors(altered)))

    def test_leading_source_cannot_shadow_referenced_tip_dimensions(self):
        altered=copy.deepcopy(self.spec)
        altered['parameters']['tipLength']={'expression':1,'unit':'mm','range':[1,1],'description':'Invalid shadow'}
        with tempfile.TemporaryDirectory()as directory:
            path=Path(directory)/'invalid-box.json';path.write_text(json.dumps(altered))
            with self.assertRaisesRegex(ValueError,'cannot redefine referenced'):
                box.load(path)


if __name__=='__main__':unittest.main()
