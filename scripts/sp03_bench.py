"""Plan and reduce external, dry SP03 crosshead measurements. No device I/O."""
import argparse
from datetime import datetime
import hashlib
import json
import math
from pathlib import Path
from statistics import stdev

import bench_measurements as measurements
import iints_pipette as model


SETUP = ('evidence', 'run_id', 'recorded_at', 'operator', 'fixture_id', 'index_reference',
         'left_channel', 'right_channel', 'force_channel', 'calibration_reference',
         'probe_spacing_mm', 'left_zero_mm', 'right_zero_mm', 'position_resolution_mm',
         'force_resolution_n')
READINGS = ('left_mm', 'right_mm', 'axial_load_n')


def measurement_plan(variant):
    """Use the checked mechanism and actual jaw edges, not the spindle bores, as references."""
    paths = (model.SOURCE, model.SCHEMA, Path(model.__file__), Path(model.gears.__file__),
             Path(model.robot_spec.__file__), Path(measurements.__file__), Path(__file__))
    pins = {path.relative_to(model.ROOT).as_posix(): model.digest(path) for path in paths}
    case = model.case_spec(model.load(), variant)
    p = model.parameters(case)
    source = model.expanded(case, p)
    if not model.assembly_checks(source)['passed']:
        raise ValueError('SP03 model assembly checks failed')
    drive = source['interfaces']['synchronized_drive']
    primitives = {op['body']: op['shape'] for op in source['operations'] if op['action'] == 'create'}

    def coords(terms):
        return [model.evaluate(x, p) for x in terms]

    def box(name):
        shape = primitives[name]
        return dict(origin_mm=coords(shape['origin']), size_mm=coords(shape['size']))

    jaw = box('RearJaw')
    x, y, z = jaw['origin_mm']
    width, _, height = jaw['size_mm']
    slider = next(joint for joint in source['joints'] if joint['id'] == model.JOINT)
    # Whole turns of a passive index mark let both approaches use the same angular datum.
    pitch = drive['lead_mm_per_revolution'] * abs(drive['signed_motor_to_screw_ratio'])
    turns = math.floor(source['interfaces']['working_stroke_mm'] / pitch)
    if turns < 4:
        raise ValueError('Need at least four complete index intervals')
    return {
        'variant': variant, 'source_files_sha256': pins,
        'base': box('BasePlate'), 'jaw': jaw, 'slider_origin_mm': coords(slider['origin']),
        'frame_boxes': {name: box(name) for name in ('Motor', 'FrontRailSupportLeft',
                       'FrontRailSupportRight', 'RearRailSupportLeft', 'RearRailSupportRight')},
        'screw_axes_xz_mm': drive['screw_axes_xz_mm'],
        'targets_at_rest_mm': [[x, y, z + height], [x + width, y, z + height]],
        'travel_limits_mm': slider['limits_mm'], 'nominal_mm_per_input_turn': pitch,
        'index_turns': [round(turns * i / 4) for i in range(5)],
    }


def template(variant, cycles):
    if type(cycles) is not int or cycles < 2:
        raise ValueError('Repeatability requires at least two complete cycles')
    plan = measurement_plan(variant)
    marks = plan['index_turns']
    rows = []

    def mark(cycle, direction, turn):
        rows.append(dict(cycle=cycle, approach=direction, index_turn=turn, **dict.fromkeys(READINGS)))

    mark(0, 'datum', marks[0])
    for cycle in range(1, cycles + 1):
        for turn in marks[1:]:
            mark(cycle, '+Y', turn)
        for turn in reversed(marks[:-1]):
            mark(cycle, '-Y', turn)
    return dict(format='solidcraftbot.sp03-dry-bench/1', plan=plan, cycles=cycles,
                setup=dict.fromkeys(SETUP), readings=rows)


def schematic(plan):
    """Draw the nominal top view and dry measurement stations from the plan in mm."""
    variant = plan['variant']
    (x, y, z), (xr, _, _) = plan['targets_at_rest_mm']
    x0, y0, _ = plan['base']['origin_mm']
    width, length, thick = plan['base']['size_mm']
    scale = min(448 / length, 244 / width)
    cx, bottom = 245, 609
    left, right = cx + x * scale, cx + xr * scale
    zero = bottom - y * scale
    _, capture, axis = plan['slider_origin_mm']
    span = plan['screw_axes_xz_mm'][1][0] - plan['screw_axes_xz_mm'][0][0]
    travel = plan['travel_limits_mm'][1]
    end = zero - travel * scale
    jaw_depth = plan['jaw']['size_mm'][1] * scale
    ink, green, orange = '#163044', '#087967', '#b74916'
    svg = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="1040" height="720" viewBox="0 0 1040 720">',
        '<title>SP03 · Messaufbau für den Gleichlauf</title>',
        '<rect width="1040" height="720" fill="#ffffff"/>',
        f'<g font-family="DejaVu Sans, sans-serif" fill="{ink}">',
    ]

    def label(px, py, value, size=16, color=ink, align='start', weight='normal'):
        svg.append(f'<text x="{px}" y="{py}" text-anchor="{align}" font-size="{size}" '
                   f'font-weight="{weight}" fill="{color}">{value}</text>')

    def line(x1, y1, x2, y2, color=ink, dash='none'):
        svg.append(f'<path d="M{x1},{y1} L{x2},{y2}" stroke="{color}" stroke-width="1.5" '
                   f'stroke-dasharray="{dash}"/>')

    label(36, 44, 'SP03   /   Gleichlauf am trockenen Prüfstand', 25, ink, weight='bold')
    label(36, 74, f'{variant}   ·   Draufsicht von +Z   ·   Maße in mm   ·   schematisch', 16, green)
    line(36, 94, 1004, 94, '#b8ccce')
    label(245, 132, 'Antriebsseite   ·   +Y ↑', 16, align='middle')
    svg.append(f'<rect x="{cx+x0*scale}" y="{bottom-(y0+length)*scale}" width="{width*scale}" '
               f'height="{length*scale}" fill="#eef5f5" stroke="#99b8bd"/>')
    for body, box in plan['frame_boxes'].items():
        (bx, by, _), (bw, bl, _) = box['origin_mm'], box['size_mm']
        svg.append(f'<rect x="{cx+bx*scale}" y="{bottom-(by+bl)*scale}" width="{bw*scale}" '
                   f'height="{bl*scale}" fill="#b9c9d2" stroke="#658494"/>')
        if body == 'Motor':
            label(cx, bottom-(by+bl/2)*scale+5, 'Motor', 14, align='middle')
    for screw, _ in plan['screw_axes_xz_mm']:
        sx = cx + screw * scale
        line(sx, bottom - plan['frame_boxes']['RearRailSupportLeft']['origin_mm'][1]*scale,
             sx, zero + 2, '#658494', '5 4')
    line(cx, end - 50, cx, zero + 36, orange, '8 4')
    label(cx + 10, end - 33, 'F (Y)', 16, orange)
    label(cx + width*scale/2 + 14, end - 4, 'Hubende', 14, green)
    label(cx + width*scale/2 + 14, zero - 4, 'Nullhub', 14, green)
    for pos, fill in ((end, '#bdded9'), (zero, green)):
        svg.append(f'<rect x="{left}" y="{pos-jaw_depth}" width="{right-left}" '
                   f'height="{jaw_depth}" fill="{fill}" stroke="{green}"/>')
    dimension_y = bottom - plan['frame_boxes']['FrontRailSupportLeft']['origin_mm'][1]*scale + 26
    for px, name in ((left, 'L'), (right, 'R')):
        svg.append(f'<circle cx="{px}" cy="{zero}" r="6" fill="{orange}"/>')
        label(px, zero + 26, name, 17, orange, 'middle', 'bold')
        line(px, dimension_y - 8, px, dimension_y + 8)
    line(left, dimension_y, right, dimension_y)
    label(cx, dimension_y + 23, f'{xr-x:g}  nominal', 15, align='middle')
    for pos in (zero, end):
        line(72, pos, left - 12, pos, green)
    line(82, end, 82, zero, green)
    label(66, (end + zero) / 2 + 5, f'{travel:.2f}', 15, green, 'end')
    label(cx, 637, 'Stirnkante   ·   Y = 0', align='middle')
    label(470, 134, '01   Bezug am festen Rahmen', 20, green, weight='bold')
    for i, value in enumerate((
        f'Grundplatte   {width:g} × {length:g} × {thick:g}   ·   Unterseite Z = 0',
        f'Mitte X = 0   ·   Lastachse Z = {axis:g}   ·   Spindelabstand {span:g}',
        f'Kolbenfang Y = {capture:g} bei Nullhub   ·   Arbeitsweg {travel:.3f}',
        f'Marken L / R an RearJaw   ·   X = {x:g} / +{xr:g}   ·   Y = {y:g}   ·   Z = {z:g}',
    )):
        label(470, 172 + 29*i, value)
    label(470, 305, '02   Ablesepunkte pro Zyklus', 20, green, weight='bold')
    columns = (470, 640, 800)
    for px, title in zip(columns, ('Index [U]', 'Sollhub', 'Y der Marken')):
        label(px, 341, title, 15, weight='bold')
    for i, turn in enumerate(plan['index_turns']):
        dy = turn * plan['nominal_mm_per_input_turn']
        for px, value in zip(columns, (turn, f'{dy:.3f}', f'{y+dy:.3f}')):
            label(px, 375 + 30*i, value)
    label(470, 541, 'Beide Richtungen an derselben Indexmarke ablesen.')
    label(470, 570, 'L, R und die vorzeichenbehaftete Axiallast zusammen erfassen.')
    label(470, 599, 'Abstand der realen Messpunkte separat vermessen.')
    line(36, 662, 1004, 662, '#b8ccce')
    pin = plan['source_files_sha256'][model.SOURCE.relative_to(model.ROOT).as_posix()]
    label(36, 692, f'SP03   ·   Quelle {pin[:12]}   ·   Messskizze ohne Fertigungs- oder Lastfreigabe', 15)
    return '\n'.join(svg + ['</g></svg>', ''])


def analyze(raw):
    """Reduce original bytes, preserving load differences and all signed observations."""
    data = measurements.read_record(raw)
    if not isinstance(data, dict) or not isinstance(data.get('plan'), dict):
        raise ValueError('Expected SP03 measurement file')
    rows = data.get('readings')
    cycles = data.get('cycles')
    if not isinstance(rows, list) or type(cycles) is not int or cycles > len(rows):
        raise ValueError('Incomplete cycle count')
    expected = template(data['plan'].get('variant'), cycles)
    if len(rows) != len(expected['readings']):
        raise ValueError('Incomplete cycle count')
    if (set(data) != set(expected) or data['format'] != expected['format']
            or json.dumps(data['plan'], sort_keys=True) != json.dumps(expected['plan'], sort_keys=True)):
        raise ValueError('SP03 model, producer or measurement plan changed')
    setup = data['setup']
    if not isinstance(setup, dict) or set(setup) != set(SETUP):
        raise ValueError('Incomplete setup metadata')
    for key, value in setup.items():
        if key.endswith(('_mm', '_n')):
            measurements.numeric(value, key)
            if not key.endswith('_zero_mm') and value <= 0:
                raise ValueError('Positive spacing and resolutions required')
        elif not isinstance(value, str) or not value.strip():
            raise ValueError('Missing setup field ' + key)
    if setup['evidence'] not in ('synthetic', 'operator_recorded'):
        raise ValueError('Declare synthetic or operator_recorded evidence')
    if datetime.fromisoformat(setup['recorded_at']).utcoffset() is None:
        raise ValueError('An observation timestamp with timezone is required')
    if len({setup[key].strip() for key in ('left_channel', 'right_channel', 'force_channel')}) != 3:
        raise ValueError('Independent observation channels required')
    observations, groups, pairs = [], {}, []
    increasing = {}
    for row, ref in zip(rows, expected['readings']):
        if (not isinstance(row, dict) or set(row) != set(ref)
                or any(type(row[k]) is not type(ref[k]) or row[k] != ref[k] for k in ('index_turn', 'approach', 'cycle'))):
            raise ValueError('Unexpected index, direction or cycle order')
        left, right, force = (measurements.numeric(row[k], k) for k in READINGS)
        left -= setup['left_zero_mm']
        right -= setup['right_zero_mm']
        target = row['index_turn'] * data['plan']['nominal_mm_per_input_turn']
        obs = dict(cycle=row['cycle'], approach=row['approach'], index_turn=row['index_turn'],
                   nominal_mm=target, left_mm=left, right_mm=right, axial_load_n=force,
                   center_error_um=1000*((left + right)/2 - target), skew_um=1000*(right - left),
                   slope_mrad=1000*math.atan2(right-left, setup['probe_spacing_mm']))
        observations.append(obs)
        if not row['cycle']:
            continue
        groups.setdefault((row['approach'], row['index_turn']), []).append(obs)
        if row['approach'] == '+Y':
            increasing[row['index_turn']] = obs
        elif row['index_turn'] in increasing:
            other = increasing[row['index_turn']]
            dl = 1000*(left - other['left_mm'])
            dr = 1000*(right - other['right_mm'])
            pairs.append(dict(cycle=row['cycle'], index_turn=row['index_turn'],
                              load_difference_n=force-other['axial_load_n'],
                              left_um=dl, right_um=dr, center_um=(dl+dr)/2, skew_um=dr-dl))

    def spread(values):
        return dict(min=min(values), max=max(values), range=max(values)-min(values), sample_sd=stdev(values))

    repetition = [
        dict(approach=direction, index_turn=turn, cycles=len(group),
             **{k: spread([obs[k] for obs in group])
                for k in ('axial_load_n', 'center_error_um', 'skew_um', 'left_mm', 'right_mm')})
        for (direction, turn), group in groups.items()
    ]
    return dict(format='solidcraftbot.sp03-dry-results/1', raw_sha256=hashlib.sha256(raw).hexdigest(),
                setup=setup, plan=data['plan'], observations=observations,
                reversal_minus_plus=pairs, repeatability=repetition,
                peak_abs_skew_um=max(abs(obs['skew_um']) for obs in observations),
                peak_abs_center_reversal_um=max(abs(pair['center_um']) for pair in pairs),
                nonzero_load_recorded=any(obs['axial_load_n'] != 0 for obs in observations),
                hardware_control=False, mechanically_qualified=False, acceptance_limits=None)


def export_path(path):
    resolved = path.resolve()
    if not resolved.is_relative_to(model.ROOT / 'exports') or resolved.suffix != '.json':
        raise ValueError('Use JSON files under exports/')
    return resolved


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    create = sub.add_parser('template')
    create.add_argument('variant', choices=sorted(model.VARIANTS))
    create.add_argument('output', type=Path)
    create.add_argument('--cycles', type=int, default=3)
    evaluate = sub.add_parser('analyze')
    evaluate.add_argument('input', type=Path)
    evaluate.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.command == 'template':
            target = export_path(args.output)
            sketch = target.with_suffix('.svg')
            if target.exists() or sketch.exists():
                raise ValueError('Choose a new template and sketch path')
            target.parent.mkdir(parents=True, exist_ok=True)
            result = template(args.variant, args.cycles)
            with sketch.open('x', encoding='utf-8') as file:
                file.write(schematic(result['plan']))
        else:
            target = export_path(args.out)
            result = analyze(export_path(args.input).read_bytes())
            target.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(result, indent=2, allow_nan=False)
        with target.open('x', encoding='utf-8') as file:
            file.write(payload + '\n')
        print(target)
    except (OSError, ValueError, TypeError, OverflowError) as error:
        parser.error(str(error))


if __name__ == '__main__':
    main()
