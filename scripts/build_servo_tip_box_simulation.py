"""Build a self-contained native-mesh TB01 simulation and source-pinned report."""
import argparse
import base64
import json
from pathlib import Path
import subprocess
import zlib

import servo_tip_box_simulation as sim
import servo_tip_box as box
import build_servo_tip_box as native_builder
import tool_paths
from build_extraction_kit_station import verify_pins
from build_instrument_concepts import freecad_environment


def native_mesh(report_path,output,python):
    report_path=Path(report_path).resolve();report=json.loads(report_path.read_text())
    if not report['passed']or not report['cross_cad_checked']:raise ValueError('A passed cross-CAD report is required')
    verify_pins(report['source_files_sha256'])
    root=next((p for p in report_path.parents if(p/report['source']).exists()),None)
    if root is None:raise ValueError('Cannot resolve native build root')
    variant=sim.load()['variant'];case=next(c for c in report['cases']if c['id']==variant)
    cad=root/case['files']['freecad']
    if box.digest(cad)!=case['artifact_sha256']['freecad']:raise ValueError('Native CAD digest mismatch')
    output=Path(output).resolve();output.mkdir(parents=True,exist_ok=True)
    mesh=output/'mesh.json';record=output/'native-input.json'
    exporter=sim.ROOT/'scripts/export_servo_tip_box_simulation_freecad.py'
    inputs={'source_report':str(report_path),'source_report_sha256':box.digest(report_path),
            'native_cad':str(cad),'native_cad_sha256':box.digest(cad),
            'exporter_sha256':box.digest(exporter),'assembly_sha256':box.digest(box.SOURCE)}
    previous=json.loads(record.read_text())if record.exists()else {}
    if not(mesh.exists()and all(previous.get(k)==v for k,v in inputs.items())and previous.get('mesh_sha256')==box.digest(mesh)):
        subprocess.run([python,str(exporter),str(cad),str(mesh),'--variant',variant],check=True,cwd=sim.ROOT,env=freecad_environment(python))
    inputs['mesh_sha256']=box.digest(mesh);record.write_text(json.dumps(inputs,indent=2)+'\n')
    return mesh


def build(mesh_path,output,fragment=None):
    runtime=sim.compile();mesh_path=Path(mesh_path);mesh=json.loads(mesh_path.read_text())
    if mesh['assembly_source_sha256']!=box.digest(box.SOURCE)or mesh['variant']!=runtime['profile']['variant']:
        raise ValueError('Mesh/source/variant mismatch')
    if {b['id']for b in mesh['bodies']}!={b['id']for b in box.expanded(box.case_spec(box.load(),mesh['variant']),runtime['parameters'])['bodies']}:
        raise ValueError('Incomplete native device bodies')
    files={'template':sim.ROOT/'scripts/templates/servo_tip_box_simulation.html',
           'motion':sim.ROOT/'scripts/templates/quintic_motion.js',
           'controller':sim.ROOT/'scripts/servo_tip_box_simulation.js','view':sim.ROOT/'scripts/servo_tip_box_simulation_view.js'}
    payload={'runtime':runtime,'mesh':base64.b64encode(zlib.compress(mesh_path.read_bytes(),9)).decode()}
    html=files['template'].read_text().replace('__TB01_DATA__',json.dumps(payload,separators=(',',':')).replace('<','\\u003c'))
    for token,name in [('MOTION','motion'),('CONTROLLER','controller'),('VIEW','view')]:html=html.replace('__TB01_'+token+'__',files[name].read_text())
    if len(html.encode())>1_000_000:raise ValueError('Inline simulation exceeds 1 MB')
    output=Path(output);output.mkdir(parents=True,exist_ok=True)
    (output/'fragment.html').write_text(html)
    if fragment:
        Path(fragment).parent.mkdir(parents=True,exist_ok=True);Path(fragment).write_text(html)
    shell='''<!doctype html><html lang="de"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>TB01 · PoE-Simulation</title><style>
:root{--font-size-base:14px;--foreground:#243530;--background:#f5f6f2;--muted-foreground:#5b6b64;--viz-series-1:#648eae;--viz-series-2:#5c9b87;--destructive:#9c332b;--primary:#284b40;--primary-foreground:#fff;color-scheme:light dark}
body{background:var(--background);color:var(--foreground);font:400 14px/1.5 system-ui;margin:0 auto;padding:24px;max-width:900px}button,input,select{font:inherit}.btn,.form-select{border:1px solid #87978b;border-radius:6px;padding:8px 12px;background:var(--background);color:var(--foreground)}.btn:disabled{opacity:.5}.form-label{display:grid;gap:4px}.viz-row,.viz-controls{display:flex;flex-wrap:wrap;gap:12px;align-items:center}.viz-row{justify-content:space-between}.form-check{display:flex;align-items:center;gap:6px}.text-small{font-size:12px}.text-muted{color:var(--muted-foreground)}.text-destructive{color:var(--destructive)}.cursor-interaction{cursor:pointer}summary{cursor:pointer}details>div{margin-top:10px}
@media(prefers-color-scheme:dark){:root{--background:#18221f;--foreground:#e3eae5;--muted-foreground:#adbdb3;--viz-series-1:#83b3d3;--viz-series-2:#84c7ac;--destructive:#ffb1a3}}</style>'''
    (output/'index.html').write_text(shell+html+'</html>\n')
    sources=list(files.values())+sim.dependencies()+[Path(__file__),mesh_path,sim.ROOT/'scripts/export_servo_tip_box_simulation_freecad.py']
    sources += [sim.ROOT/name for name in native_builder.snapshot()]
    native_record=output/'native-input.json'
    if native_record.exists():sources.append(native_record)
    report={'passed':True,'source_sha256':{str(p.resolve().relative_to(sim.ROOT)):box.digest(p)for p in sources},
            'inline_bytes':len(html.encode()),'native_mesh_sha256':box.digest(mesh_path),'native_cad_sha256':mesh['native_sha256'],
            'motion_duration_s':runtime['motion_duration_s'],'qualification':runtime['profile']['qualification'],
            'scope':runtime['scope'],'outputs':{'fragment':str(output/'fragment.html'),'standalone':str(output/'index.html')}}
    report['native_input']=json.loads(native_record.read_text())if native_record.exists()else None
    (output/'build-report.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps({'passed':True,'inline_bytes':report['inline_bytes'],'motion_duration_s':report['motion_duration_s'],'output':str(output)},indent=2))
    return report


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--mesh',default='exports/tb01-simulation/mesh.json')
    parser.add_argument('--output',default='exports/tb01-simulation');parser.add_argument('--fragment')
    parser.add_argument('--cad-report');tool_paths.add_tool_arguments(parser)
    args=parser.parse_args()
    if args.cad_report:tool_paths.resolve_tool_arguments(parser,args,required={'freecad_python'})
    mesh=native_mesh(args.cad_report,args.output,args.freecad_python)if args.cad_report else args.mesh
    build(mesh,args.output,args.fragment)
