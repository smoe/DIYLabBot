"""Independent native TB01 bodies, finite movement checks and access probes."""
import argparse
import json
import math
from pathlib import Path
import sys

import FreeCAD as App
import Part
import build_tube_carrier_freecad as native
import servo_tip_box as model
from build_extraction_kit_station import measurements, compare


def separation(a,b):
    """Prove separation cheaply from native bounds, with an exact fallback."""
    aa,bb=a.BoundBox,b.BoundBox
    gaps=[max(0,getattr(aa,axis+'Min')-getattr(bb,axis+'Max'),
                getattr(bb,axis+'Min')-getattr(aa,axis+'Max'))for axis in 'XYZ']
    lower_bound=math.sqrt(sum(g*g for g in gaps))
    if lower_bound>5:
        return {'proven_distance_mm':lower_bound,'method':'native_aabb_lower_bound'}
    return {'proven_distance_mm':a.distToShape(b)[0],'method':'native_exact_distance'}


def measured(doc,validity):
    """Reuse validity only for the identical local BRep under rigid placement."""
    result=[]
    for obj in native.objects(doc):
        local=obj.Shape;previous=validity.get(obj.SourceBody)
        if previous is None or not local.isEqual(previous['shape']):
            previous={'shape':local,'valid':local.isValid()}
            validity[obj.SourceBody]=previous
        shape=native.motion.world_shape(obj);bb=shape.BoundBox;volume=shape.Volume
        if volume<=0:raise AssertionError('Empty native body: '+obj.SourceBody)
        com=[sum(s.CenterOfMass[i]*s.Volume for s in shape.Solids)/volume for i in range(3)]
        result.append({'body':obj.SourceBody,'component':obj.RigidLink,'valid':previous['valid'],
            'solid_count':len(shape.Solids),'volume_mm3':volume,'world_center_of_mass_mm':com,
            'bbox':{'min':[bb.XMin,bb.YMin,bb.ZMin],'max':[bb.XMax,bb.YMax,bb.ZMax]}})
    return result


def build(variant,output,report,step=None):
    spec=model.case_spec(model.load(),variant)
    p=model.parameters(spec);source=model.expanded(spec,p)
    native.model=model
    doc=native.build(spec,p,Path(output))
    print('Native bodies built: '+variant,flush=True)
    validity={}
    baseline=measured(doc,validity)
    measurements({'geometry':baseline},source,backend='freecad')
    before=model.pose(spec,p)
    baseline_by_id={row['body']:row for row in baseline}
    samples=[];named={};cache={}
    for sample in model.samples(spec,p):
        values=sample['joint_values']
        native.set_pose(doc,source,values)
        geometry=measured(doc,validity)
        error=max(math.dist(row['world_center_of_mass_mm'],model.pose_change_point(
            source,row['component'],baseline_by_id[row['body']]['world_center_of_mass_mm'],p,before,values))for row in geometry)
        interference=native.interference(doc,cache)
        passed=error<1e-6 and interference['passed'] and all(row['valid']and row['solid_count']==1 for row in geometry)
        samples.append({**sample,'passed':passed,'maximum_fk_error_mm':error,'interference':interference})
        if sample['id']in spec['poses']:named[sample['id']]=geometry
        if sample['id']in spec['poses']or sample['id']in ('swing_22','release_8','withdraw_12'):
            print('Checked '+sample['id']+': '+str(passed),flush=True)
    access=[]
    for name in ('closed','open','cleaning_access'):
        native.set_pose(doc,source,model.pose(spec,p,name))
        shapes={obj.SourceBody:native.motion.world_shape(obj)for obj in native.objects(doc)}
        holes=[];paths=[]
        for slot in source['interfaces']['slots']:
            x,y,z=slot['mouth_mm']
            bore=Part.makeLine(App.Vector(x,y,z-p['trayThickness']-.5),App.Vector(x,y,z+.5))
            hole_overlap=shapes['Insert'].common(bore).Length
            probe=Part.makeLine(App.Vector(x,y,z+1),App.Vector(x,y,p['height']+35))
            hits={body:shape.common(probe).Length for body,shape in shapes.items()if shape.BoundBox.intersect(probe.BoundBox)}
            hits={body:length for body,length in hits.items()if length>1e-6}
            passed=set(hits)=={'LidPlate'} if name=='closed' else not hits
            holes.append({'slot':slot['id'],'intersection_mm':hole_overlap,'passed':hole_overlap<1e-6})
            paths.append({'slot':slot['id'],'hits_mm':hits,'passed':passed})
        access.append({'pose':name,'passed':all(row['passed']for row in holes+paths),
                       'native_insert_holes':holes,'vertical_access':paths})
        print('Checked access '+name+': '+str(access[-1]['passed']),flush=True)
    native.set_pose(doc,source,model.pose(spec,p,'detached'))
    objects=native.objects(doc)
    removed=[o for o in objects if o.RigidLink in spec['removal']['removed_components']]
    remaining=[o for o in objects if o.RigidLink in spec['removal']['remaining_components']]
    shapes={o.SourceBody:native.motion.world_shape(o)for o in objects}
    distances=[{'removed':a.SourceBody,'remaining':b.SourceBody,
                **separation(shapes[a.SourceBody],shapes[b.SourceBody])}for a in removed for b in remaining]
    expected_removed={b['id']for b in source['bodies']if b['component']in spec['removal']['removed_components']}
    expected_remaining={b['id']for b in source['bodies']if b['component']in spec['removal']['remaining_components']}
    detach={'passed':{o.SourceBody for o in removed}==expected_removed and {o.SourceBody for o in remaining}==expected_remaining and min(row['proven_distance_mm']for row in distances)>5,
            'removed_bodies':[o.SourceBody for o in removed],'remaining_bodies':[o.SourceBody for o in remaining],
            'minimum_proven_distance_mm':min(row['proven_distance_mm']for row in distances),'distances':distances}
    print('Checked complete drive removal: '+str(detach['passed']),flush=True)
    native.set_pose(doc,source,before)
    step_checks=native.step_check(doc,Path(step))if step else []
    doc.save();App.closeDocument(doc.Name)
    doc=App.openDocument(str(output));doc.recompute()
    reopened=native.measurements(doc);reopen=compare(baseline,reopened)
    App.closeDocument(doc.Name)
    sys.path.insert(0,str(model.ROOT/'scripts/freecad'))
    from persist_station_view import persist
    presentation=persist(output,source,baseline)
    result={'passed':all(row['passed']for row in samples+access+reopen+step_checks)and detach['passed']and presentation['passed'],
            'variant':variant,'geometry':baseline,'named_pose_geometry':named,
            'samples':samples,'access_probes':access,'complete_drive_removal':detach,
            'step_comparison':step_checks,'reopened_comparison':reopen,'presentation':presentation,
            'freecad_version':App.Version(),'source_sha256':model.digest(model.SOURCE),
            'scope':'Independent parametric BReps; finite lid/release/withdrawal samples against every other component; mixed-joint FK, 96 native holes and access rays, complete drive separation and saved-file reopen. No continuous sweep, torque, manufactured fit, real actuation or sterilization qualification.'}
    Path(report).write_text(json.dumps(result,indent=2,allow_nan=False)+'\n')
    print(json.dumps({'passed':result['passed'],'variant':variant,'bodies':len(baseline),
        'samples':len(samples),'failed_samples':[s['id']for s in samples if not s['passed']],
        'access':all(row['passed']for row in access),'drive_detached':detach['passed']}),flush=True)
    if not result['passed']:raise AssertionError('TB01 native checks failed: '+str(report))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('variant');parser.add_argument('output',type=Path);parser.add_argument('report',type=Path)
    parser.add_argument('--compare-step',type=Path)
    args=parser.parse_args()
    build(args.variant,args.output,args.report,args.compare_step)
