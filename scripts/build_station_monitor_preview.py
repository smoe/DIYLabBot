"""Attach model-time station schedules to a checked standalone walkthrough."""
import argparse
import json
from pathlib import Path

from build_building_walkthrough import ROOT, TEMPLATE, embed_html
from build_department_monitor_wall_preview import append_display_mesh, checked_payload, sha256
from station_monitor_geometry import compile_monitors, registry
from station_monitor_schedule import DEMO_SOURCE, compile_cf01_schedule


def attach(payload):
    walls = compile_monitors(payload)
    if not walls:
        raise ValueError('The base walkthrough has no installed schedule monitors')
    cycle = payload.get('lab3003_cf01_cycle')
    room_labels = {lab['id']: f"Labor {lab['room']}" for lab in payload['laboratories']}
    pending = [{**station, 'location_label': room_labels.get(station['laboratory_id'])}
               for station in registry()['pending']]
    stops = []
    for wall in walls:
        wall['location_label'] = room_labels[wall['laboratory_id']]
        wall['schedule'] = compile_cf01_schedule(cycle) if cycle and wall['station_id'] == 'CF01' else None
        stops.append({'id': wall['id'], 'label': wall['label'],
                      'level_id': wall['level_id'], 'scene': 'building', **wall['viewpoint']})
    scene = append_display_mesh(payload['scenes']['building'], walls, role='station_monitor')
    isolation = payload.get('isolation')
    result = {**payload, 'station_monitors': walls, 'pending_station_monitors': pending,
              'scenes': {**payload['scenes'], 'building': scene},
              'stops': [*payload['stops'], *stops], 'default_stop_id': stops[0]['id']}
    if isolation:
        added = {group['id'] for group in scene['groups'] if group['role'] == 'station_monitor'}
        result['isolation'] = {**isolation, 'body_ids': sorted(set(isolation['body_ids']) | added)}
    return result


def build(base, output):
    output = Path(output).resolve()
    exports = (ROOT / 'exports').resolve()
    if not output.is_relative_to(exports) or output == exports or output.exists():
        raise ValueError('Use a new preview output directory under this project exports/')
    base_payload, base_sha = checked_payload(base)
    demo_source_sha = sha256(DEMO_SOURCE.read_bytes())
    payload = attach(base_payload)
    if sha256(DEMO_SOURCE.read_bytes()) != demo_source_sha:
        raise ValueError('The station demo order changed during the build')
    html = embed_html(TEMPLATE.read_text(encoding='utf-8'), payload).encode()
    output.mkdir(parents=True)
    path = output / 'index.html'
    path.write_bytes(html)
    (output / 'preview-report.json').write_text(json.dumps({
        'format': 'solidcraftbot.station-monitor-preview/1', 'passed': True,
        'base_html_sha256': base_sha, 'html_sha256': sha256(html),
        'demo_order_source': {'path': str(DEMO_SOURCE.relative_to(ROOT)), 'sha256': demo_source_sha},
        'stations': payload['station_monitors'], 'station_registry': registry(),
    }, ensure_ascii=False, indent=2, allow_nan=False) + '\n', encoding='utf-8')
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base-html', type=Path, required=True)
    parser.add_argument('--output-dir', type=Path, required=True)
    args = parser.parse_args()
    print(build(args.base_html, args.output_dir))


if __name__ == '__main__':
    main()
