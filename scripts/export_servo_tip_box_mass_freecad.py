"""Extract closed-pose volume, centroid and central inertia from pinned TB01 CAD."""
import argparse
import json
from pathlib import Path
import sys

import FreeCAD as App
import Part
import servo_tip_box as box
from build_extraction_kit_station import verify_pins
sys.path.insert(0,str(box.ROOT/'scripts/freecad'))
import solidcraftbot_freecad as native


def matrix(rows):
    return App.Matrix(*[value for row in rows for value in row])


def properties(shape):
    solids=shape.Solids;volume=sum(s.Volume for s in solids)
    if volume<=0 or abs(volume-shape.Volume)>1e-6:raise ValueError('Positive solid volume required')
    center=[sum(s.Volume*list(s.CenterOfMass)[i]for s in solids)/volume for i in range(3)]
    tensor=[[0.0]*3 for _ in range(3)]
    for solid in solids:
        delta=[list(solid.CenterOfMass)[i]-center[i]for i in range(3)];d2=sum(d*d for d in delta)
        own=solid.MatrixOfInertia
        for i in range(3):
            for j in range(3):tensor[i][j]+=getattr(own,f'A{i+1}{j+1}')+solid.Volume*((d2 if i==j else 0)-delta[i]*delta[j])
    return volume,center,[[v/volume for v in row]for row in tensor]


def extract(report_path,output):
    report_path=Path(report_path).resolve();report=json.loads(report_path.read_text())
    if not report['passed'] or not report['cross_cad_checked']:raise ValueError('Passed cross-CAD report required')
    verify_pins(report['source_files_sha256'])
    root=next(p for p in report_path.parents if(p/report['source']).exists())
    # Validate units and the central-inertia convention against an analytic box.
    probe=Part.makeBox(2,4,6);inertia=probe.MatrixOfInertia
    assert abs(inertia.A11/probe.Volume-(4**2+6**2)/12)<1e-10
    assert abs(inertia.A22/probe.Volume-(2**2+6**2)/12)<1e-10
    shifted=probe.copy();shifted.translate(App.Vector(10,0,0))
    volume,center,tensor=properties(Part.makeCompound([probe,shifted]))
    assert abs(volume-96)<1e-10 and abs(center[0]-6)<1e-10
    assert abs(tensor[1][1]-((2**2+6**2)/12+25))<1e-10
    cases=[]
    for case in report['cases']:
        cad=root/case['files']['freecad']
        if box.digest(cad)!=case['artifact_sha256']['freecad']:raise ValueError('Native file changed')
        spec=box.case_spec(box.load(),case['id']);p=box.parameters(spec);source=box.expanded(spec,p)
        doc=App.openDocument(str(cad));objects={o.SourceBody:o for o in doc.Objects if 'SourceBody'in o.PropertiesList}
        if set(objects)!={b['id']for b in source['bodies']}:raise ValueError('Incomplete native bodies')
        before={j['id']:getattr(doc.Controller,j['id']).Value for j in source['joints']}
        closed=box.pose(spec,p,'closed');rows=[]
        for body in source['bodies']:
            component=body['component'];shape=native.world_shape(objects[body['id']]).copy()
            delta=matrix(box.matrix(source,component,p,closed)).multiply(matrix(box.matrix(source,component,p,before)).inverse())
            shape.transformShape(delta)
            volume,center,tensor=properties(shape)
            rows.append({'id':body['id'],'component':component,'volume_mm3':volume,
                         'center_mm':center,'central_inertia_per_mass_mm2':tensor})
        App.closeDocument(doc.Name)
        cases.append({'id':case['id'],'native_cad':case['files']['freecad'],
                      'native_sha256':box.digest(cad),'bodies':rows})
    verify_pins(report['source_files_sha256'])
    result={'format':'solidcraftbot.tb01-mass-properties/1','assembly_sha256':box.digest(box.SOURCE),
            'native_report':str(report_path),'native_report_sha256':box.digest(report_path),
            'extractor_sha256':box.digest(Path(__file__)),'cases':cases,
            'scope':'Native uniform-solid centroids and central inertia per unit mass in the closed world frame. Not measured material properties.'}
    output=Path(output);output.parent.mkdir(parents=True,exist_ok=True);output.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({'passed':True,'variants':[c['id']for c in cases],'output':str(output)}),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('report',type=Path)
    parser.add_argument('--output',type=Path,required=True);args=parser.parse_args();extract(args.report,args.output)
