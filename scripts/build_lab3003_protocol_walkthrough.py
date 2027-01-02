"""Bind the managed synthetic transport protocol to a checked walkthrough snapshot."""
import argparse
import json
from pathlib import Path
import shutil

import build_building_walkthrough as browser
from build_department_monitor_wall_pages import (FLEET_DATA, _render_fleet, _restore_fleet_scene,
                                                 artifact, checked_file, json_file, write_json)
from build_department_monitor_wall_preview import checked_payload
from build_department_order_browser import build_assets, page_config
from building_fleet_lab3003 import compose_lab, replace_lab_rows
from lab3003_cf01_cycle import compile_cycle
from lab3003_orders import fleet_checkpoints, load_fleet_protocol, load_protocol
from station_monitor_schedule import validate_schedule

ROOT = browser.ROOT
PRODUCERS = (
    'build_lab3003_protocol_walkthrough.py', 'build_building_walkthrough.py',
    'building_walkthrough_viewer.html', 'department_monitor_wall.js', 'walkthrough_lab3003_cf01.js',
    'walkthrough_tr01_lap.js', 'building_fleet_lab3003.py', 'build_department_monitor_wall_pages.py',
    'build_department_order_browser.py', 'build_lab3003_tr01_walkthrough.py',
    'lab3003_orders.py', 'department_order_browser.py',
)


def validate_trace(definition, donor):
    """Match the current simulator trace against the exact saved display tracks."""
    station, lap = donor['lab3003_cf01_cycle'], donor['tr01_lap']
    arm = station['arm_motion']
    route = definition['sources']['lap']
    if (station.get('synthetic') is not True or station.get('hardware_qualified') is not False
            or station.get('arm_motion_checked') is not True or not station.get('docked_start')
            or not lap.get('half_turn') or lap.get('autoplay') is not False
            or lap['minimum_clearance_mm'] < 15 or not lap.get('route_certificate_sha256')
            or donor['source_files_sha256'].get(route['source']) != route['source_sha256']
            or not all(arm.get(key) for key in ('program_sha256', 'collision_report_sha256', 'native_report_sha256'))):
        raise ValueError('A source-bound, complete two-way display with a covered return lap is required')
    trace = compile_cycle(arm_paths=arm['samples'], return_paths=arm['return_samples'],
                          keep_lid_open=station.get('open_lid_indexing', False))
    for key in ('steps', 'duration_s', 'spin_started_s', 'stopped_s', 'brake_started_s', 'transport_ready_s'):
        if trace[key] != station[key]:
            raise ValueError('The current synthetic protocol and archived playback differ at ' + key)
    for key in ('samples', 'return_samples'):
        for original, display in zip(trace[key], station[key], strict=True):
            if any(display.get(k) != v for k, v in original.items() if k not in ('points', 'jaw_points')):
                raise ValueError('The displayed transfer differs from the simulated handoff')
    if ([row['id'] for row in station['samples']] != definition['tube_ids']
            or any(row['carrier_body_id'] not in lap['body_ids']
                   or not row['carrier_body_id'].endswith('_' + row['id']) for row in station['samples'])):
        raise ValueError('The transport protocol requires the original cassette identities')
    return trace['source_files_sha256']


def attach_l01_fleet(payload):
    """Bind the complete local proof set and display to the same IEGT definition."""
    import l01_independent_fleet
    import walkthrough_l01_fleet
    from walkthrough_l01_doors import door_intervals
    from walkthrough_l01_fleet_scene import scene_binding

    program = l01_independent_fleet.validated()
    definition = load_fleet_protocol()
    definition['checkpoints_s'] = fleet_checkpoints(definition, program)
    preview = walkthrough_l01_fleet.checked_preview()
    display = walkthrough_l01_fleet.playback(preview, program)
    binding = scene_binding(payload, preview, program)
    intervals = door_intervals(payload, program, binding['room_to_world'], binding['island_transform'])
    payload['l01_fleet'] = {**display, 'binding': binding, 'protocol': definition,
                            'door_intervals_s': intervals}
    return {
        'protocol': definition, 'program_sha256': program['program_sha256'],
        'source_files_sha256': browser.merge_pins(program['source_files_sha256'], display['preview_sources_sha256']),
        'duration_s': program['duration_s'], 'playback_rate': 1,
        'standalone_clearance': program['clearance_summary'],
        'room_to_world': binding['room_to_world'], 'metric_registration_qualified': False,
        'display_checks': binding['display_checks'],
        'replaced_body_ids': binding['replaced_body_ids'], 'door_intervals_s': intervals,
        'producers': {name: artifact(ROOT / 'scripts' / name)['sha256'] for name in (
            *walkthrough_l01_fleet.PRODUCERS, 'walkthrough_l01_fleet_scene.py', 'walkthrough_l01_doors.py',
            'walkthrough_l01_protocol.js')},
    }


def build(base, output, *, include_fleet=True):
    """Keep one building and bind the archived CF01 and checked L01 views to its orders."""
    base, output = base.resolve(), output.resolve()
    if (not output.is_relative_to(ROOT / 'exports') or output.exists()
            or output.is_relative_to(base)):
        raise ValueError('Use a new preview directory under exports/ outside the input snapshot')
    fleet = base / 'bf01'
    main_manifest = json_file(base / 'site-manifest.json')
    fleet_manifest = json_file(fleet / 'site-manifest.json')
    related = main_manifest['related_pages']['bf01']
    if (related['manifest_sha256'] != artifact(fleet / 'site-manifest.json')['sha256']
            or related['html'] != fleet_manifest['html']
            or related['source_commit'] != fleet_manifest['source_commit']):
        raise ValueError('The ordinary walkthrough must identify this exact fleet snapshot')
    ordinary, main_sha = checked_payload(base / 'index.html')
    donor, fleet_sha = checked_payload(fleet / 'index.html')
    definition = load_protocol()
    trace_sources = validate_trace(definition, donor)
    fleet_page = donor
    donor = {**fleet_page, 'scenes': {'building': _restore_fleet_scene(fleet_page, fleet)}}
    old = ordinary.pop('tr01_lap')
    ordinary['stops'] = [row for row in ordinary['stops'] if row['id'] != old['stop_id']]
    ordinary['default_stop'] = 'lab'
    ordinary.pop('default_stop_id', None)
    if any(old[key] != donor['tr01_lap'][key] for key in (
            'fixture_states', 'laboratory_id', 'room_to_world', 'parked_robots', 'cover_body_id', 'body_ids')):
        raise ValueError('The two views do not share the same dock and fixture contract')
    # Preserve the distinct historical model pins. This is a presentation
    # composition, not a new native collision check of the current building.
    payload = compose_lab(ordinary, donor, ordinary['source_files_sha256'])
    payload['places'] = replace_lab_rows(ordinary['places'], donor['places'])
    scene = payload['scenes']['building']
    scene['scope'] = 'Archived Lab 3.003 station and arm playback in the ordinary building. No native requalification.'
    for row in scene['equipment_instances']:
        if row['id'].startswith('Lab3003.'):
            row['body_count'] = sum(g.get('laboratory_id') == 'Lab3003' and
                                    g.get('instance_id') == row['id'].split('.')[1] for g in scene['groups'])
    # The original placement report describes another arm and centrifuge pose.
    scene['equipment_placement_checks'] = [row for row in scene['equipment_placement_checks']
                                           if row['laboratory_id'] != 'Lab3003']
    for monitor in payload['station_monitors']:
        if monitor['station_id'] == 'CF01':
            validate_schedule(monitor['schedule'])
            monitor['reference_schedule'] = True
    payload['lab_protocol'] = definition
    payload['lab_protocol']['source_snapshot_sha256'] = fleet_sha
    payload['lab_protocol']['trace_sources_sha256'] = trace_sources
    payload['lab_protocol']['display_sources_sha256'] = donor['source_files_sha256']
    for row in payload['stops']:
        if row['id'] == payload['tr01_lap']['stop_id']:
            row['label'] = 'Labor 3.003 · TR01-Dock'
    l01 = attach_l01_fleet(payload) if include_fleet else None
    core = json_file(checked_file(fleet, 'runtime-manifest.json', fleet_manifest['files']['runtime-manifest.json']))
    # Keep one tab journal across both views. The fleet retains its own live
    # reservation controller and cannot start the regular laboratory protocol.
    companion = output / 'bf01'
    for name, ref in fleet_manifest['files'].items():
        if name != 'index.html':
            source = checked_file(fleet, name, ref)
            path = companion / name
            path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, path)
    payload['department_order_browser'] = build_assets(
        output, profile=ROOT/ordinary['department_order_browser']['profile'],
        core_dir='bf01/' + core['python_core']['directory'])
    if l01 and not l01['protocol']['source_files_sha256'].items() <= payload['department_order_browser']['sources'].items():
        raise ValueError('L01 display and order journal do not share the same protocol sources')
    old_html = (fleet / 'index.html').read_text(encoding='utf-8')
    fleet_page['department_order_browser'] = page_config(payload['department_order_browser'])
    _render_fleet(old_html, fleet_page, json.loads(FLEET_DATA.search(old_html)[1]), companion)
    html = output / 'index.html'
    html.write_text(browser.embed_html(browser.TEMPLATE.read_text(), payload), encoding='utf-8')
    report = {
        'format': 'solidcraftbot.lab3003-protocol-preview/1', 'html_sha256': artifact(html)['sha256'],
        'base_html_sha256': main_sha, 'protocol': payload['lab_protocol'],
        'fleet_html_sha256': artifact(companion / 'index.html')['sha256'],
        'producers': {name: artifact(ROOT / 'scripts' / name)['sha256'] for name in PRODUCERS},
        'door_checks': payload['interactive_lab_door_checks'],
        'door_intervals_s': payload['lab_door_blocked_intervals_s'],
        'order_runtime': payload['department_order_browser'],
        'l01_fleet': l01,
        'native_requalification': False, 'synthetic_only': True,
    }
    write_json(output / 'protocol-build-report.json', report)
    return html


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--cf01-only', action='store_true', help='Build without the local L01 motion proofs')
    args = parser.parse_args()
    print(build(args.base, args.output, include_fleet=not args.cf01_only))
