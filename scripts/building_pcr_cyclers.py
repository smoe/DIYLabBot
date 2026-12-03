"""Place reusable closed PCR cyclers on a named dry worktop."""

import json
import math
from pathlib import Path

import assembly_model
from basic_laboratories import add, dot, fits, require, separation
from building_furnishings import place_parts
import robot_spec as robot
from worktop_equipment import check

ROOT = robot.ROOT


def source_path(placement):
    require(set(placement) == {'source', 'instances', 'support', 'opening', 'end_inset_mm', 'front_inset_mm', 'gap_mm'},
            'PCR cyclers need a pinned source, bench, opening and spacing')
    ids = placement['instances']
    require(isinstance(ids, list) and ids and all(isinstance(v, str) and v.isidentifier() for v in ids)
            and len(set(ids)) == len(ids), 'Distinct PCR cycler instance identifiers required')
    require(all(isinstance(placement[key], str) and placement[key] for key in ('support', 'opening')),
            'Named PCR cycler worktop and opening required')
    require(all(type(placement[key]) in (int, float) and math.isfinite(placement[key]) and placement[key] > 0
                for key in ('end_inset_mm', 'front_inset_mm', 'gap_mm')), 'Positive finite PCR cycler offsets required')
    require(set(placement['source']) == {'source', 'source_sha256'}, 'PCR cycler model revision must be pinned')
    return assembly_model.validate_reference(placement['source'], root=ROOT)


def dependencies(placement):
    return [source_path(placement), Path(__file__), ROOT/'scripts/worktop_equipment.py']


def add_to_worktop(item, design, places, result, numeric_shape):
    placement = item['pcr_cyclers']
    source = json.loads(source_path(placement).read_text(encoding='utf-8'))
    require(source['format'] == 'solidcraftbot.pcr-cycler/1' and source['units'] == {'length': 'mm'},
            'PCR cycler definition in millimetres required')
    values = robot.parameters(source)
    width, depth = values['width'], values['depth']
    require(min(width, depth) > 0, 'Positive PCR cycler envelope required')
    parts = [{**part, 'body': part['id'], 'action': 'create', 'shape': numeric_shape(part['shape'], values)}
             for part in source['parts']]
    roles = {part['id']: part['role'] for part in parts}

    fixtures = [f for f in design['fixtures'] if f['kind'] == 'side' and f['id'] == placement['support']]
    require(len(fixtures) == 1, 'PCR cyclers require the named dry side bench')
    fixture = fixtures[0]
    support_id = item['id']+'_'+fixture['id']+'_Worktop'
    place_id = item['id']+'.'+fixture['id']+'.Worktop'
    top, = [op['shape'] for op in result['operations'] if op['body'] == support_id and op['action'] == 'create']
    require(any(body['id'] == support_id and body['role'] == 'work_surface' for body in result['bodies'])
            and any(place['id'] == place_id for place in places), 'PCR cyclers need the actual bench worktop')
    z = top['offset']+top['depth']
    door, = [door for door in design['keepouts'] if door['id'] == placement['opening']]
    door_centre = [sum(p[i] for p in door['polygon'])/len(door['polygon']) for i in (0, 1)]
    start, n, t = fixture['origin_mm'], fixture['n'], fixture['t']
    length = fixture['length_mm']
    from_start = dot(add(door_centre, start, -1), t) <= length/2
    count = len(placement['instances'])
    span = placement['end_inset_mm']+count*width+(count-1)*placement['gap_mm']
    require(span < length and depth+placement['front_inset_mm'] < fixture['width_mm'],
            'PCR cycler bank does not fit the door end of the worktop')
    across, back = [-n[1], n[0]], [-n[0], -n[1]]
    report, footprints = [], []
    for index, name in enumerate(placement['instances']):
        distance = placement['end_inset_mm']+width/2+index*(width+placement['gap_mm'])
        along = distance if from_start else length-distance
        front = add(add(start, t, along), n, fixture['width_mm']-placement['front_inset_mm'])

        def place(x, y, height):
            return add(add(front, across, x), back, y)+[z+height]

        footprint = [place(x, y, 0)[:2] for x, y in
                     [(-width/2, 0), (width/2, 0), (width/2, depth), (-width/2, depth)]]
        require(fits(footprint, top['points'], 1e-5)
                and all(separation(footprint, d['polygon']) > 1e-6 for d in design['keepouts'])
                and all(separation(footprint, other) >= placement['gap_mm']-1e-6 for other in footprints),
                'PCR cycler requires its entire worktop footprint and clear adjacent space')
        footprints.append(footprint)
        prefix = item['id']+'_'+name
        world = place_parts(parts, prefix, prefix, place)
        check(world, top['points'], z)
        for body in world['bodies']:
            source_id = body['id'].removeprefix(prefix+'_')
            body.update(role=roles[source_id], source_body_id=source_id, level_id=item['level'],
                        laboratory_id=item['id'], room_id=item['area'])
        result['components'].append({'id': prefix, 'grounded': True})
        for key in ('bodies', 'operations'):
            result[key].extend(world[key])
        report.append({'id': name, 'asset': 'pcr_cycler', 'source': placement['source'],
                       'support_body_id': support_id, 'worktop_place_id': place_id,
                       'opening_id': placement['opening'], 'origin_mm': front+[z], 'front': n+[0],
                       'footprint_mm': footprint, 'body_ids': world['body_ids'], 'placement_qualified': False})
    return report
