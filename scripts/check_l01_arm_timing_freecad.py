"""Recheck the independent L01 arm curves against their pinned native workcell."""

import argparse
from concurrent.futures import ProcessPoolExecutor
import json
import math
import multiprocessing
from pathlib import Path

import FreeCAD as App
import Part

import build_tr01_workcell_freecad as native
import tr01_workcell as m


ROOT = m.ROOT
OUT = ROOT / 'exports/tr01-workcell'
BUILD = ROOT / 'cad/tr01-workcell/shared-build-report.json'
PRESENTATION = {'scripts/render_tr01_workcell.py', 'scripts/tr01_workcell_player.html'}
PHASES = ('empty_in', 'loaded', 'empty_out')
robot = m.floor.robot


def check_stations(original, stations):
    """Only timing and the interior PVA path may change."""
    required = {key for key, data in original.items() if data['kind'] == 'robot'}
    if {key for key, data in stations.items() if data['kind'] == 'robot'} != required:
        raise ValueError('All workcell arms are required')
    for key in required:
        old, new = original[key], stations[key]
        for field in ('station', 'actor', 'base_matrix', 'park_joints_deg', 'tool',
                      'bench_grip_mm', 'car_grip_mm'):
            if old[field] != new[field]:
                raise ValueError(f'Changed workcell geometry: {key} {field}')
        if set(new['transfers']) != {'load', 'unload'}:
            raise ValueError('Both transfer directions required')
        for direction, transfer in new['transfers'].items():
            if set(transfer) != set(PHASES):
                raise ValueError('Incomplete handoff')
            for phase, definition in transfer.items():
                if definition['loaded'] is not (phase == 'loaded') or not definition['no_stop']['passed']:
                    raise ValueError('Invalid load or stop state')
                before = old['transfers'][direction][phase]['points']
                after = definition['points']
                if [p[m.F[0]] for p in after] != [p[m.F[0]] for p in before]:
                    raise ValueError(f'Changed arm waypoints: {key} {direction} {phase}')
                if after[0]['time_s'] != 0 or after[-1]['time_s'] != definition['duration_s']:
                    raise ValueError('Incomplete phase timing')
                for end in (0, -1):
                    for field in m.F[:3]:
                        if not math.dist(before[end][field], after[end][field]) <= 1e-8:
                            raise ValueError(f'Changed endpoint: {key} {direction} {phase} {field}')


def inputs(source):
    pins = {str(path.relative_to(ROOT)): robot.digest(path)
            for path in (BUILD, Path(__file__).resolve(), source.resolve())}
    build = json.loads(BUILD.read_text())
    arms = json.loads(source.read_text())
    artifacts = {build['files'][key]: build['artifact_sha256'][key]
                 for key in ('program', 'freecad', 'vehicle')}
    for group in (build['source_files_sha256'], artifacts, arms['source_files_sha256']):
        for name, digest in group.items():
            if name not in PRESENTATION and pins.setdefault(name, digest) != digest:
                raise ValueError('Conflicting source pins: ' + name)
    m.floor.verify(pins)
    program = json.loads((ROOT / build['files']['program']).read_text())
    if program['workcell_sha256'] != robot.digest(m.SOURCE) or program['definition'] != m.load():
        raise ValueError('Stale native workcell')
    check_stations(program['stations'], arms['stations'])
    program['stations'] = arms['stations']
    layout = json.loads((ROOT / 'cad/lab-layout-l01/shared-build-report.json').read_text())
    arm = Path(layout['files']['freecad']).parent / 'assets/ArmA_source.FCStd'
    if str(arm) not in build['source_files_sha256']:
        raise ValueError('Unpinned workcell arm')
    return program, dict(build['files'], arm=str(arm)), pins


def geometry(files, spec, actor, dock, grip):
    """Resolve physical link solids and the open, docked vehicle in world coordinates."""
    geo = native.geo
    arm = App.openDocument(str(ROOT / files['arm']))
    if arm.Controller.SpecSHA256 != spec['arm_source']['source_sha256']:
        raise ValueError('Wrong native arm revision')
    source = robot.load(m.floor.assembly.validate_reference(spec['arm_source']))
    ref = robot.forward(source, geo.angles(arm))
    cameras = {op['body']: link['id'] for link in robot.expanded(source)['links']
               for op in link['recipe'] if op.get('role') in {'camera_envelope', 'camera_mount'}}
    included, local = {}, {}
    for obj in geo.features(arm):
        if getattr(obj, 'ModelRole', '') == 'viewing_cone':
            continue
        link = obj.RigidLink
        local.setdefault(link, []).append(native.moved(geo.world_shape(obj), robot.inverse(ref[link])))
        if obj.SourceBody in cameras:
            included[obj.SourceBody] = link
    if not cameras or included != cameras or set(local) != {link['id'] for link in source['links']}:
        raise ValueError('Incomplete native links or camera installation')
    doc = App.openDocument(str(ROOT / files['freecad']))
    static = [(obj.Label, geo.world_shape(obj)) for obj in doc.Objects
              if hasattr(obj, 'Shape') and not obj.Shape.isNull() and '_view_CONE' not in obj.Label]
    required = {name + '.' + part for name in set(spec['actors']) | set(spec.get('parked_instances', {}))
                for part in cameras}
    if required - {name for name, _ in static}:
        raise ValueError('Missing parked camera or mount')
    obstacles = [(name, shape) for name, shape in static if not name.startswith(actor + '.')]
    car = App.openDocument(str(ROOT / files['vehicle']))
    vehicle = {obj.SourceBody: geo.world_shape(obj) for obj in geo.features(car)}
    cargo = vehicle.pop(spec['cargo_slot_body'])
    cargo.translate(App.Vector(*[-v for v in grip]))
    vehicle.pop('TransportCover')
    obstacles.extend(('TR01.' + name, native.moved(shape, dock)) for name, shape in vehicle.items())
    links = {link: Part.makeCompound(parts) for link, parts in local.items()}
    # Group nearby objects under enclosing native boxes. Keep every member.
    indexed = sorted([(name, shape, shape.BoundBox) for name, shape in obstacles],
                     key=lambda item: item[2].XMin)
    groups = []
    for offset in range(0, len(indexed), 16):
        body = indexed[offset:offset+16]
        box = App.BoundBox()
        for _, _, bounds in body:
            box.add(bounds)
        groups.append((box, body))
    return links, cargo, cameras, groups


def sample_times(curve, definition):
    # Include every knot. Cap motion between samples using polynomial and FK bounds.
    rate = max(m.floor.motion.bounds(curve)[m.F[1]]['max_abs'])
    fk = definition['fk_bounds']
    speed = max(fk['velocity_mm_s'], fk['tool']['velocity_mm_s'])
    if not math.isfinite(speed) or speed <= 0 or not math.isfinite(rate) or rate <= 0:
        raise ValueError('Invalid sampling bounds')
    step = min(.1, math.radians(1) / rate, 5 / speed)
    count = math.ceil(curve.times[-1] / step)
    times = set(curve.times)
    times.update(curve.times[-1] * i / count for i in range(1, count))
    return sorted(times), step


def check_phase(station, data, direction, phase, kin, links, gripper, cargo, obstacles):
    definition = data['transfers'][direction][phase]
    curve = m.floor.motion.Curve(definition['points'])
    times, step = sample_times(curve, definition)
    parts = {**links, **gripper}
    failures = []
    queries = 0

    def intersect(t, name, moved, obstacle, other):
        nonlocal queries
        queries += 1
        volume = moved.common(other).Volume
        if not math.isfinite(volume) or volume > 1e-3:
            failures.append(dict(time_s=t, moving=name, obstacle=obstacle, overlap_mm3=volume))

    if definition['loaded']:
        start = kin.tool(list(map(math.degrees, curve.points[0][m.F[0]])))
        origin = data['bench_grip_mm' if direction == 'load' else 'car_grip_mm']
        attachment = robot.multiply(robot.inverse(start), m.pickup.placement(origin, 0))
        parts['ActiveCargo'] = native.moved(cargo, attachment)
        # Cargo and closed fingers are rigidly attached throughout the transfer.
        for name, part in gripper.items():
            intersect(0, name, part, 'ActiveCargo', parts['ActiveCargo'])

    bounds = {name: shape.BoundBox for name, shape in parts.items()}
    solids = {name: [solid.BoundBox for solid in shape.Solids] for name, shape in links.items()}
    if not all(solids.values()):
        raise ValueError('Native solid arm links required')
    previous = {}
    for index, t in enumerate(times, 1):
        q = list(map(math.degrees, curve.evaluate(t)[m.F[0]]))
        fk, tool = kin.forward(q), kin.tool(q)
        for name, shape in parts.items():
            matrix = fk[name] if name in links else tool
            # A fixed base has the same transform against the same static scene.
            if matrix == previous.get(name):
                continue
            previous[name] = matrix
            transform = native.placement(matrix).toMatrix()
            box = bounds[name].transformed(transform)
            moved = None
            candidates = (item for group, items in obstacles if box.intersect(group) for item in items)
            for obstacle, other, other_box in candidates:
                if not box.intersect(other_box):
                    continue
                if name == 'L0_Base' and obstacle == 'Mount' + data['actor']:
                    continue
                # Large compound boxes can overlap even when all their solids are separate.
                if name in solids and not any(b.transformed(transform).intersect(other_box)
                                              for b in solids[name]):
                    continue
                if moved is None:
                    moved = native.moved(shape, matrix)
                    box = moved.BoundBox
                if box.intersect(other_box) and (name not in solids or any(
                        solid.BoundBox.intersect(other_box) for solid in moved.Solids)):
                    intersect(t, name, moved, obstacle, other)
        if failures:
            break
    result = dict(station=station, direction=direction, phase=phase, passed=not failures,
                  sample_count=index, maximum_step_s=step, duration_s=curve.times[-1],
                  native_intersection_queries=queries, failures=failures[:15])
    print(json.dumps(result), flush=True)
    return result


def check_station(files, spec, station, data, grip, radius):
    actor = data['actor']
    _, scene, kin = m.actor_source(spec, actor)
    x, y, angle = spec['stations'][station]['dock_pose_mm_rad']
    dock = m.pickup.placement([x, y, 0], math.degrees(angle))
    links, cargo, cameras, obstacles = geometry(files, spec, actor, dock, grip)
    tools = {}
    for loaded, gap in ((True, 2 * radius), (False, scene['gripper']['open_gap_mm'])):
        tools[loaded] = {}
        for part in m.pickup.gripper_parts(scene, kin.p):
            sign = {'Tool': 0, 'FingerLeft': -1, 'FingerRight': 1}[part['group']]
            offset = m.pickup.placement([sign * gap / 2, 0, 0], 0)
            tools[loaded][part['id']] = native.moved(native.primitive(part['shape']), offset)
    print(station, 'native handoff checking', flush=True)
    checks = [check_phase(station, data, direction, phase, kin, links, tools[phase == 'loaded'],
                          cargo, obstacles) for direction in ('load', 'unload') for phase in PHASES]
    return cameras, checks


def run(source=OUT / 'independent-arms.json', output=OUT / 'independent-arm-clearance.json', workers=2):
    program, files, pins = inputs(source)
    _, params, _ = m.floor.vehicle_source(m.floor.load(), m.floor.layout.load(validate_builds=False))
    checks = []
    with ProcessPoolExecutor(max_workers=workers, mp_context=multiprocessing.get_context('spawn'),
                             max_tasks_per_child=1) as pool:
        jobs = [pool.submit(check_station, files, program['definition'], station, data,
                            program['cargo_grip_local_mm'], params['tube_radius'])
                for station, data in program['stations'].items() if data['kind'] == 'robot']
        for job in jobs:
            cameras, phases = job.result()
            checks.extend(phases)
    m.floor.verify(pins)
    result = dict(format='solidcraftbot.l01-independent-arm-clearance/1',
                  passed=all(check['passed'] for check in checks), checks=checks,
                  physical_camera_links_per_arm=cameras, source_files_sha256=pins,
                  excluded_contacts=['L0_Base to its own Mount support'],
                  scope='Discrete native arm, cameras, gripper and carried capped tube against '
                        'parked arms, devices, racks, adjacent tubes and docked open vehicle. '
                        'No arm self-collision, simultaneous motion or continuous clearance certificate.')
    native.write(output, result)
    if not result['passed']:
        raise SystemExit('Native L01 arm collision')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--workers', type=int, choices=(1, 2, 3), default=2)
    run(workers=parser.parse_args().workers)
