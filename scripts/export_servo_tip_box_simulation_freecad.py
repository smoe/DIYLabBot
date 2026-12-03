"""Tessellate verified native TB01 bodies; do not rebuild or invent device geometry."""
import argparse
import json
from pathlib import Path
import sys

import FreeCAD as App
import servo_tip_box as box
sys.path.insert(0,str(box.ROOT/'scripts/freecad'))
import solidcraftbot_freecad as native


def export(cad,output,variant):
    spec=box.case_spec(box.load(),variant);p=box.parameters(spec);source=box.expanded(spec,p)
    doc=App.openDocument(str(cad));objects={o.SourceBody:o for o in doc.Objects if 'SourceBody'in o.PropertiesList}
    assert set(objects)=={b['id']for b in source['bodies']}
    before={j['id']:getattr(doc.Controller,j['id']).Value for j in source['joints']}
    closed=box.pose(spec,p,'closed');bodies=[]
    for body in source['bodies']:
        obj=objects[body['id']];shape=native.world_shape(obj)
        vertices,faces=shape.tessellate(.35)
        positions=[box.pose_change_point(source,body['component'],list(v),p,before,closed)for v in vertices]
        bodies.append({'id':body['id'],'component':body['component'],'appearance':body['appearance'],
            'vertices':[[round(v,4)for v in point]for point in positions],
            'faces':[list(face)for face in faces]})
    App.closeDocument(doc.Name)
    data={'format':'solidcraftbot.tb01-visual-mesh/1','assembly_source_sha256':box.digest(box.SOURCE),
          'variant':variant,'native_sha256':box.digest(cad),'linear_deflection_mm':.35,'bodies':bodies}
    output.parent.mkdir(parents=True,exist_ok=True)
    output.write_text(json.dumps(data,separators=(',',':'))+'\n')
    print(json.dumps({'bodies':len(bodies),'triangles':sum(len(b['faces'])for b in bodies),'bytes':output.stat().st_size}),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('cad',type=Path);parser.add_argument('output',type=Path)
    parser.add_argument('--variant',default='tip_200_ul')
    args=parser.parse_args();export(args.cad,args.output,args.variant)
