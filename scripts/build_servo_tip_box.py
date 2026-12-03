"""Build TB01 variants in both CADs directly from the shared construction."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

import servo_tip_box as model
import tool_paths
from build_extraction_kit_station import measurements, compare, verify_pins
from build_instrument_concepts import freecad_environment


def write(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(value,indent=2,allow_nan=False)+'\n')


def relative(path):return Path(path).resolve().relative_to(model.ROOT).as_posix()


def snapshot():
    names=[model.SOURCE,model.SCHEMA,Path(__file__),Path(model.__file__),
           model.ROOT/'model/tip-supply.shared.json',model.ROOT/'model/tip-supply.schema.json',
           model.ROOT/'model/tip-collector-t01.shared.json']
    names += [model.ROOT/'scripts'/name for name in (
        'build_servo_tip_box_freecad.py','tip_supply_model.py','assembly_model.py','robot_spec.py',
        'tube_carrier_model.py','tube_cam_model.py','tip_collector_model.py',
        'build_tube_carrier_freecad.py','build_neutral_freecad.py','robot_cameras.py',
        'build_extraction_kit_station.py','build_instrument_concepts.py','tool_paths.py',
        'freecad/solidcraftbot_freecad.py','freecad/persist_station_view.py','freecad/persist_view.py')]
    return {relative(path):model.digest(path)for path in names}


def build(args):
    spec=model.load();pins=snapshot()
    stem='servo-tip-box-tb01-'+model.digest(model.SOURCE)[:12]
    revision=stem;number=1
    while (model.ROOT/'cad/generated'/revision).exists():
        number+=1;revision=stem+'-r'+str(number)
    cad,out,renders=[model.ROOT/folder/revision for folder in ('cad/generated','exports/generated','renders')]
    for folder in (cad,out,renders):folder.mkdir(parents=True)
    cases=[]
    for variant in args.variant or spec['variants']:
        verify_pins(pins)
        case=model.case_spec(spec,variant);p=model.parameters(case);src=model.expanded(case,p)
        files={};normalized={};checks={}
        print('Build TB01',variant,flush=True)
        if args.backend in ('both','solidcraft'):
            files.update(commands=out/(variant+'.commands.json'),solidcraft=cad/(variant+'.sc'),
                         step=out/(variant+'.step'),solidcraft_measurements=out/(variant+'.solidcraft.json'))
            write(files['commands'],{'source_sha256':model.digest(model.SOURCE),'commands':model.solidcraft_commands(case,p)})
            subprocess.run([args.solidcraft_cli,'run',str(files['commands']),'--save',str(files['solidcraft']),
                '--out',str(files['step']),'--json-out',str(files['solidcraft_measurements']),'--quiet'],check=True,cwd=model.ROOT)
            normalized['solidcraft']=measurements(json.loads(files['solidcraft_measurements'].read_bytes()),src,backend='solidcraft')
        if args.backend in ('both','freecad'):
            files.update(freecad=cad/(variant+'.FCStd'),freecad_validation=out/(variant+'.freecad.json'))
            command=[args.freecad_python,str(model.ROOT/'scripts/build_servo_tip_box_freecad.py'),variant,
                     str(files['freecad']),str(files['freecad_validation'])]
            if 'step'in files:command += ['--compare-step',str(files['step'])]
            subprocess.run(command,check=True,cwd=model.ROOT,env=freecad_environment(args.freecad_python))
            native=json.loads(files['freecad_validation'].read_bytes())
            checks['freecad']=native['passed']
            normalized['freecad']=measurements(native,src,backend='freecad')
        cross=compare(normalized['solidcraft'],normalized['freecad'])if args.backend=='both'else []
        if not all(row['passed']for row in cross)or not all(checks.values()):raise AssertionError('TB01 backend mismatch')
        if 'solidcraft'in files and not args.no_render:
            files['preview']=renders/(variant+'.png')
            camera={'target':[p['length']/2-20,p['width']/2,p['height']/2+15],
                    'distance':350,'yaw':-2.15,'pitch':.48,'fov':.62}
            subprocess.run([args.solidcraft_cli,'snapshot','--in',str(files['solidcraft']),
                '--out',str(files['preview']),'--width','1400','--height','1100','--camera',json.dumps(camera),
                '--no-grid','--no-axes'],check=True,cwd=model.ROOT)
        result={'id':variant,'passed':True,'interfaces':src['interfaces'],'body_count':len(src['bodies']),
                'body_comparisons':cross,'checks':checks,'files':{k:relative(v)for k,v in files.items()},
                'artifact_sha256':{k:model.digest(v)for k,v in files.items()}}
        write(out/(variant+'.build-report.json'),result);cases.append(result)
    verify_pins(pins)
    report={'format':'solidcraftbot.servo-tip-box-build/1','passed':True,'revision':revision,
            'source':relative(model.SOURCE),'source_sha256':model.digest(model.SOURCE),
            'source_files_sha256':pins,'backends':args.backend,'cross_cad_checked':args.backend=='both',
            'cases':cases,'qualification':spec['qualification'],'limitations':spec['limitations']}
    write(out/'build-report.json',report)
    write(model.ROOT/'cad/servo-tip-box/shared-build-report.json',report)
    print('TB01 build passed: '+str(out/'build-report.json'),flush=True)
    return report


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--backend',choices=['both','freecad','solidcraft'],default='both')
    parser.add_argument('--variant',action='append',choices=['tip_10_ul','tip_200_ul','tip_1000_ul'])
    parser.add_argument('--no-render',action='store_true')
    tool_paths.add_tool_arguments(parser)
    args=parser.parse_args()
    tool_paths.resolve_tool_arguments(parser,args,required={'freecad_python','solidcraft_cli'}if args.backend=='both'else
                                     {'freecad_python'if args.backend=='freecad'else 'solidcraft_cli'})
    return build(args)


if __name__=='__main__':main()
