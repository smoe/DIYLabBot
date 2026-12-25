"""Stage both published walkthroughs with department or station displays."""
import argparse
from array import array
import gzip
import json
from pathlib import Path
import re
import shutil
import subprocess

import build_building_fleet_demo as fleet_view
import build_building_walkthrough as walkthrough
import build_department_monitor_wall_preview as preview
import build_station_monitor_preview as station_preview
import building_fleet_lab3003 as lab
import building_fleet_progressive_presentation as progressive
import department_monitor_walls as placement
from export_building_walkthrough_freecad import packed
from run_building_fleet_patrol import LIVE_VIEW
from work_order_sources import ROOT, SOURCE, load_definition


FLEET_DATA = re.compile(r'<script id="building-fleet-data" type="application/json">(.*?)</script>', re.DOTALL)
FLEET_STARTUP = '<script id="bf01-startup-display">'
OWN_SOURCES = (
    'model/department-monitor-walls.json', 'scripts/department_monitor_walls.py',
    'scripts/build_department_monitor_wall_preview.py', 'scripts/build_department_monitor_wall_pages.py',
    'scripts/building_walkthrough_viewer.html', 'scripts/build_building_walkthrough.py',
    'scripts/department_monitor_wall.js', 'scripts/build_department_order_browser.py',
    'scripts/building_fleet_progressive_presentation.py',
    'scripts/build_building_fleet_demo.py', 'scripts/building_fleet_live_view.js',
)
STATION_SOURCES = (
    'model/station-monitors.json', 'model/station-monitor-dna-order.json',
    'scripts/build_station_monitor_preview.py', 'scripts/station_monitor_geometry.py',
    'scripts/station_monitor_schedule.py', 'scripts/station_schedule_monitor.js',
)


def artifact(path):
    raw = Path(path).read_bytes()
    return {'bytes': len(raw), 'sha256': preview.sha256(raw)}


def checked_file(directory, name, reference):
    path = (directory / name).resolve()
    if not path.is_relative_to(directory.resolve()) or artifact(path) != {
            key: reference[key] for key in ('bytes', 'sha256')}:
        raise ValueError('Published artifact differs from its manifest: ' + name)
    return path


def json_file(path):
    return json.loads(Path(path).read_bytes())


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False)+'\n',
                    encoding='utf-8')


def _restore_fleet_scene(payload, base):
    """Unpack the complete visual world without resampling any source triangle."""
    initial = payload['scenes']['building']
    descriptor = payload['progressive_geometry']
    if descriptor['format'] != progressive.FORMAT or descriptor['initial_levels'] != ['EG']:
        raise ValueError('The checked fleet needs the original progressively loaded world')
    for ref in descriptor['assets'].values():
        checked_file(base, ref['url'], ref)
    pieces = [initial]
    for ref in descriptor['chunks']:
        path = checked_file(base, ref['url'], ref)
        expanded = gzip.decompress(path.read_bytes())
        piece = json.loads(expanded)
        if (len(expanded) != ref['decoded_bytes'] or piece['format'] != progressive.CHUNK
                or piece['scene_id'] != descriptor['scene_id'] or piece['level_id'] != ref['level_id']
                or piece['source_scene_sha256'] != descriptor['source_scene_sha256']
                or len(piece['groups']) != ref['group_count'] or piece['index_count'] != ref['index_count']):
            raise ValueError('Published visual partition differs from its declaration')
        pieces.append(piece)

    positions, normals, triangles = array('f'), array('f'), array('I')
    declared = {group['id']: group for group in initial['groups']}
    restored = {}
    for part in pieces:
        xyz = preview.unpack(part['positions_base64'], 'f')
        normal = preview.unpack(part['normals_base64'], 'f')
        indices = preview.unpack(part['indices_base64'], 'I')
        if (len(xyz) != 3*part['vertex_count'] or len(normal) != len(xyz)
                or len(indices) != part['index_count'] or (indices and max(indices) >= part['vertex_count'])):
            raise ValueError('Published partition buffer size or index range differs')
        starts_at, vertices = len(triangles), len(positions)//3
        positions.extend(xyz)
        normals.extend(normal)
        triangles.extend(vertices+index for index in indices)
        cursor = 0
        for group in sorted(part['groups'], key=lambda row: row['index_start']):
            if group.get('pending_geometry'):
                continue
            key, count = group['id'], group['index_count']
            known = declared.get(key, {})
            remove = {'index_start', 'index_count', 'pending_geometry', 'pending_index_count'}
            if (group['index_start'] != cursor or count <= 0 or count % 3 or key in restored
                    or known.get('pending_index_count', known.get('index_count')) != count
                    or {k: v for k, v in group.items() if k not in remove} !=
                       {k: v for k, v in known.items() if k not in remove}):
                raise ValueError('Visual partition differs from the original body manifest: '+key)
            restored[key] = {**group, 'index_start': starts_at+cursor}
            cursor += count
        if cursor != part['index_count']:
            raise ValueError('Visual partition omits source triangles')
    if (len(initial['groups']) != len(declared) or set(restored) != set(declared)
            or len(restored) != descriptor['full_group_count'] or len(triangles) != descriptor['full_index_count']):
        raise ValueError('The complete visual world must retain every body and triangle')
    return {**initial, 'groups': [restored[key] for key in declared],
            'positions_base64': packed(positions), 'normals_base64': packed(normals),
            'indices_base64': packed(triangles), 'vertex_count': len(positions)//3, 'index_count': len(triangles)}


def _with_walls(payload, definition, wall_profile, adapter):
    result = preview.attach(payload, definition, wall_profile)
    # The tab is a new destination. The existing default showcases each variant.
    for field in ('default_stop', 'default_stop_id'):
        if field in payload:
            result[field] = payload[field]
        else:
            result.pop(field, None)
    if adapter:
        result['department_order_browser'] = adapter
    return result


def _check_geometry_prefix(old, new):
    def groups(scene, count):
        retained = []
        for group in scene['groups'][:count]:
            if group.get('pending_geometry'):
                # Deferred bodies carry no triangles in the initial buffer.
                # Their placeholder offset follows its end as displays are added.
                if group['index_count'] or group['index_start'] != scene['index_count']:
                    raise ValueError('Invalid deferred body placeholder: ' + group['id'])
                group = {key: value for key, value in group.items() if key != 'index_start'}
            retained.append(group)
        return retained

    channels = ('positions_base64', 'normals_base64', 'indices_base64')
    count = len(old['groups'])
    if (groups(new, count) != groups(old, count)
            or any(not new[key].startswith(old[key]) for key in channels)):
        raise ValueError('Department overlay altered previously checked geometry')


def _check_retained_fleet_chunks(old, new, stage):
    new_chunks = {ref['level_id']: ref for ref in new['chunks']}
    for ref in old['chunks']:
        previous = json.loads(gzip.decompress((stage/ref['url']).read_bytes()))
        current = json.loads(gzip.decompress((stage/new_chunks[ref['level_id']]['url']).read_bytes()))
        _check_geometry_prefix(previous, current)


def _render_fleet(old_html, walk, fleet, stage):
    if (not fleet.get('live', {}).get('worker') or fleet['live']['vehicle_count'] != 6
            or 'program_gzip_base64' in fleet or 'experimental_preview' in fleet
            or not walk.get('lab3003_cf01_cycle') or old_html.count(FLEET_STARTUP) != 1):
        raise ValueError('Current combined six-vehicle live fleet with lab reservation required')
    prefix = old_html.split('</main>', 1)[1].split(FLEET_STARTUP, 1)[0].strip()
    if (not prefix.startswith('<script src="building_fleet_browser_transport.js?sha256=')
            or 'globalThis.__bf01EarlyTransport' not in prefix
            or prefix.count('</script>') != 2 or not prefix.endswith('</script>')):
        raise ValueError('Exact early fleet bootstrap required')
    for ref in fleet['live']['worker'].values():
        expected = ref['url'] if isinstance(ref, dict) else ref
        if expected not in prefix:
            raise ValueError('The live bootstrap and runtime bindings disagree')
    template = lab.viewer(walkthrough.TEMPLATE.read_text(encoding='utf-8'))
    normal = walkthrough.embed_html(template, walk)
    combined = fleet_view.opt_in_html(progressive.attach(normal), fleet, view=LIVE_VIEW, mount='BuildingFleetLiveView')
    if combined.count('</main>') != 1:
        raise ValueError('Expected a unique walkthrough loading panel')
    combined = combined.replace('</main>', '</main>'+prefix)
    if (json.loads(FLEET_DATA.search(combined)[1]) != fleet
            or 'href="../">Gebäuderundgang</a>' not in combined or 'reportLab3003Docked' not in combined):
        raise ValueError('Required fleet page links or combined-live rendering changed')
    (stage / 'index.html').write_text(combined, encoding='utf-8')


def _git_revision(source_commit):
    def git(*args):
        return subprocess.check_output(['git', *args], cwd=ROOT, text=True).strip()
    commit = git('rev-parse', '--verify', source_commit+'^{commit}')
    return commit, git('rev-parse', '--verify', commit+'^{tree}')


def build(base, output, source_commit, *, profile=SOURCE, wall_profile=placement.SOURCE, station_occupancy=False):
    from build_department_order_browser import build_assets, page_config

    base, output = Path(base).resolve(), Path(output).resolve()
    if not output.is_relative_to(ROOT / 'exports') or output == ROOT / 'exports' or output.exists():
        raise ValueError('Use a new staging directory under this project exports/')
    if output.is_relative_to(base):
        raise ValueError('Place staging outside of the published base')
    root_receipt, fleet_receipt = base/'site-manifest.json', base/'bf01/site-manifest.json'
    root_manifest, fleet_manifest = json_file(root_receipt), json_file(fleet_receipt)
    root_link = root_manifest['related_pages']['bf01']
    if (root_link['html'] != fleet_manifest['html'] or root_link['manifest_sha256'] != artifact(fleet_receipt)['sha256']
            or fleet_manifest['root_walkthrough']['html'] != root_manifest['html']
            or fleet_manifest['recording_fallback'] is not False):
        raise ValueError('Published root and combined live fleet manifests must cross-reference each other')
    root_html = checked_file(base, 'index.html', root_manifest['html'])
    fleet_html = checked_file(base/'bf01', 'index.html', fleet_manifest['html'])
    for name, ref in fleet_manifest['files'].items():
        checked_file(base/'bf01', name, ref)
    root_walk, _ = preview.checked_payload(root_html)
    fleet_walk, _ = preview.checked_payload(fleet_html)
    old_fleet = fleet_html.read_text(encoding='utf-8')
    match = FLEET_DATA.search(old_fleet)
    if match is None:
        raise ValueError('Missing source-bound fleet payload')
    fleet = json.loads(match[1])
    prior_descriptor = fleet_walk['progressive_geometry']
    fleet_initial = fleet_walk['scenes']['building']
    full_scene = _restore_fleet_scene(fleet_walk, base/'bf01')
    fleet_walk = {**fleet_walk, 'scenes': {'building': full_scene}}
    sha, tree = _git_revision(source_commit)
    stage = output/'site'
    shutil.copytree(base, stage, ignore=shutil.ignore_patterns('.git'))
    producer_files = OWN_SOURCES
    if station_occupancy:
        if not all(walk.get('department_monitor_walls') and walk.get('department_order_browser')
                   for walk in (root_walk, fleet_walk)):
            raise ValueError('Station occupancy requires the checked department displays on both pages')
        adapter = root_walk['department_order_browser']
        if fleet_walk['department_order_browser'] != page_config(adapter, prefix='../'):
            raise ValueError('Both pages must use the same department browser journal')
        profile_sources = adapter['sources']
        retained = {'model/department-monitor-walls.json', 'scripts/department_monitor_walls.py',
                    'scripts/build_department_order_browser.py'}
        producer_files = tuple(name for name in OWN_SOURCES if name not in retained) + STATION_SOURCES
        native = station_preview.attach(fleet_walk)
        cf01 = next((wall for wall in native['station_monitors'] if wall['station_id'] == 'CF01'), None)
        if not cf01 or cf01['schedule'] is None:
            raise ValueError('The fleet page needs the checked CF01 schedule as the shared demo plan')
        ordinary = station_preview.attach(root_walk, reference_schedule=cf01['schedule'])
    else:
        definition = load_definition(profile)
        profile_sources = definition['source_files_sha256']
        runtime = json_file(stage/'bf01/runtime-manifest.json')
        core_dir = 'bf01/'+runtime['python_core']['directory']
        adapter = build_assets(stage, profile, core_dir=core_dir)
        ordinary = _with_walls(root_walk, definition, wall_profile, adapter)
        native = _with_walls(fleet_walk, definition, wall_profile, page_config(adapter, prefix='../'))
    sources = {name: artifact(ROOT/name)['sha256'] for name in producer_files}
    if station_occupancy:
        for walk in (ordinary, native):
            walk['source_files_sha256'] = {**walk['source_files_sha256'], **sources}
    prepared = progressive.derive(native, stage/'bf01', world_report_sha256=prior_descriptor['world_report_sha256'])
    _check_geometry_prefix(root_walk['scenes']['building'], ordinary['scenes']['building'])
    _check_geometry_prefix(fleet_initial, prepared['scenes']['building'])
    _check_retained_fleet_chunks(prior_descriptor, prepared['progressive_geometry'], stage/'bf01')
    (stage/'index.html').write_text(walkthrough.embed_html(walkthrough.TEMPLATE.read_text(encoding='utf-8'), ordinary),
                                 encoding='utf-8')
    _render_fleet(old_fleet, prepared, fleet, stage/'bf01')
    for name, ref in fleet_manifest['files'].items():
        if name != 'index.html':
            checked_file(stage/'bf01', name, ref)
    if ordinary['default_stop'] != root_walk['default_stop'] or prepared['default_stop'] != fleet_walk['default_stop']:
        raise ValueError('The existing public walkthrough start points must be retained')

    release = 'station-occupancy' if station_occupancy else 'department-work-orders'
    evidence = stage/'evidence'/(release+'-'+sha[:12])
    evidence.mkdir(parents=True)
    shutil.copy2(root_receipt, evidence/'previous-root-manifest.json')
    shutil.copy2(fleet_receipt, evidence/'previous-bf01-manifest.json')
    proof = {
        'format': 'solidcraftbot.'+release+'-pages/1', 'source_commit': sha, 'source_tree': tree,
        'base': {'walkthrough': root_manifest['html'], 'bf01': fleet_manifest['html'],
                 'fleet_native_world_sha256': prior_descriptor['world_report_sha256'],
                 'fleet_presentation_sha256': prior_descriptor['source_scene_sha256']},
        'html': {name: artifact(stage/name) for name in ('index.html', 'bf01/index.html')},
        'sources': sources,
        'profile_sources_sha256': profile_sources,
        'runtime_assets': adapter,
        'placement': ordinary['department_monitor_walls'],
        'fleet_presentation': prepared['progressive_geometry'],
        'preserved': {'fleet_runtime': True, 'fleet_live_payload': True, 'native_triangles': True,
                      'default_viewpoints': True},
        'scope': 'Department display overlay in both walkthroughs, preserving existing live fleet inputs and navigation.',
    }
    if station_occupancy:
        proof['scope'] = 'Station displays and department shortcut in both walkthroughs, with the CF01 reference plan in the ordinary walkthrough.'
        proof['station_monitors'] = {'walkthrough': ordinary['station_monitors'],
                                     'bf01': native['station_monitors']}
    else:
        proof['wall_profile_sha256'] = artifact(wall_profile)['sha256']
    proof_path = evidence/'release.json'
    write_json(proof_path, proof)
    proof_ref = {'path': proof_path.relative_to(stage).as_posix(), **artifact(proof_path)}
    overlay_sources = {**proof['profile_sources_sha256'], **proof['sources']}
    publication_field = 'station_occupancy' if station_occupancy else 'department_work_orders'
    root_manifest.update(source_commit=sha, source_tree=tree, html=proof['html']['index.html'],
                         integrated_commit=sha, previous_pages_commit=_git_pages_base(base),
                         export_revision=release+'-pages')
    root_manifest[publication_field] = proof_ref
    root_manifest['source_files_sha256'].update(overlay_sources)
    root_manifest['current_renderer_sources_sha256'].update(proof['sources'])
    fleet_manifest.update(source_commit=sha, source_tree=tree, html=proof['html']['bf01/index.html'])
    fleet_manifest[publication_field] = {**proof_ref, 'path': '../'+proof_ref['path']}
    fleet_manifest['source_files_sha256'].update(overlay_sources)
    fleet_manifest['root_walkthrough'].update(html=root_manifest['html'], source_commit=sha, source_tree=tree)
    for path in (stage/'bf01/geometry').rglob('*'):
        if path.is_file():
            fleet_manifest['files'][path.relative_to(stage/'bf01').as_posix()] = artifact(path)
    fleet_manifest['files']['index.html'] = fleet_manifest['html']
    write_json(stage/'bf01/site-manifest.json', fleet_manifest)
    root_manifest['related_pages']['bf01'].update(
        html=fleet_manifest['html'], manifest_sha256=artifact(stage/'bf01/site-manifest.json')['sha256'],
        source_commit=sha, source_tree=tree)
    write_json(stage/'site-manifest.json', root_manifest)
    return stage


def _git_pages_base(base):
    return subprocess.check_output(['git', 'rev-parse', '--verify', 'HEAD'], cwd=base, text=True).strip()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', type=Path, required=True, help='Checked Pages worktree')
    parser.add_argument('--out', type=Path, required=True, help='New staging directory under exports/')
    parser.add_argument('--source-commit', default='HEAD')
    parser.add_argument('--profile', type=Path, default=SOURCE)
    parser.add_argument('--wall-profile', type=Path, default=placement.SOURCE)
    parser.add_argument('--station-occupancy', action='store_true',
                        help='Add station occupancy to a checked Pages snapshot with department walls')
    args = parser.parse_args()
    print(build(args.base, args.out, args.source_commit, profile=args.profile, wall_profile=args.wall_profile,
                station_occupancy=args.station_occupancy))


if __name__ == '__main__':
    main()
