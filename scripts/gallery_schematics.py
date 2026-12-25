"""Source projections for the gallery's room, device and simulation diagrams."""
from html import escape
from math import cos, radians, sin


INK, SEA, RUST, PALE = '#23445d', '#157c74', '#ba5423', '#d2e7e5'


def text(x, y, value, size=17, color=INK):
    return f'<text x="{x}" y="{y}" fill="{color}" font-size="{size}">{escape(str(value))}</text>'


def box(x, y, w, h, color=PALE):
    return f'<rect x="{x:g}" y="{y:g}" width="{w:g}" height="{h:g}" rx="4" fill="{color}"/>'


def dot(x, y, r, color=SEA):
    return f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r}" fill="{color}"/>'


def room_equipment(data):
    wall = data['equipment/foyer-monitor-wall']
    grid = wall['grid']
    rate = data['foyer-camera-wall']['settings']['mosaic_rate_hz']
    result = text(40, 100, 'Foyer · Monitorwand', 20)
    for row in range(grid['rows']):
        for col in range(grid['columns']):
            result += box(40+col*38, 118+row*23, 35, 20, INK)
    result += text(249, 149, f"{grid['rows']} × {grid['columns']} Anzeigen")
    result += text(249, 177, f"Mosaik mit {rate} Hz")
    seminar = data['furnishings/seminar-eg10']['seating']
    result += text(495, 100, 'Seminarraum · EG 10', 20)
    for row in range(seminar['rows']):
        y = 116+row*34
        result += box(495, y, 184, 16, SEA)
        for chair in range(seminar['chairs_per_table']):
            result += dot(495+184*(chair+.5)/seminar['chairs_per_table'], y+23, 5, INK)
    result += text(699, 149, f"{seminar['rows']} Reihen")
    result += text(699, 177, f"{seminar['chairs_per_table']} Stühle je Tisch")
    kitchen = data['furnishings/kitchen-3008']
    p = data['furniture/kitchenette.catalog']['parameters']
    result += text(40, 270, f"Küchenzeile · {kitchen['room']}", 20)
    width = p['width']['value']
    result += box(40, 290, 350, 73, SEA) + box(40, 290, 350*p['fridge_bay']['value']/width, 73, INK)
    result += text(50, 334, 'Kühlschrank', color='white') + text(205, 334, f'{width} mm gesamt', color='white')
    labels = {'fridge':'Kühlschrank', 'microwave':'Mikrowelle', 'kettle':'Wasserkocher'}
    result += text(40, 391, ' · '.join(labels[i['type']] for i in data['equipment/kitchen-3008']['instances']))
    result += text(495, 270, 'Arbeitsfläche', 20)
    result += text(495, 315, f"Tiefe · {p['depth']['value']} mm")
    return result + text(495, 350, f"Höhe · {p['counter_height']['value']} mm")


def instruments(data):
    placement = data['equipment/microscopy-3007']['placement']
    bench = data['furnishings/microscopy-3007']['bench']
    if placement['support'] != bench['id']:
        raise ValueError("Microscope placement requires its referenced bench")
    size = bench['parameter_overrides_mm']
    result = text(40, 100, '3.007 · Mikroskop MI01', 21) + box(40, 125, 350, 200)
    u, v = placement['uv']
    scope = data['microscope-mi01']['parameters']
    w = 350*scope['base_width']['expression']/size['length']
    h = 200*scope['base_depth']['expression']/size['depth']
    result += box(40+350*u-w/2, 125+200*v-h/2, w, h, INK)
    result += text(40, 355, f"Tisch {size['length']} × {size['depth']} mm")
    for i, objective in enumerate(data['microscope-mi01']['objectives']):
        result += dot(48+i*59, 384, 7, objective['band_color']) + text(59+i*59, 390, objective['id'], 15)
    for x, name, key in [(465, 'IM01 · Eisbereiter', 'ice-maker-im01'), (699, 'PC01 · Cycler', 'pcr-cycler-pc01')]:
        dims = [data[key]['parameters'][k]['expression'] for k in ('width', 'depth')]
        result += text(x, 100, name, 20) + box(x, 125, .45*dims[0], .45*dims[1], SEA)
        result += text(x, 355, f'{dims[0]} × {dims[1]} mm')
    return result


def laboratory(data):
    spec = data['furnishings/basic-laboratory']
    variant, cycle = data['lab3003-armc-variant'], data['lab3003-cf01-cycle']
    if variant['laboratory_id'] != cycle['laboratory_id']:
        raise ValueError("Illustrated rotor and arm must share a room")
    result = text(40, 100, 'Grundausstattung', 20) + box(40, 127, 343, 194)
    result += box(87, 136, 247, 26, SEA) + box(52, 136, 27, 170, SEA) + box(344, 136, 27, 170, SEA)
    for i in range(2 if spec['island']=='back_to_back' else 1):
        result += box(176+37*i, 187, 34, 102, INK)
    result += text(40, 358, 'Fensterbank, Seiten und Mittelinsel')
    result += text(40, 388, f"Angenommener Gang · {spec['parameters']['minimum_aisle']['value']} mm")
    rotor = data['centrifuge-cf01']['rotor']
    slots = [item['slot'] for item in cycle['samples']]
    result += text(490, 100, f"3.003 · {variant['device_id']} an CF01", 20) + dot(617, 236, 111, PALE)
    for i in range(rotor['slots']):
        angle = radians(rotor['slot_1_angle_deg']+i*360/rotor['slots'])
        result += dot(617+88*cos(angle), 236-88*sin(angle), 12, RUST if i+1 in slots else SEA)
    result += text(752, 224, f"{rotor['slots']} Plätze") + text(752, 252, 'Belegt im Modell', color=RUST)
    return result + text(752, 280, ' und '.join(map(str, slots)), 20, RUST)


def fleet(data):
    patrol, fleet = data['building-fleet-patrol'], data['building-fleet-demo']['fleet']
    route = data['building-fleet-l01-route']['route']
    camera = data['tr01-awareness-camera']
    runtime = data['building-fleet-browser']['runtime']
    if runtime['version'] != data['building-fleet-browser-python']['version'] or fleet['variant'] != camera['variant']:
        raise ValueError("Vehicle or runtime revision mismatch in fleet diagram")
    result = text(40, 101, f"{patrol['vehicle_count']} aktiv · {fleet['count']} Modellplätze", 21)
    for i in range(fleet['count']):
        result += box(40+i%10*37, 125+i//10*53, 29, 45, SEA if i<patrol['vehicle_count'] else PALE)
    timing = patrol['timing']
    result += text(40, 278, f"EG {timing['ground_step_ms']} ms · eingeschränkt {timing['restricted_step_ms']} ms")
    result += text(40, 309, f"Scanverzug {timing['scan_latency_ms']} ms")
    result += text(40, 383, f"Browser · {runtime['engine']} {runtime['version']}", color=SEA)
    result += text(493, 101, 'TR01 · Sichtfeld der Frontkamera', 21)
    p = camera['parameters']
    view = camera['camera']['view']
    depth, radius = (p[view[k]]['expression'] for k in ('range_mm','far_radius_mm'))
    height = 190*radius/depth
    result += box(500, 177, 108, 89, INK) + dot(608, 221, 12, RUST)
    result += f'<path d="M608 221l190 -{height:g}v{2*height:g}Z" fill="{SEA}" opacity=".65"/>'
    result += text(493, 340, f'Illustrative Reichweite · {depth} mm')
    return result + text(493, 383, f"L01 · {route['entry_opening']} → {route['exit_opening']}", color=SEA)


def syringes(data):
    pair = data['syringe-pipette']['syringes']
    arm = data['arm-syringe']
    drive = data['iints-pipette']
    carrier = data['spatial-hose-carrier']['geometry']
    series = [('SP01 · fein', pair[0]), ('SP01 · grob', pair[1]), ('SP02 · am Arm', arm),
              ('SP03 · Spritze', drive['variants']['insulin_syringe']),
              ('SP03 · Reservoir', drive['variants']['iints_reservoir'])]
    maximum = max(item['nominal_capacity_ul'] for _, item in series)
    result = ''
    for i,(label,item) in enumerate(series):
        volume = item['nominal_capacity_ul']
        y = 95+49*i
        result += text(40, y+17, label) + box(240, y, 500*volume/maximum, 21, SEA if i<3 else RUST)
        result += text(760, y+17, f'{volume:,} µl'.replace(',', ' '))
    result += text(40, 365, f"SP02 · {carrier['nominal_link_count']} Schlauchführungen im Nennraster von {carrier['nominal_pitch_mm']} mm")
    return result + text(40, 396, f"SP03 · Doppelspindel mit {drive['drive']['gear_train']['teeth_each']} Zähnen je Rad")


def pipetting(data):
    station = data['pipetting-station-ps01']
    work = data['synthetic-pipetting-workspace']
    bench = data['furnishings/pipetting-reference-bench']['instances'][0]
    surface = bench['bindings']
    result = text(40, 98, work['id']+' · Draufsicht', 20)
    scale = 445/surface['width']
    result += box(40, 113, 445, surface['length']*scale)
    cx, cy = 40-scale*bench['xyz'][0], 113+scale*(surface['length']+bench['xyz'][1])
    points = data['equipment/pipetting-workspace']['instances']
    deck = next(item for item in points if item['asset']=='station')
    x0, y0 = cx+scale*deck['xyz'][0], cy-scale*deck['xyz'][1]
    cols, rows = (station['grid'][k] for k in ('columns', 'rows'))
    px, py = (scale*station['parameters'][k]['expression'] for k in ('pitch_x','pitch_y'))
    for i in range(cols):
        for j in range(rows):
            result += box(x0+(i-cols/2)*px+2, y0+(j-rows/2)*py+2, px-4, py-4, SEA)
    for obj in points:
        if obj!=deck:
            x,y = cx+scale*obj['xyz'][0],cy-scale*obj['xyz'][1]
            result += dot(x, y, 10, INK)
    logistics = data['ps01-logistics']
    result += text(525, 98, 'Übergabepunkte', 20)
    for port in logistics['handoff_ports']:
        result += dot(cx+scale*port['xy_mm'][0],cy-scale*port['xy_mm'][1],8,RUST)
    for i,(name,col) in enumerate([('Zwei Arme und Abwurf',INK),(f'{cols*rows} Deckplätze',SEA),('Zwei Eingänge und ein Ausgang',RUST)]):
        result += dot(534, 148+42*i, 8, col)+text(554, 155+42*i, name)
    stations = ' ↔ '.join(item['id'] for item in logistics['stations'])
    result += text(525, 300, stations, 21)
    types = data['pipetting-labware']['types']
    transfer = data['labware-transfer']
    payloads = {'plate96':'Platte', 'tip_box':'Spitzenbox', 'tube_rack':'Rack'}
    result += text(525, 340, transfer['id']+' · '+', '.join(payloads[key] for key in transfer['payloads']))
    cells = types['reservoir3']['columns']*types['reservoir3']['rows']
    result += text(525, 373, f'96 Wells und ein Reservoir mit {cells} Kammern', 16)
    layout = data['furnishings/lab3003-pipetting-workstations']
    aisles = {'left': 'links', 'right': 'rechts'}
    manual = aisles[layout['manual_station']['aisle']]
    robot = layout['robot_station']
    return result + text(525, 410, f"Labor 3.003 · manuell {manual} · {robot['id']} {aisles[robot['aisle']]}", 16, SEA)


def split_undergrip(report):
    support, geometry = report['support'], report['geometry']
    base = next(p['shape'] for p in geometry['carrier_parts'] if p['id'] == 'Base')
    width, depth = base['size'][:2]
    scale = min(445 / width, 310 / depth)

    def area(rect, color):
        x, y = rect['min']
        right, top = rect['max']
        return box(265+x*scale, 242-top*scale, (right-x)*scale, (top-y)*scale, color)

    result = box(265-width*scale/2, 242-depth*scale/2, width*scale, depth*scale, '#e5e9ec')
    result += area(support['split_support_hull_xy_mm'], PALE)
    for pad in support['closed_contact_rectangles_xy_mm']:
        result += area(pad, RUST)
    for part in geometry['full_occupancy_tube_envelopes']:
        x, y = part['shape']['origin'][:2]
        result += dot(265+x*scale, 242-y*scale, 8, INK)
    result += text(525, 111, 'Träger in Draufsicht', 21)
    for i, (color, label) in enumerate(((RUST, 'Kontaktflächen der Untergriffe'),
                                         (PALE, 'Stützfläche'), (INK, 'Gefäßachsen'))):
        result += box(525, 145+39*i, 18, 18, color) + text(555, 160+39*i, label)
    margin = support['occupancy_cases']['full']['split_slot_margin_mm']
    result += text(525, 306, f'{margin:g} mm', 30, SEA)
    result += text(525, 338, 'Kleinster Abstand einer Gefäßachse')
    return result + text(525, 364, 'zum Rand der Stützfläche')


def tip_supply(data):
    from tip_supply_model import parameters
    tips, box_spec = data['tip-supply'], data['servo-tip-box-tb01']
    simulation = data['servo-tip-box-simulation']
    p = parameters(tips, simulation['variant'])
    result = text(40, 101, f"Tray · {p['tray_rows']:g} × {p['tray_columns']:g}", 21)
    result += f'<defs><pattern id="grid" width="27" height="27" patternUnits="userSpaceOnUse"><circle cx="13.5" cy="13.5" r="8" fill="{SEA}"/></pattern></defs>'
    result += box(54, 135, 27*p['tray_columns'], 27*p['tray_rows'], 'url(#grid)')
    result += text(40, 395, f"Raster {p['pitch']:g} mm · {p['slot_count']:g} Einzelspitzen")
    result += text(465, 101, 'Spitzenlängen im Modell', 21)
    for i,key in enumerate(box_spec['variants']):
        values = parameters(tips,key)
        length = values['tip_length']
        result += text(465, 166+60*i, f"{values['capacity']:g} µl") + box(555, 149+60*i, 3.2*length, 18, SEA)
        result += text(798, 166+60*i, f'{length:g} mm')
    angle = box_spec['parameters']['lidOpen']['expression']
    tick = simulation['controller']['tick_s']*1000
    threshold = data['servo-tip-box-stability']['minimum_screening_margin_mm']
    result += text(465, 344, f'TB01 · Deckelöffnung {angle}° · Regeltakt {tick:g} ms')
    return result + text(465, 385, f'Prüfgrenze für die leere Box · {threshold:g} mm Kippreserve')


def render(view,data):
    name, graphic, scope = {
        'room_equipment': ('Gebäude · Foyer, Seminar und Küche', room_equipment, 'Ausschnitte der Einrichtung · schematisch'),
        'lab_equipment': ('Geräte · Tisch und Stellflächen', instruments, 'Grundflächen der Konzeptmodelle · getrennte Maßstäbe'),
        'laboratory': ('Labor · Einrichtung und Rotorbelegung', laboratory, 'Beispielaufbau und simulierte Belegung · getrennte Ansichten'),
        'fleet': ('Gebäudeflotte · BF01', fleet, 'Modellparameter · keine Sichtprüfung oder Fahrtfreigabe'),
        'syringes': ('Spritzen · Nennvolumen', syringes, 'Fassungsvermögen · keine bestätigte Dosiergenauigkeit'),
        'pipetting': ('Pipettierplatz · PS01', pipetting, 'Schematische Adapterpunkte · keine Fahrt oder Übergabe'),
        'split_undergrip': ('LT01 · Geteilte Untergriffe', split_undergrip, 'Statische Projektion · Schwerpunkt und Tragfähigkeit unbestätigt'),
        'tip_supply': ('Spitzenversorgung · TB01', tip_supply, 'Schematische Maße · Passung und Kräfte offen'),
    }[view]
    return text(40, 49, name, 29) + graphic(data) + text(40, 450, scope, 15, SEA)
