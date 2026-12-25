"""Probe positive pin retention and released passage using verified native solids."""
import argparse
import json
from pathlib import Path
import sys

import FreeCAD as App
import servo_tip_box as box
from build_extraction_kit_station import verify_pins
sys.path.insert(0,str(box.ROOT/'scripts/freecad'))
import solidcraftbot_freecad as native


def check(report_path,variant,output):
    report_path=Path(report_path).resolve();report=json.loads(report_path.read_text())
    if not report['passed']or not report['cross_cad_checked']:raise ValueError('Passed cross-CAD report required')
    verify_pins(report['source_files_sha256'])
    root=next(p for p in report_path.parents if(p/report['source']).exists())
    case=next(c for c in report['cases']if c['id']==variant);cad=root/case['files']['freecad']
    if box.digest(cad)!=case['artifact_sha256']['freecad']:raise ValueError('Native file changed')
    spec=box.case_spec(box.load(),variant);p=box.parameters(spec)
    doc=App.openDocument(str(cad));bodies={o.SourceBody:o for o in doc.Objects if 'SourceBody'in o.PropertiesList}
    if doc.Controller.ReleaseScrew.Value!=0 or doc.Controller.CassetteSlide.Value!=0:raise ValueError('Retained baseline required')
    pin=native.world_shape(bodies['CaptiveScrew']);fixed=native.world_shape(bodies['Box'])
    housing=native.world_shape(bodies['CassetteHousing'])
    def moved(shape,delta):
        result=shape.copy();result.translate(App.Vector(*delta));return result
    checks=[
        {'id':'retained_pin_blocks_withdrawal','probe_translation_mm':[-1,0,0],
         'intersection_mm3':moved(pin,[-1,0,0]).common(fixed).Volume,'expect':'positive_intersection'},
        {'id':'released_pin_passes_fixed_rail','probe_translation_mm':[-1,p['releaseTravel'],0],
         'intersection_mm3':moved(pin,[-1,p['releaseTravel'],0]).common(fixed).Volume,'expect':'no_intersection'},
        {'id':'collar_blocks_pin_loss','probe_translation_mm':[0,p['releaseTravel']+1,0],
         'intersection_mm3':moved(pin,[0,p['releaseTravel']+1,0]).common(housing).Volume,'expect':'positive_intersection'}]
    for row in checks:row['passed']=row['intersection_mm3']>1e-4 if row['expect']=='positive_intersection'else row['intersection_mm3']<1e-6
    App.closeDocument(doc.Name)
    result={'passed':all(c['passed']for c in checks),'variant':variant,'checks':checks,
            'source_sha256':box.digest(box.SOURCE),'checker_sha256':box.digest(Path(__file__)),
            'input_report_sha256':box.digest(report_path),'native_cad_sha256':box.digest(cad),
            'scope':'Isolated pin versus fixed shoe and housing. Deliberately forbidden probe translations demonstrate geometric stops, not load capacity, magnetic force, ergonomic or cyclic qualification.'}
    Path(output).parent.mkdir(parents=True,exist_ok=True);Path(output).write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result),flush=True)
    if not result['passed']:raise AssertionError('Native retention probes failed')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('report',type=Path)
    parser.add_argument('--variant',default='tip_200_ul');parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args();check(args.report,args.variant,args.output)
