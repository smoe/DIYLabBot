"""Export the checked parked PS01 station in its own worktop coordinates."""
import argparse
import json
from pathlib import Path

import FreeCAD as App
import MeshPart

from export_building_walkthrough_freecad import MeshBuilder, digest, native_face_mesh, native_styles, project_path, verify_pins


FORMAT = 'solidcraftbot.ps01-walkthrough-mesh/1'
# Keep the parked overlay compact enough for the building viewer. Native
# bounds and the parked-pose report still come from the original solids.
DEFLECTION_MM = 2.5
ANGULAR_DEFLECTION_RAD = 1.25


def export(report_path, output):
    report_path = project_path(report_path)
    report = json.loads(report_path.read_bytes())
    if report['format'] != 'solidcraftbot.pipetting-station-build/1' or report['passed'] is not True:
        raise ValueError('A successful PS01 native build is required')
    verify_pins(report['source_files_sha256'])
    files = {}
    for name in ('PS01.FCStd', 'freecad-report.json'):
        pin = report['files'][name]
        path = project_path(pin['path'])
        if digest(path) != pin['sha256'] or path.parent != report_path.parent:
            raise ValueError('PS01 native artifact differs from its build report: ' + name)
        files[name] = path
    native = json.loads(files['freecad-report.json'].read_bytes())
    if not (native['passed'] and native['parked_pose_interference']['passed'] and native['reopened_valid']):
        raise ValueError('The current PS01 parked pose must be checked')
    doc = App.openDocument(str(files['PS01.FCStd']))
    builder = MeshBuilder()
    styles = native_styles(files['PS01.FCStd'])
    present = set()
    try:
        for obj in doc.Objects:
            name = getattr(obj, 'SourceBody', None)
            if not name:
                continue
            if name in present:
                raise ValueError('Duplicate PS01 native part: ' + name)
            present.add(name)
            if 'Forecast.' in name:
                continue
            bounds = native['bodies'][name]['bbox']
            vertices, faces, normals = native_face_mesh(obj.Shape, DEFLECTION_MM, ANGULAR_DEFLECTION_RAD, MeshPart)
            builder.add(name, vertices, faces, styles[name], role='ps01_parked_body', bbox=bounds, normals=normals)
    finally:
        App.closeDocument(doc.Name)
    if present != native['bodies'].keys():
        raise ValueError('PS01 geometry differs from the checked part list')
    pins = dict(report['source_files_sha256'])
    for path in (Path(__file__), report_path, *files.values()):
        pins[path.relative_to(project_path('.')).as_posix()] = digest(path)
    verify_pins(pins)
    output = project_path(output)
    with output.open('x', encoding='utf-8') as stream:
        json.dump({'format': FORMAT, 'passed': True, 'source_files_sha256': pins,
                   'deflection_mm': DEFLECTION_MM, 'angular_deflection_rad': ANGULAR_DEFLECTION_RAD,
                   'mesh': builder.result()}, stream,
                  ensure_ascii=False, separators=(',', ':'), allow_nan=False)
    print(output)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--build-report', required=True, type=Path)
    parser.add_argument('--out', required=True, type=Path)
    args = parser.parse_args()
    export(args.build_report, args.out)
