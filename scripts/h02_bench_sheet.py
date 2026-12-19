"""One-to-one A4 layout for positioning the dry H02 trial and its camera."""
from html import escape

from h02_direct_pickup import tool_shapes
from robot_spec import transform


def sheet(program, variant):
    spec = program.spec
    hp = spec['hp']
    scene = program.local_scene
    source = next(case for case in spec['holder']['variants'] if case['id'] == variant)
    pad = next(part['shape'] for part in tool_shapes(spec) if part['id'] == 'RightFingerPad')
    rack = program.transfer['rack_instance']
    px, py = scene['pitch_mm']
    w, h = program.rack_definition['size_mm']
    # Coordinates on paper in mm, +Y points up. The nominal H02 centre is the datum.
    ox, oy = 83, 91
    rx, ry, _ = rack['position_mm']
    gx = hp['tube_radius'] + hp['radial_clearance']
    svg = ['''<svg xmlns="http://www.w3.org/2000/svg" width="210mm" height="297mm" viewBox="0 0 210 297">
<style>text {font-family:Arial,sans-serif;fill:#143a39;font-size:3.3px}
.title {font-size:6px;font-weight:bold}.tag {font-size:3px;font-weight:bold;letter-spacing:.35px}
.note {font-size:2.9px;fill:#4a6364}.mark {font-size:3px;fill:white;font-weight:bold}</style>
<rect width="210" height="297" fill="white"/>
<rect x="10" y="9" width="3" height="14" fill="#087e75"/>''']

    def label(x, y, text, style='note', anchor='start'):
        svg.append(f'<text x="{x}" y="{y}" text-anchor="{anchor}" class="{style}">{escape(text)}</text>')

    def spot(x, y, r, color, name):
        svg.append(f'<circle cx="{x}" cy="{y}" r="{r}" fill="{color}" stroke="#fff" stroke-width=".25"/>')
        label(x, y+1, name, 'mark', 'middle')

    label(17, 13, 'H02    /    TROCKENVERSUCH    •    ' + variant, 'tag')
    label(17, 21, 'Vom offenen Halter ins Rack', 'title')
    label(199, 13, 'A4   01 / 01', 'tag', 'end')
    label(199, 21, 'Draufsicht   1 : 1', '', 'end')
    label(11, 30, f"Halterraster   {px:g} × {py:g} mm     /     Referenz   {source['nominal_volume_mL']:g} ml     /     +Y nach oben", '')
    for i, (x, y) in enumerate([[0, 0]] + scene['neighbor_offsets']):
        cx, cy = ox + px*x, oy - py*y
        svg.append(f'<path d="M{cx-10},{cy}h20 M{cx},{cy-10}v20" stroke="#718988" stroke-width=".2"/>')
        spot(cx, cy, gx, '#087e75' if i == 0 else '#809696', str(i) if i else 'A')
    label(151, 46, 'A    AUSGANG', 'tag')
    label(151, 53, 'Mitte (0, 0) mm', '')
    label(151, 60, f"Führung Ø {2*gx:g} mm")
    label(151, 67, f"Gefäß Ø {2*hp['tube_radius']:g} mm")
    label(151, 74, f"Radialspiel {hp['radial_clearance']:g} mm")
    label(151, 88, 'GREIFER', 'tag')
    label(151, 95, f"Greifhöhe {scene['grasp_z_mm']:g} mm")
    label(151, 102, f"Polster ab Z {pad['origin'][2]:g} mm")
    label(151, 109, f"Öffnung {spec['grip']['gripper']['open_gap_mm']:g} mm")
    label(151, 116, f"Auszug {scene['travel_mm']:g} mm")
    label(151, 132, 'Leere, geschlossene')
    label(151, 137, 'Gefäße verwenden.')
    svg.append(f'<rect x="{ox+rx-w/2}" y="{oy-ry-h/2}" width="{w}" height="{h}" rx="2" fill="#eaf1f0" stroke="#507875" stroke-width=".35"/>')
    for slot in program.rack['slots']:
        x, y, _ = transform(program.rack['frame'], slot['tube_bottom_mm'])
        if slot['slot'] == rack['selected_slot']:
            label(11, 169, 'B    ZIEL', 'tag')
            label(11, 177, slot['id'] + ' frei', '')
            label(11, 184, f'Mitte ({x:g}, {y:g}) mm')
            label(11, 191, f"Raster {program.rack_definition['pitch_mm']:g} mm")
            spot(ox+x, oy-y, program.rack_definition['bore_radius_mm'], '#ac581e', 'B')
        else:
            spot(ox+x, oy-y, program.rack_definition['bore_radius_mm'], '#617d7b', slot['place_id'][-2:])
    label(11, 209, 'KAMERA', 'tag')
    label(11, 217, 'A und B im selben Bild,')
    label(11, 223, 'Kontrollfeld daneben.')
    label(11, 234, 'C    REFERENZ', 'tag')
    svg.append('<path fill="#143a39" d="M11 238h10v10H11z M21 243h5v5h-5z"/><path fill="white" d="M11 238h5v5h-5z"/>')
    label(11, 261, 'Alle grau markierten Nachbarplätze belegen. Messskizze mit Modellmaßen, keine Fertigungszeichnung.', '')
    label(11, 269, 'Maßstab vor dem Ausrichten prüfen. Für A, B und C getrennte Bildausschnitte festlegen.')
    svg.append('<path d="M11 279v6 M11 282h50 M61 279v6" stroke="#143a39" stroke-width=".32"/>')
    label(66, 283, '50 mm Kontrollmaß    /    Druck ohne Seitenanpassung', '')
    label(199, 283, 'H02   ·   ' + variant, 'tag', 'end')
    return '\n'.join(svg + ['</svg>', ''])
