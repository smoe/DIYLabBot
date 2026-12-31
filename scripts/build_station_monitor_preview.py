"""Attach model-time station schedules to a checked standalone walkthrough."""
import argparse
import json
from pathlib import Path

from build_building_walkthrough import ROOT, TEMPLATE, embed_html
from build_department_monitor_wall_preview import append_display_mesh, checked_payload, sha256
from station_monitor_geometry import compile_monitors, registry
from station_monitor_schedule import DEMO_SOURCE, compile_cf01_schedule, validate_schedule


def bind_planned_pipetting(stations, schedule):
    """Project explicitly assigned, undated pipetting steps onto the station rows."""
    pipetting_stations = {row.get('station_id', row['id']): row for row in stations
                          if row.get('routine_kind') == 'pipetting'}
    for step in schedule['workflow_steps']:
        station_id = step.get('station_id')
        if station_id is None:
            continue
        if step['kind'] != 'pipetting' or station_id not in pipetting_stations:
            raise ValueError(f"{step['id']} needs a known pipetting station")
        station = pipetting_stations[station_id]
        station.setdefault('planned_steps', []).append({
            'order_id': schedule['current_order_id'], 'step_id': step['id'], 'label': step['label'],
        })


def attach(payload, *, reference_schedule=None, ps01_mesh=None):
    walls = compile_monitors(payload)
    if not walls:
        raise ValueError('The base walkthrough has no installed schedule monitors')
    cycle = payload.get('lab3003_cf01_cycle')
    if cycle and reference_schedule is not None:
        raise ValueError('A reference schedule is for a walkthrough without CF01 playback')
    room_labels = {lab['id']: f"Labor {lab['room']}" for lab in payload['laboratories']}
    pending = [{**station, 'location_label': room_labels.get(station['laboratory_id'])}
               for station in registry()['pending']]
    if ps01_mesh is not None:
        from lab3003_pipetting_placement import attach as place_pipetting
        payload, placed = place_pipetting(payload, ps01_mesh)
        planned = {station['id']: station for station in pending}
        for wall in placed:
            row = planned.pop(wall['station_id'])
            wall.update(routine_kind=row['routine_kind'], execution_mode=row['execution_mode'], label=row['label'])
            if 'inventory_department_id' in row:
                wall['inventory_department_id'] = row['inventory_department_id']
        pending = list(planned.values())
        walls.extend(placed)
    for wall in walls:
        wall['location_label'] = room_labels[wall['laboratory_id']]
        wall['schedule'] = None
        if wall['station_id'] == 'CF01':
            if cycle:
                wall['schedule'] = compile_cf01_schedule(cycle)
            elif reference_schedule is not None:
                wall['schedule'] = validate_schedule(reference_schedule)
                wall['reference_schedule'] = True
        if wall['schedule']:
            bind_planned_pipetting([*walls, *pending], wall['schedule'])
    scene = append_display_mesh(payload['scenes']['building'], walls, role='station_monitor')
    isolation = payload.get('isolation')
    result = {**payload, 'station_monitors': walls, 'pending_station_monitors': pending,
              'scenes': {**payload['scenes'], 'building': scene}}
    if isolation:
        added = {group['id'] for group in scene['groups']
                 if group['role'] in {'station_monitor', 'pipetting_workplace'}}
        result['isolation'] = {**isolation, 'body_ids': sorted(set(isolation['body_ids']) | added)}
    return result


def build(base, output, *, ps01_mesh=None):
    output = Path(output).resolve()
    exports = (ROOT / 'exports').resolve()
    if not output.is_relative_to(exports) or output == exports or output.exists():
        raise ValueError('Use a new preview output directory under this project exports/')
    base_payload, base_sha = checked_payload(base)
    demo_source_sha = sha256(DEMO_SOURCE.read_bytes())
    payload = attach(base_payload, ps01_mesh=ps01_mesh)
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
        'pipetting_workstation_placement': payload.get('pipetting_workstation_placement'),
    }, ensure_ascii=False, indent=2, allow_nan=False) + '\n', encoding='utf-8')
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base-html', type=Path, required=True)
    parser.add_argument('--output-dir', type=Path, required=True)
    parser.add_argument('--ps01-mesh', type=Path, help='Checked PS01 parked mesh for the two installed pipetting workplaces')
    args = parser.parse_args()
    print(build(args.base_html, args.output_dir, ps01_mesh=args.ps01_mesh))


if __name__ == '__main__':
    main()
