"""One portable TB01 construction, source-bound grid and removable drive."""
import copy
import json
import math
from pathlib import Path
import sys

import assembly_model
import robot_spec
import tip_supply_model as tips
import tube_carrier_model as portable
from tube_cam_model import matrix, pose_change_point

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT/'model/servo-tip-box-tb01.shared.json'
SCHEMA = ROOT/'model/servo-tip-box-tb01.schema.json'
digest, evaluate = robot_spec.digest, robot_spec.evaluate
JOINTS = {'LidHinge','ServoOutput','CassetteSlide','ReleaseScrew'}


def load(path=SOURCE):
    spec=json.loads(Path(path).read_text())
    if spec['format']!='solidcraftbot.servo-tip-box/1' or spec['recipe']!='external_slide_off_servo_and_keyed_lid/2':
        raise ValueError('Unsupported TB01 construction')
    if set(spec['parameters']) & set(spec['dimension_bindings']):
        raise ValueError('Leading box source cannot redefine referenced tip dimensions')
    if spec['retention']['type']!='captive_thumb_pull_pin'or spec['retention']['qualified']or spec['removal']['electrical_connections_to_box']!=0:
        raise ValueError('Unqualified tool-free retention and a passive box are required')
    reference=tips.load(assembly_model.validate_reference(spec['tip_source']))
    if set(spec['variants'])!=set(reference['variants']) or spec['materials']['sterilization_qualified'] or any(spec['qualification'].values()):
        raise ValueError('Explicit reference variants and unqualified concept required')
    for variant in spec['variants']:
        case=case_spec(spec,variant)
        p=parameters(case)
        for name in spec['poses']:pose(case,p,name)
    return spec


def case_spec(spec,variant=None,overrides=None):
    variant=variant or spec['default_variant']
    if variant not in spec['variants']:raise ValueError('Unknown tip-box variant')
    result=copy.deepcopy(spec)
    reference=tips.load(assembly_model.validate_reference(spec['tip_source']))
    bound=tips.parameters(reference,variant)
    bound_definitions={}
    for own,other in spec['dimension_bindings'].items():
        value=bound[other]
        bound_definitions[own]={'expression':value,'unit':'mm','range':[value,value],
                                'description':'Derived from the pinned tip definition: '+other}
    result['parameters']={**bound_definitions,**result['parameters']}
    if set(overrides or {}) & set(spec['dimension_bindings']):
        raise ValueError('Referenced tip dimensions cannot be overridden')
    result=assembly_model.parameter_variant(result,overrides)
    result['selected_variant']=variant
    return result


def parameters(spec):
    p=robot_spec.parameters(spec)
    for name,d in spec['parameters'].items():
        if d['unit'] not in ('mm','deg') or not d['range'][0]<=p[name]<=d['range'][1]:
            raise ValueError('Parameter outside its declared unit/range: '+name)
    if p['edgeMargin']-p['wellRadius']<=2.5 or p['wellRadius']*2>=p['pitch']:
        raise ValueError('Positive insert edge and inter-hole material required')
    if p['headClearance']<p['lidThickness'] or p['detachTravel']<55:
        raise ValueError('Lid and full withdrawal clearances required')
    return p


def slot_frames(spec,p):
    reference=tips.load(assembly_model.validate_reference(spec['tip_source']))
    item={'id':'TB01.Tips','asset':'tip_supply','host':'TB01.Insert',
          'xyz':[p['wall']+p['edgeMargin'],p['wall']+p['edgeMargin'],p['seatZ']],
          'yaw_deg':0,'variant':spec['selected_variant'],'pose':'empty'}
    return tips.compile_instance(reference,item,{'occupied_slots':[],
        'evidence':{'kind':'synthetic_fixture','reference':'Empty TB01 design insert; no inventory effect'}})['slots']


def joint_definitions(p):
    return [
        {'id':'LidHinge','type':'revolute','parent':'Base','child':'Lid',
         'origin':[0,'hingeY','hingeZ'],'axis':[-1,0,0],'reference_x':[0,1,0],
         'limits_deg':[0,p['lidOpen']],'limit_parameter':'lidOpen'},
        {'id':'CassetteSlide','type':'slider','parent':'Base','child':'Cassette',
         'origin':[-20,'hingeY','hingeZ'],'axis':[-1,0,0],'reference_x':[0,1,0],
         'limits_mm':[0,p['detachTravel']],'limit_parameter':'detachTravel'},
        {'id':'ServoOutput','type':'revolute','parent':'Cassette','child':'ServoOutputLink',
         'origin':[-21,'hingeY','hingeZ'],'axis':[-1,0,0],'reference_x':[0,1,0],
         'limits_deg':[0,p['lidOpen']],'limit_parameter':'lidOpen'},
        {'id':'ReleaseScrew','type':'slider','parent':'Cassette','child':'Retainer',
         'origin':[-36,'hingeY+25','hingeZ-8'],'axis':[0,1,0],'reference_x':[1,0,0],
         'limits_mm':[0,p['releaseTravel']],'limit_parameter':'releaseTravel'}]


def validate_pose(source,values):
    if set(values)!=JOINTS:raise ValueError('All four joint values required')
    for joint in source['joints']:
        value=values[joint['id']];lo,hi=joint.get('limits_mm',joint.get('limits_deg'))
        if type(value) not in (int,float) or not math.isfinite(value) or not lo<=value<=hi:
            raise ValueError('Invalid joint position: '+joint['id'])
    slide,release=values['CassetteSlide'],values['ReleaseScrew']
    clear=source['removal']['coupling_clear_after_mm']
    release_limit=next(j['limits_mm'][1]for j in source['joints']if j['id']=='ReleaseScrew')
    if slide<clear and abs(values['LidHinge']-values['ServoOutput'])>1e-8:
        raise ValueError('Engaged keyed coupling requires matching angles')
    if slide>0 and release<release_limit-1e-8:raise ValueError('Release the captive thumb pin before withdrawal')
    if 0<slide<clear and max(values['LidHinge'],values['ServoOutput'])>1e-8:
        raise ValueError('Withdraw or insert the keyed coupling only at its closed datum')
    if release>0 and slide==0 and max(values['LidHinge'],values['ServoOutput'])>1e-8:
        raise ValueError('Close the lid before releasing its drive')


def pose(spec,p,name=None):
    values={k:evaluate(v,p)for k,v in spec['poses'][name or spec['default_pose']].items()}
    validate_pose({'joints':joint_definitions(p),'removal':spec['removal']},values)
    return values


def command_plan(spec,p,values,command):
    """Return synthetic target states; never send a hardware command."""
    validate_pose({'joints':joint_definitions(p),'removal':spec['removal']},values)
    if command in ('open','close'):
        if values['CassetteSlide'] or values['ReleaseScrew']:
            raise ValueError('Drive is not docked and retained')
        return [pose(spec,p,command if command=='open' else 'closed')]
    if command=='remove':
        if values['LidHinge'] or values['ServoOutput'] or values['CassetteSlide']:
            raise ValueError('Close and align the mounted drive before removal')
        return [pose(spec,p,'released'),pose(spec,p,'detached')]
    if command=='attach':
        if values['LidHinge'] or values['ServoOutput'] or values['CassetteSlide']!=p['detachTravel']:
            raise ValueError('Align the detached coupling before attachment')
        return [pose(spec,p,'released'),pose(spec,p,'closed')]
    raise ValueError('Unknown synthetic box command')


def samples(spec,p):
    result=[{'id':name,'joint_values':pose(spec,p,name)}for name in spec['poses']]
    for step in range(23):
        values=pose(spec,p,'closed');values['LidHinge']=values['ServoOutput']=p['lidOpen']*step/22
        result.append({'id':'swing_'+str(step),'joint_values':values})
    for step in range(9):
        values=pose(spec,p,'closed');values['ReleaseScrew']=p['releaseTravel']*step/8
        result.append({'id':'release_'+str(step),'joint_values':values})
    for step in range(13):
        values=pose(spec,p,'released');values['CassetteSlide']=p['detachTravel']*step/12
        result.append({'id':'withdraw_'+str(step),'joint_values':values})
    return result


def build_samples(spec,p):
    return [{'id':name,'joint_values':pose(spec,p,name)}for name in spec['poses']]


def expanded(spec,p):
    source={'id':spec['id'],'status':spec['status'],'parameters':spec['parameters'],
            'components':[{'id':'Base','grounded':True},
                          {'id':'Lid','parent':'Base','grounded':False},
                          {'id':'Cassette','parent':'Base','grounded':False},
                          {'id':'ServoOutputLink','parent':'Cassette','grounded':False},
                          {'id':'Retainer','parent':'Cassette','grounded':False}],
            'bodies':[],'operations':[],'joints':joint_definitions(p),'removal':spec['removal']}
    def op(name,body,shape,action='create'):
        source['operations'].append({'id':name,'body':body,'action':action,'shape':shape})
    def body(name,component,color,role,shape,opacity=1):
        source['bodies'].append({'id':name,'component':component,'role':role,
                                 'appearance':{'color':color,'opacity':opacity}})
        op(name,name,shape)
    def box(x,y,z,dx,dy,dz):return {'kind':'box','origin':[x,y,z],'size':[dx,dy,dz]}
    def cylinder(x,y,z,r,h,axis=(1,0,0)):
        return {'kind':'cylinder','origin':[x,y,z],'radius':r,'height':h,'axis':list(axis)}
    def add(name,target,shape):op(name,target,shape,'join')
    def cut(name,target,shape):op(name,target,shape,'cut')
    y,z='hingeY','hingeZ'
    body('Box','Base','#568bb0','own_box',box(0,0,0,'length','width','height'))
    cut('BoxCavity','Box',box('wall','wall','base','length-2*wall','width-2*wall','height'))
    for tag,x in [('L',2),('R','length-12')]:
        add('FixedHingeBridge'+tag,'Box',box(x,'width-0.5','hingeZ-6',10,5.5,4))
        add('FixedHinge'+tag,'Box',cylinder(x,y,z,4.5,10))
        cut('FixedBearing'+tag,'Box',cylinder(x,y,z,2.2,10))
    for tag,x in [('L','wall-0.5'),('R','length-wall-2.5')]:
        add('InsertSupport'+tag,'Box',box(x,'wall+1','seatZ-trayThickness-1',3,'width-2*wall-2',1))
    add('DockBridge','Box',box(-8,'hingeY-25','hingeZ-14',8.5,50,4))
    for tag,dy in [('L',-23),('R',18)]:
        add('DockRail'+tag,'Box',box(-52,f'hingeY+({dy})','hingeZ-10',46,5,4))
    add('DockStop','Box',box(-20,'hingeY+18','hingeZ-13',2,5,3))
    cut('DockScrewHole','Box',cylinder(-36,'hingeY+17.9','hingeZ-8',1.7,5.2,(0,1,0)))
    body('Insert','Base','#e0ba63','unqualified_96_slot_insert',
         box('wall+0.5','wall+0.5','seatZ-trayThickness','length-2*wall-1','width-2*wall-1','trayThickness'))
    for slot in slot_frames(spec,p):
        row,col=ord(slot['id'][0])-65,int(slot['id'][1:])-1
        cut('Well_'+slot['id'],'Insert',cylinder(f'wall+edgeMargin+{col}*pitch',f'wall+edgeMargin+{row}*pitch',
            'seatZ-trayThickness-0.1','wellRadius','trayThickness+0.2',(0,0,1)))
    body('LidPlate','Lid','#9bbdc4','lid',box(-1,-1,'height+lidGap','length+2','width','lidThickness'),.78)
    add('LidBridge','LidPlate',box(16,'width-3','height+lidGap','length-32',8.5,1.4))
    add('LidKnuckle','LidPlate',cylinder(16,y,z,3.5,'length-32'))
    cut('LidBearing','LidPlate',cylinder(15.9,y,z,2.35,'length-31.8'))
    add('LidSideArm','LidPlate',box(-5,'width-10','height+lidGap',7,14.5,1.4))
    add('LidCouplingHub','LidPlate',cylinder(-14,y,z,7,11))
    cut('PinHeadClearance','LidPlate',cylinder(-3.1,y,z,3.3,5.2))
    cut('CouplingSocket','LidPlate',box(-14.1,'hingeY-3.3','hingeZ-1.3',6.1,6.6,2.6))
    body('HingePin','Base','#b6c1cb','passive_hinge_pin',cylinder(-2,y,z,2,'length+1'))
    add('PinHead','HingePin',cylinder(-2,y,z,3,2))
    add('PinGrooveCore','HingePin',cylinder('length-1.1',y,z,1.7,1))
    add('PinTip','HingePin',cylinder('length-0.2',y,z,2,.2))
    body('PinClip','Base','#8d9ba4','passive_pin_retainer',cylinder('length-0.9',y,z,3,.6))
    cut('ClipBore','PinClip',cylinder('length-0.95',y,z,1.8,.7))
    cut('ClipNotch','PinClip',box('length-1','hingeY-3.1','hingeZ-1',1,2.1,2))
    body('CassetteHousing','Cassette','#65a28d','removable_drive_housing',box(-58,'hingeY-25','hingeZ-13',38,50,23))
    cut('ServoPocket','CassetteHousing',box(-55.5,'hingeY-17','hingeZ-9',36,34,17))
    for tag,dy in [('L',-23.35),('R',17.65)]:
        cut('RailChannel'+tag,'CassetteHousing',box(-58.1,f'hingeY+({dy})','hingeZ-10.35',38.2,5.7,4.7))
    add('CaptiveScrewSleeve','CassetteHousing',cylinder(-36,'hingeY+24.5','hingeZ-8',4.5,'4.5+releaseTravel',(0,1,0)))
    cut('ScrewCollarPocket','CassetteHousing',cylinder(-36,'hingeY+23.2','hingeZ-8',2.6,'4.3+releaseTravel',(0,1,0)))
    cut('ScrewStemBore','CassetteHousing',cylinder(-36,'hingeY+27.4+releaseTravel','hingeZ-8',1.8,1.7,(0,1,0)))
    cut('KeeperMagnetPocket','CassetteHousing',cylinder(-36,'hingeY+28+releaseTravel','hingeZ-8',3.35,1.1,(0,1,0)))
    body('RetainerMagnet','Cassette','#7e8993','unqualified_keeper_magnet',cylinder(-36,'hingeY+28+releaseTravel','hingeZ-8',3.2,1,(0,1,0)))
    cut('KeeperMagnetBore','RetainerMagnet',cylinder(-36,'hingeY+27.9+releaseTravel','hingeZ-8',1.9,1.2,(0,1,0)))
    body('ServoEnvelope','Cassette','#3e4853','unregistered_reference_servo',box(-55,'hingeY-11.4','hingeZ-6.1',28.5,22.8,12.2))
    add('ServoEarEnvelope','ServoEnvelope',box(-38,'hingeY-16.25','hingeZ-6.2',3,32.5,12.4))
    for tag,dy in [('L',-17.1),('R',16.25)]:
        body('ClampPad'+tag,'Cassette','#475658','removable_clamp_pad',box(-38,f'hingeY+({dy})','hingeZ-6.2',3,.85,12.4))
    body('CableAndPlug','Cassette','#39414b','removable_cable_and_plug',box(-67,'hingeY-4','hingeZ-3',9.2,8,6))
    body('DriveKey','ServoOutputLink','#d3ac60','removable_key_and_horn_envelope',cylinder(-26.5,y,z,2.2,8.5))
    add('HornEnvelope','DriveKey',cylinder(-21,y,z,5.5,4))
    add('KeyBlade','DriveKey',box(-19,'hingeY-3','hingeZ-1',9,6,2))
    # Keep historical body/joint IDs; retention is now a straight captive pin.
    body('CaptiveScrew','Retainer','#d1d9df','captive_thumb_pull_pin',cylinder(-36,'hingeY+20.5','hingeZ-8',1.5,'8.5+releaseTravel',(0,1,0)))
    add('ScrewHead','CaptiveScrew',box(-44,'hingeY+29+releaseTravel','hingeZ-14',16,3,12))
    add('ScrewCaptiveCollar','CaptiveScrew',cylinder(-36,'hingeY+26.5','hingeZ-8',2.4,1,(0,1,0)))
    source['interfaces']=interfaces(spec,p)
    return source


def interfaces(spec,p):
    return {'variant':spec['selected_variant'],'own_box_envelope_mm':[p['length'],p['width'],p['height']],
            'tip_source':spec['tip_source'],'slots':slot_frames(spec,p),'slot_count':96,
            'hinge_origin_mm':[0,p['hingeY'],p['hingeZ']],
            'detach_direction':spec['removal']['direction'],'detach_travel_mm':p['detachTravel'],
            'coupling_clear_after_mm':spec['removal']['coupling_clear_after_mm'],
            'removed_components':spec['removal']['removed_components'],
            'remaining_components':spec['removal']['remaining_components'],
            'retention':{**spec['retention'],'release_travel_mm':p['releaseTravel'],
                         'withdrawn_pin_to_rail_clearance_mm':20.5+p['releaseTravel']-23},
            'reuse':spec['reuse'],'electrical_connections_to_box':spec['removal']['electrical_connections_to_box'],
            'sizing':{'lid_design_mass_kg':.05,'hinge_friction_design_nm':.01,
                      'static_design_torque_nm':.05*9.80665*(p['hingeY']/2000)+.01,
                      'manufacturer_stall_torque_nm':spec['servo_reference']['stall_torque_kgf_cm_at_4_8_v']*.0980665,
                      'scope':'Assumed design load versus stall reference only; continuous torque, actual mass and latch force unknown.'},
            'qualification':spec['qualification']}


def solidcraft_commands(spec,p):
    return portable.solidcraft_commands(spec,p,sys.modules[__name__])
