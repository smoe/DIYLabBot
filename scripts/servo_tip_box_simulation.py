"""Compile TB01 geometry bindings and bounded motion for the synthetic controller."""
import json
import math
from pathlib import Path
import sys

import assembly_model
import servo_tip_box as box

ROOT=box.ROOT
SOURCE=ROOT/'model/servo-tip-box-simulation.shared.json'
SCHEMA=ROOT/'model/servo-tip-box-simulation.schema.json'
sys.path.insert(0,str(ROOT/'ros2_ws/src/solidcraftbot_ros'))
from solidcraftbot_ros import motion


def load(path=SOURCE):
    spec=json.loads(Path(path).read_text())
    if spec['format']!='solidcraftbot.tb01-simulation/1':raise ValueError('Unsupported TB01 simulation')
    assembly_model.validate_reference(spec['assembly'])
    if any(spec['qualification'].values())or spec['motion']['qualified']:
        raise ValueError('Synthetic model cannot claim hardware qualification')
    if spec['network']['transport']!='in_memory':raise ValueError('Only modeled transport is implemented')
    if spec['commands']!=['open','close','acknowledge']:raise ValueError('Unsupported command contract')
    feedback=spec['feedback']
    if feedback['kind']!='servo_output_position' or feedback['lid_end_switches']!=0 or feedback['hardware_selected'] or feedback['independent_lid_confirmation']:
        raise ValueError('Synthetic output feedback requires an explicit intact-coupling assumption')
    for group,keys in [('motion',('velocity_deg_s','acceleration_deg_s2','jerk_deg_s3')),
                       ('controller',('tick_s','sensor_debounce_s','sensor_tolerance_deg','motion_timeout_s','history_limit')),
                       ('feedback',('sample_period_s','stale_after_s','resolution_deg','range_margin_deg')),
                       ('network',('one_way_latency_s','request_validity_s'))]:
        for key in keys:
            value=spec[group][key]
            if type(value)not in(int,float)or not math.isfinite(value)or value<=0:raise ValueError('Positive finite '+key+' required')
    if spec['controller']['tick_s']>.02 or spec['controller']['history_limit']!=32:
        raise ValueError('Unsupported controller tick/history contract')
    if not spec['feedback']['sample_period_s']<spec['feedback']['stale_after_s']<spec['controller']['motion_timeout_s']:
        raise ValueError('Feedback freshness must bound its sampling period and movement timeout')
    return spec


def compile(spec=None):
    spec=spec or load();assembly=box.case_spec(box.load(),spec['variant']);p=box.parameters(assembly)
    source=box.expanded(assembly,p)
    tolerance=spec['controller']['sensor_tolerance_deg']
    if not spec['feedback']['resolution_deg']/2<=tolerance<p['lidOpen']/2:
        raise ValueError('Endpoint bands must cover feedback quantization without overlapping')
    limits=[math.radians(spec['motion'][key])for key in('velocity_deg_s','acceleration_deg_s2','jerk_deg_s3')]
    points=motion.rest_to_rest(math.radians(p['lidOpen']),*limits)
    bounds=motion.bounds(points)
    for field,limit in zip(motion.FIELDS[1:],limits):
        if bounds[field]['max_abs'][0]>limit*(1+1e-10):raise AssertionError('Motion cap exceeded: '+field)
    if points[-1]['time_s']+2*spec['controller']['sensor_debounce_s']>=spec['controller']['motion_timeout_s']:
        raise ValueError('Movement requires a longer observation timeout')
    joints=[{**j,'origin':[box.evaluate(v,p)for v in j['origin']]}for j in source['joints']]
    return {'format':'solidcraftbot.tb01-runtime/1','profile':spec,'parameters':p,
            'joints':joints,'components':source['components'],
            'poses':{name:box.pose(assembly,p,name)for name in assembly['poses']},
            'motion_points':points,'motion_duration_s':points[-1]['time_s'],
            'motion_bounds_rad':bounds,'source_sha256':box.digest(SOURCE),
            'assembly_source_sha256':box.digest(box.SOURCE),
            'scope':'Synthetic mechanics, measured-output feedback and messages. Lid state is inferred only under the retained intact-coupling assumption. No actual Ethernet, PoE electronics, Arduino firmware, hardware feedback or sterilization qualification.'}


def dependencies():
    return [SOURCE,SCHEMA,Path(__file__),box.SOURCE,box.SCHEMA,Path(box.__file__),
            ROOT/'scripts/templates/quintic_motion.js',ROOT/'ros2_ws/src/solidcraftbot_ros/solidcraftbot_ros/motion.py']
