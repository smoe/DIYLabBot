"""Attach department displays to a checked standalone building walkthrough."""
from array import array
import argparse
import base64
import hashlib
import json
from pathlib import Path
import re
import sys

from build_building_walkthrough import TEMPLATE, embed_html
import department_monitor_walls as placement
from export_building_walkthrough_freecad import MeshBuilder, packed
from work_order_sources import ROOT, SOURCE, load_definition


DATA = re.compile(r'<script id="walkthrough-data" type="application/json">(.*?)</script>', re.DOTALL)
BOX_TRIANGLES = (
    (0, 2, 1), (0, 3, 2), (4, 5, 6), (4, 6, 7),
    (0, 1, 5), (0, 5, 4), (1, 2, 6), (1, 6, 5),
    (2, 3, 7), (2, 7, 6), (3, 0, 4), (3, 4, 7),
)
ROUTINE_TEXT = {
    'release_rack': ('Rack freigeben',
        'Die Quelle prüft den Quellplatz und gibt das geschlossene Testrack mit seinem Inhaltsmanifest frei.'),
    'transfer_rack': ('Rack transportieren',
        'Der Auftrag sichert den Zielplatz und weist den Kurier zu. Abholung und Ablieferung werden getrennt quittiert.'),
    'accept_rack': ('Rack annehmen',
        'Die Zielstelle bestätigt Rack, Zielplatz und Inhaltsmanifest anhand des Transportbelegs.'),
    'human_station_work': ('Menschliche Bearbeitung',
        'Die Station bestätigt Annahme, Beginn und Abschluss. Anschließend übernimmt der Abholtransport dasselbe Rack.'),
}


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def checked_payload(path):
    path = Path(path).resolve()
    actual = path.read_bytes()
    receipt = path.parent / 'site-manifest.json'
    if receipt.is_file():
        expected = json.loads(receipt.read_bytes())['html']['sha256']
    else:
        receipt = path.parent / 'build-report.json'
        if receipt.is_file():
            expected = json.loads(receipt.read_bytes())['artifact_sha256']['html']
        else:
            receipt = path.parent / 'preview-report.json'
            preview = json.loads(receipt.read_bytes())
            if preview.get('passed') is not True:
                raise ValueError('A successful walkthrough preview report is required')
            expected = preview['html_sha256']
    if sha256(actual) != expected:
        raise ValueError('Walkthrough HTML differs from its checked export')
    data = DATA.search(actual.decode('utf-8'))
    if data is None:
        raise ValueError('A standalone walkthrough with embedded building geometry is required')
    return json.loads(data[1]), expected


def unpack(encoded, kind):
    values = array(kind)
    values.frombytes(base64.b64decode(encoded, validate=True))
    if sys.byteorder != 'little':
        values.byteswap()
    return values


def _covers_mount(point, group, positions, indices):
    """Check that the mount point lies on a triangle of the exported wall."""
    start = group['index_start']
    for index in range(start, start + group['index_count'], 3):
        a, b, c = (positions[3 * k:3 * k + 3] for k in indices[index:index + 3])
        u = [y - x for x, y in zip(a, b)]
        v = [y - x for x, y in zip(a, c)]
        w = [y - x for x, y in zip(a, point)]
        uu, vv, uv, wu, wv = (sum(p * q for p, q in zip(x, y))
                               for x, y in ((u, u), (v, v), (u, v), (w, u), (w, v)))
        denominator = uu * vv - uv * uv
        if denominator <= 0:
            continue
        s, t = (wu * vv - wv * uv) / denominator, (wv * uu - wu * uv) / denominator
        if min(s, t, 1 - s - t) >= -1e-6 and max(abs(w[k] - s*u[k] - t*v[k]) for k in range(3)) < .02:
            return True
    return False


def _overlap(a, b):
    return all(min(a['max'][i], b['max'][i]) - max(a['min'][i], b['min'][i]) > .02
               for i in range(3))


def append_display_mesh(scene, walls, *, role='department_monitor', mounted_count=0):
    count_key = role + '_body_count'
    if scene.get(count_key, 0) != mounted_count:
        raise ValueError('The base walkthrough already contains these monitors')
    if (scene.get('coordinate_frame'), scene.get('units'), scene.get('up_axis'),
            scene.get('handedness')) != ('building_presentation', 'mm', 'Z', 'right'):
        raise ValueError('Building presentation coordinates in millimetres are required')
    positions = unpack(scene['positions_base64'], 'f')
    indices = unpack(scene['indices_base64'], 'I')
    native = {group['id']: group for group in scene['groups']}
    mesh = MeshBuilder()
    case_style = {'color': [.1, .16, .18], 'opacity': 1.}
    screen_style = {'color': [.05, .11, .11], 'opacity': 1.}
    for wall in walls:
        support = native.get(wall['wall_body_id'])
        if support is None or support['level_id'] != wall['level_id']:
            raise ValueError('Selected wall has no matching exported mounting surface: ' + wall['wall_id'])
        for monitor in wall['monitors']:
            fields = {'role': role, 'level_id': wall['level_id'], 'instance_id': monitor['id']}
            frame = monitor['screen_frame']
            normal = frame['normal']
            for point in monitor['case_vertices_mm']:
                depth = sum((point[i] - wall['wall_face_mm'][i]) * normal[i] for i in range(3))
                foot = [point[i] - depth*normal[i] for i in range(3)]
                if not _covers_mount(foot, support, positions, indices):
                    raise ValueError('Selected wall lacks coverage behind monitor: ' + monitor['id'])
            for group in scene['groups']:
                if group['id'] != support['id'] and _overlap(monitor['case_bounds_mm'], group['bounds_mm']):
                    raise ValueError('Monitor case overlaps an exported body bound: ' + group['id'])
            mesh.add(monitor['case_body_id'], monitor['case_vertices_mm'], BOX_TRIANGLES, case_style, **fields)
            quad = [[origin + x * frame['width_mm'] * right/2 + y * frame['height_mm'] * up/2
                     for origin, right, up in zip(frame['origin_mm'], frame['x_axis'], frame['y_axis'])]
                    for x, y in ((-1,-1), (1,-1), (1,1), (-1,1))]
            mesh.add(monitor['screen_body_id'], quad, ((0,1,2), (0,2,3)), screen_style, **fields)
    if any(group['id'] in native for group in mesh.groups):
        raise ValueError('Department display identities must be distinct from native body IDs')
    positions.extend(mesh.positions)
    normals = unpack(scene['normals_base64'], 'f')
    normals.extend(mesh.normals)
    indices.extend(index + scene['vertex_count'] for index in mesh.indices)
    groups = [{**group, 'index_start': group['index_start'] + scene['index_count']} for group in mesh.groups]
    return {**scene, 'positions_base64': packed(positions), 'normals_base64': packed(normals),
            'indices_base64': packed(indices), 'groups': [*scene['groups'], *groups],
            'vertex_count': len(positions)//3, 'index_count': len(indices),
            count_key: mounted_count + len(groups)}


def attach(payload, definition, wall_profile):
    reference = payload['scene_sources']['building']
    source = (ROOT / reference['source']).resolve()
    if not source.is_relative_to(ROOT):
        raise ValueError('A project building source is required')
    stack = json.loads(source.read_bytes())
    floorplan = stack['sources']['floorplan']
    if payload['source_files_sha256'].get(floorplan['source']) != floorplan['source_sha256']:
        raise ValueError('The base walkthrough and mounting must use the same floorplan')
    walls = placement.compile_walls(definition, building_source=source, source=wall_profile)
    if not walls:
        raise ValueError('Assign at least one department monitor wall in the model')
    mounted = {wall['id']: wall for wall in payload.get('department_monitor_walls', [])}
    placements = {wall['id']: wall for wall in walls}
    native_ids = {row['id'] for row in payload['scenes']['building']['groups']}
    for identity, previous in mounted.items():
        geometry = {key: value for key, value in previous.items() if key not in ('floor_label', 'routines')}
        if geometry != placements.get(identity):
            raise ValueError('Existing monitor geometry needs its original mounting: ' + identity)
        if any(monitor[key] not in native_ids for monitor in previous['monitors']
               for key in ('case_body_id', 'screen_body_id')):
            raise ValueError('Existing mounted monitor bodies are missing: ' + identity)
    levels = {level['id']: level['label'] for level in payload['levels']}
    stops = []
    for wall in walls:
        wall['floor_label'] = levels[wall['level_id']]
        wall['routines'] = [
            {'id': routine['id'], 'version': routine['version'],
             'label': ROUTINE_TEXT[routine['implementation']][0],
             'description': ROUTINE_TEXT[routine['implementation']][1]}
            for routine in definition['routines'] if routine['department_id'] == wall['department_id']
        ]
        suffix = ' · Arbeitsstation' if wall.get('station_id') else ' · Monitorwand'
        stops.append({'id': wall['id'], 'label': wall['label'] + suffix,
                      'scene': 'building', 'level_id': wall['level_id'], **wall['viewpoint']})
    additional = [wall for wall in walls if wall['id'] not in mounted]
    mounted_count = 2 * sum(len(wall['monitors']) for wall in mounted.values())
    scene = append_display_mesh(payload['scenes']['building'], additional, mounted_count=mounted_count)
    stop_ids = {row['id'] for row in stops}
    retained_stops = [row for row in payload['stops'] if row['id'] not in stop_ids]
    return {**payload, 'scenes': {**payload['scenes'], 'building': scene},
            'department_monitor_walls': walls, 'stops': [*retained_stops, *stops],
            'default_stop_id': stops[0]['id']}


def build(base_html, output, profile=SOURCE, wall_profile=placement.SOURCE):
    output = Path(output).resolve()
    if not output.is_relative_to(ROOT / 'exports') or output == ROOT / 'exports' or output.exists():
        raise ValueError('Use a new output directory under this project exports/')
    payload, base_sha256 = checked_payload(base_html)
    definition = load_definition(profile)
    expanded = attach(payload, definition, wall_profile)
    # The standalone preview uses the loopback journal, even when its model
    # was taken from a checked public page with a browser-worker binding.
    expanded.pop('department_order_browser', None)
    html = embed_html(TEMPLATE.read_text(encoding='utf-8'), expanded).encode()
    output.mkdir(parents=True)
    index = output / 'index.html'
    index.write_bytes(html)
    proof = {'format': 'solidcraftbot.department-wall-preview/1',
             'base_html_sha256': base_sha256, 'preview_html_sha256': sha256(html),
             'wall_profile_sha256': sha256(Path(wall_profile).read_bytes()),
             'work_order_profile_sha256': definition['source_files_sha256'][definition['source']],
             'walls': expanded['department_monitor_walls'],
             'retained_native_bodies': payload['scenes']['building']['native_body_count'],
             'display_overlay_bodies': expanded['scenes']['building']['department_monitor_body_count']}
    (output / 'placement-report.json').write_text(json.dumps(proof, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    return index


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base-html', type=Path, required=True)
    parser.add_argument('--output-dir', type=Path, required=True)
    parser.add_argument('--profile', type=Path, default=SOURCE)
    parser.add_argument('--wall-profile', type=Path, default=placement.SOURCE)
    args = parser.parse_args()
    print(build(args.base_html, args.output_dir, args.profile, args.wall_profile))


if __name__ == '__main__':
    main()
