"""Screen the empty TB01 against tipping using pinned native mass geometry."""
import argparse
import json
import math
from pathlib import Path
import subprocess

import assembly_model
import servo_tip_box as box
import servo_tip_box_simulation as sim
from build_extraction_kit_station import verify_pins
from build_instrument_concepts import freecad_environment
import tool_paths

SOURCE=box.ROOT/'model/servo-tip-box-stability.shared.json'
SCHEMA=box.ROOT/'model/servo-tip-box-stability.schema.json'
EDGES=('front','rear','left','right')


def load():
    spec=json.loads(SOURCE.read_text())
    if spec['format']!='solidcraftbot.tb01-stability/1' or spec['tip_load']!='empty':raise ValueError('Unsupported stability case')
    assembly_model.validate_reference(spec['assembly'])
    if any(spec['qualification'].values()):raise ValueError('Only an unqualified mass screening is implemented')
    for key in ('gravity_m_s2','static_angle_step_deg','motion_time_step_s','minimum_screening_margin_mm'):
        if not math.isfinite(spec[key]) or spec[key]<=0:raise ValueError('Positive finite '+key+' required')
    for row in [*spec['materials_g_cm3'].values(),*spec['body_mass_g'].values()]:
        if not 0<row['min']<=row['nominal']<=row['max'] or not all(math.isfinite(v)for v in row.values()):raise ValueError('Ordered positive mass/density interval required')
    if spec['lid_upper_mass_from']!='interfaces.sizing.lid_design_mass_kg':raise ValueError('Use the existing lid design load')
    return spec


def cross(a,b):return [a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]]
def mv(a,v):return [sum(a[i][j]*v[j]for j in range(3))for i in range(3)]
def rotation(q):return [[1,0,0],[0,math.cos(q),math.sin(q)],[0,-math.sin(q),math.cos(q)]]


def unit_wrench(body,p,angle,velocity,acceleration,g):
    """Return required ground Fz/Mx/My per kg, including rigid-lid dynamics."""
    center=[v*.001 for v in body['center_mm']];acc=[0,0,0];hdot=[0,0,0]
    if body['component']in ('Lid','ServoOutputLink'):
        origin=[0,p['hingeY']*.001,p['hingeZ']*.001];rot=rotation(angle)
        r=mv(rot,[center[i]-origin[i]for i in range(3)])
        center=[origin[i]+r[i]for i in range(3)]
        omega=[-velocity,0,0];alpha=[-acceleration,0,0]
        ar=cross(alpha,r);wr=cross(omega,cross(omega,r));acc=[ar[i]+wr[i]for i in range(3)]
        inertia=body['central_inertia_per_mass_mm2']
        tensor=[[sum(rot[i][k]*inertia[k][l]*rot[j][l]for k in range(3)for l in range(3))*1e-6 for j in range(3)]for i in range(3)]
        ia=mv(tensor,alpha);wh=cross(omega,mv(tensor,omega));hdot=[ia[i]+wh[i]for i in range(3)]
    x,y,z=center;ax,ay,az=acc
    return [g+az,y*(g+az)-z*ay+hdot[0],z*ax-x*(g+az)+hdot[1]],center


def edge_moments(wrench,length_m,width_m):
    normal,mx,my=wrench
    return [mx,normal*width_m-mx,-my,normal*length_m+my]


def mass_rows(spec,native,p):
    rows=[];names={b['id']for b in native}
    if set(spec['body_materials'])&set(spec['body_mass_g']) or names!=set(spec['body_materials'])|set(spec['body_mass_g']):raise ValueError('Each native body needs exactly one mass rule')
    for body in native:
        if body['id']in spec['body_mass_g']:mass=dict(spec['body_mass_g'][body['id']])
        else:mass={k:v*body['volume_mm3']/1000 for k,v in spec['materials_g_cm3'][spec['body_materials'][body['id']]].items()}
        if body['id']=='LidPlate':
            design=box.interfaces(box.case_spec(box.load(),p['variant']),p)['sizing']['lid_design_mass_kg']*1000
            mass['max']=max(mass['max'],design)
        rows.append({**body,'mass_g':mass})
    return rows


def evaluate(rows,p,spec,q,v=0,a=0):
    terms=[(body,*unit_wrench(body,p,q,v,a,spec['gravity_m_s2']))for body in rows]
    nominal=[sum(b['mass_g']['nominal']*.001*w[i]for b,w,_ in terms)for i in range(3)]
    normals=[b['mass_g']['max' if w[0]>0 else 'min']*.001*w[0]for b,w,_ in terms]
    max_normal=sum(normals)
    min_normal=sum(b['mass_g']['min' if w[0]>0 else 'max']*.001*w[0]for b,w,_ in terms)
    worst=[0.0]*4
    for body,w,_ in terms:
        for i,value in enumerate(edge_moments(w,p['length']*.001,p['width']*.001)):
            worst[i]+=body['mass_g']['min' if value>=0 else 'max']*.001*value
    # Each edge selects its own worst mass combination; do not combine nominal CoM with worst loads.
    margin=[1000*m/(max_normal if m>=0 else min_normal)for m in worst]if min_normal>0 and max_normal>0 else [None]*4
    cop = [-nominal[2]/nominal[0]*1000, nominal[1]/nominal[0]*1000] if nominal[0] > 0 else None
    return {'angle_deg':math.degrees(q),'nominal_cop_mm':cop,
            'worst_edge_moment_nm':dict(zip(EDGES,worst)),'conservative_edge_margin_mm':dict(zip(EDGES,margin)),
            'minimum_normal_n':min_normal,'maximum_normal_n':max_normal}


def samples(p,spec):
    n=math.ceil(p['lidOpen']/spec['static_angle_step_deg'])
    for i in range(n+1):yield 'static',p['lidOpen']*i/n,math.radians(p['lidOpen'])*i/n,0,0
    runtime=sim.compile({**sim.load(), 'variant': p['variant']})
    curve=sim.motion.Curve(runtime['motion_points']);duration=runtime['motion_duration_s']
    n=math.ceil(duration/spec['motion_time_step_s'])
    for mode in ('opening','closing'):
        for i in range(n+1):
            time=duration*i/n;value=curve.evaluate(time)
            q=value['positions_rad'][0];v=value['velocities_rad_s'][0];a=value['accelerations_rad_s2'][0]
            if mode=='closing':q=math.radians(p['lidOpen'])-q;v=-v;a=-a
            yield mode,time,q,v,a


def validate_mass_cases(data, report):
    """Match every extracted case and body to the exact input CAD build."""
    if (data['format'] != 'solidcraftbot.tb01-mass-properties/1' or
            report['format'] != 'solidcraftbot.servo-tip-box-build/1' or
            not report['passed'] or not report['cross_cad_checked']):
        raise ValueError('Passed cross-CAD report required')
    expected = {case['id']: case for case in report['cases']}
    actual = [case['id'] for case in data['cases']]
    if (not expected or len(expected) != len(report['cases']) or
            len(actual) != len(expected) or set(actual) != set(expected)):
        raise ValueError('Mass cases must cover exactly the tested CAD variants')
    for case in data['cases']:
        built = expected[case['id']]
        if (not built['passed'] or case['native_cad'] != built['files']['freecad'] or
                case['native_sha256'] != built['artifact_sha256']['freecad']):
            raise ValueError('Mass case does not match the tested CAD artifact')


def validate_mass_bodies(native, source):
    components = {body['id']: body['component'] for body in source['bodies']}
    if (len(native) != len(components) or
            {body['id']: body['component'] for body in native} != components):
        raise ValueError('Each CAD body must appear once with its original component')
    if any(not math.isfinite(body['volume_mm3']) or body['volume_mm3'] <= 0 for body in native):
        raise ValueError('Positive finite native volume required')


def check(native_path,output):
    spec=load();native_path=Path(native_path).resolve();data=json.loads(native_path.read_text())
    if data['assembly_sha256']!=box.digest(box.SOURCE) or data['extractor_sha256']!=box.digest(box.ROOT/'scripts/export_servo_tip_box_mass_freecad.py'):raise ValueError('Stale native mass properties')
    report_path=Path(data['native_report']);report=json.loads(report_path.read_text())
    if data['native_report_sha256']!=box.digest(report_path) or not report['passed']:raise ValueError('Native report changed')
    verify_pins(report['source_files_sha256'])
    validate_mass_cases(data, report)
    cases=[]
    for case in data['cases']:
        cad=box.ROOT/case['native_cad']
        if box.digest(cad)!=case['native_sha256']:raise ValueError('Native CAD changed')
        assembly=box.case_spec(box.load(),case['id']);p=box.parameters(assembly);p['variant']=case['id']
        validate_mass_bodies(case['bodies'], box.expanded(assembly, p))
        rows=mass_rows(spec,case['bodies'],p);modes={}
        for mode,at,q,v,a in samples(p,spec):
            value=evaluate(rows,p,spec,q,v,a);edge=min(EDGES,key=lambda e:value['conservative_edge_margin_mm'][e] if value['conservative_edge_margin_mm'][e]is not None else -math.inf)
            margin=value['conservative_edge_margin_mm'][edge]
            if mode not in modes:modes[mode]={'samples':0,'minimum_margin_mm':math.inf}
            entry=modes[mode];entry['samples']+=1
            if entry['minimum_margin_mm']is not None and (margin is None or margin<entry['minimum_margin_mm']):entry.update(minimum_margin_mm=margin,critical_edge=edge,at=at,at_unit='deg' if mode=='static'else 's',witness=value)
        mass={key:sum(b['mass_g'][key]for b in rows)for key in ('min','nominal','max')}
        module={key:sum(b['mass_g'][key]for b in rows if b['component']in assembly['removal']['removed_components'])for key in mass}
        cases.append({'id':case['id'],'mass_g':mass,'cartridge_mass_g':module,'body_mass_g':{b['id']:b['mass_g']for b in rows},
                      'modes':modes,'screening_passed':all(m['minimum_margin_mm']is not None and m['minimum_margin_mm']>=spec['minimum_screening_margin_mm']for m in modes.values())})
    result={'format':'solidcraftbot.tb01-stability-report/1','screening_passed':all(c['screening_passed']for c in cases),'cases':cases,
            'source_files_sha256':{str(path.relative_to(box.ROOT)):box.digest(path)for path in [SOURCE,SCHEMA,Path(__file__),box.ROOT/'scripts/export_servo_tip_box_mass_freecad.py',box.ROOT/'scripts/tool_paths.py',box.ROOT/'scripts/build_instrument_concepts.py',*sim.dependencies(),native_path]},
            'native_report_sha256':data['native_report_sha256'],'native_artifacts_sha256':{c['native_cad']:c['native_sha256']for c in data['cases']},
            'assumptions':spec['assumptions'],'external_loads':spec['external_loads'],'qualification':spec['qualification'],
            'scope':'Discrete nominal and independent worst-mass-interval ground-wrench screening at flat full-floor support. No continuous bound, measured masses, cable/hand/robot loads, contact friction, motor-rotor inertia or real tipping qualification.'}
    output=Path(output);output.parent.mkdir(parents=True,exist_ok=True);output.write_text(json.dumps(result,indent=2,allow_nan=False)+'\n')
    print(json.dumps({'screening_passed':result['screening_passed'],'cases':[{'id':c['id'],'mass_g':c['mass_g'],'minimum_margins_mm':{k:round(v['minimum_margin_mm'],3)if v['minimum_margin_mm']is not None else None for k,v in c['modes'].items()}}for c in cases]},indent=2))
    return result


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--native',type=Path,default=box.ROOT/'exports/tb01-stability/native-mass-properties.json')
    parser.add_argument('--output',type=Path,default=box.ROOT/'exports/tb01-stability/report.json')
    parser.add_argument('--cad-report',type=Path);tool_paths.add_tool_arguments(parser);args=parser.parse_args()
    if args.cad_report:
        tool_paths.resolve_tool_arguments(parser,args,required={'freecad_python'})
        subprocess.run([args.freecad_python,str(box.ROOT/'scripts/export_servo_tip_box_mass_freecad.py'),str(args.cad_report),'--output',str(args.native)],check=True,cwd=box.ROOT,env=freecad_environment(args.freecad_python))
    result=check(args.native,args.output)
    if not result['screening_passed']:raise SystemExit(1)
