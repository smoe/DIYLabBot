"""Local timing of the independent L01 arm handoffs on the original IK knots.

The numerical checks cover joint and rigid-body dynamics between PVA knots.
The native collision check remains separate. These synthetic limits are not
a qualification of a physical arm, payload or gripper.
"""
import json
import math
from pathlib import Path

import sample_motion
import tr01_workcell as workcell

ROOT = workcell.ROOT
SOURCE = ROOT / 'model/l01-independent-fleet.demo.json'
OUTPUT = ROOT / 'exports/tr01-workcell/independent-arms.json'
motion = workcell.floor.motion
P, V, A, J = motion.FIELDS
LINEAR = sample_motion.LINEAR[1:]
ANGULAR = sample_motion.ANGULAR


def validate_settings(settings):
    if not isinstance(settings, dict) or settings.get('method') != 'local_pva_v1':
        raise ValueError('Expected local_pva_v1 arm timing')
    low, high = (settings.get(k) for k in ('minimum_subdivisions', 'maximum_subdivisions'))
    if (type(low) is not int or type(high) is not int or not 1 <= low <= high <= 256
            or high % low or (high // low) & (high // low - 1)):
        raise ValueError('Invalid FK subdivision limits')
    return low, high


def _fit(positions, steps):
    """Clamped quintic spline with continuous jerk and snap at internal knots.

    The unknowns are the interior velocity/acceleration pairs. Equating the
    two one-sided snaps and jerks yields a block-tridiagonal positive definite
    system. All coordinates share the same matrix and the same knot times.
    """
    rows = []
    for i in range(1, len(positions) - 1):
        l, r = steps[i-1:i+1]
        delta = [(b-a, c-b) for a, b, c in zip(*positions[i-1:i+2])]
        rows.append([168/l**3, 24/l**2, 192/l**3+192/r**3, 36/r**2-36/l**2, 168/r**3, -24/r**2]
                    + [360*(v/l**4+w/r**4) for v, w in delta])
        rows.append([-24/l**2, -3/l, 36/r**2-36/l**2, 9/l+9/r, 24/r**2, -3/r]
                    + [60*(w/r**3-v/l**3) for v, w in delta])
    # Store only the three adjacent pairs per row followed by all RHS values.
    for i, row in enumerate(rows):
        base = i - i % 2
        pivot = 2 + i % 2
        for j in range(0 if base else 2, pivot):
            previous = rows[base+j-2]
            offset = 2 if j < 2 else 0
            weight = row[j]
            for k in range(j, 6-offset):
                row[k] -= weight * previous[k+offset]
            for k in range(6, len(row)):
                row[k] -= weight * previous[k]
        diagonal = row[pivot]
        for k in range(pivot, len(row)):
            row[k] /= diagonal
    jets = [[0.] * len(positions[0]) for _ in range(2*len(positions))]
    for i in reversed(range(len(rows))):
        row = rows[i]
        result = jets[i+2] = row[6:]
        for j in range(3+i % 2, 6):
            other = jets[i-i % 2+j]
            for k, value in enumerate(other):
                result[k] -= row[j] * value
    t = 0.
    points = []
    for i, p in enumerate(positions):
        if i:
            t += steps[i-1]
        points.append({'time_s': t, P: p, V: jets[2*i], A: jets[2*i+1]})
    return points


def _local_factors(points, joint_caps, linear_caps):
    """Estimate time demand locally. The certificate uses the final PVA, below."""
    for a, b in zip(points, points[1:]):
        dt = b['time_s'] - a['time_s']
        ratio = 0.
        coefficients = motion.coefficients(a, b)
        for order, cap in enumerate(joint_caps, 1):
            coefficients = [motion.derivative(c) for c in coefficients]
            for u in (0., .5, 1.):
                values = [motion.polynomial(c, u) / dt**order for c in coefficients]
                ratio = max(ratio, (max(map(abs, values[:6]))/cap)**(1/order))
                if linear_caps:
                    ratio = max(ratio, (math.hypot(*values[6:])/linear_caps[order-1])**(1/order))
        yield ratio


def _smooth(values):
    return [(a+2*b+c)/4 for a, b, c in zip(values[:1]+values, values, values[1:]+values[-1:])]


def _plan(q, kin, joint_caps, linear_caps):
    # Auxiliary XYZ knots guide timing only. Recompute FK from all six axes
    # for the actual rigid-body bounds, including the carried envelope.
    nodes = q
    if linear_caps:
        nodes = [p + [row[3] for row in kin.tool(list(map(math.degrees, p)))[:3]] for p in q]
    h = []
    for a, b in zip(nodes, nodes[1:]):
        duration = max(abs(x-y) for x, y in zip(a[:6], b[:6])) / joint_caps[0]
        if duration <= 0:
            raise ValueError('Repeated arm knot')
        h.append(max(duration, math.dist(a[6:], b[6:])/linear_caps[0]) if linear_caps else duration)
    for _ in range(3):
        h = _smooth(h)
    h[0] *= 2
    h[-1] *= 2
    best = math.inf
    for _ in range(20):
        ratios = list(_local_factors(_fit(nodes, h), joint_caps, linear_caps))
        cost = sum(h)*max(ratios)
        if cost < best:
            best, chosen = cost, [t*max(ratios) for t in h]
        corrections = _smooth(_smooth(list(map(math.log, ratios))))
        h = [t*math.exp(.65*d) for t, d in zip(h, corrections)]
    return _fit(q, chosen)


def _remainders(jets, segment, h, references):
    """Upper norms of spatial derivatives 3..5 on a whole quintic piece.

    For a serial prefix, the nth rotation derivative is bounded by the
    complete Bell polynomial in the sums of |q'|,...,|q^(n)|. This follows
    by distributing derivatives over the product of rotations (unit norm)
    and repeatedly differentiating R' = R Z q' with ||Z|| = 1. A fixed
    bridge contributes its length times that prefix bound. The angular
    velocity is the sum of each preceding rotated axis times q'.
    """
    sums = [0.] * 6
    rotation = [1.] + [0.] * 5
    linear, angular = [0.]*3, [0.]*3
    for c, bridge in zip(segment, jets.bridges):
        upper = [0.]
        for order in range(1, 6):
            d = motion.derivative(c, order)
            cuts = [0., 1., *motion.real_roots(motion.derivative(d))]
            upper.append(max(abs(motion.polynomial(d, u)) for u in cuts)/h**order)
            sums[order] += upper[-1]
        for i in range(3):
            n = i+2
            angular[i] += sum(math.comb(n, k)*rotation[k]*upper[n+1-k] for k in range(n+1))
        for n in range(1, 6):
            rotation[n] = sum(math.comb(n-1, k)*rotation[k]*sums[n-k] for k in range(n))
        length = math.hypot(*(row[3] for row in bridge[:3]))
        for i in range(3):
            linear[i] += length*rotation[i+3]

    def point(local):
        lever = math.hypot(*(x+y for x, y in zip(jets.tool, local)))
        return [v + lever*rotation[i+3] for i, v in enumerate(linear)]

    return [point([0.]*3), *(point(p) for p in references), angular]


def _fk_bounds(jets, curve, references, settings):
    """Enclose every derivative norm by interpolation plus its remainder.

    For a vector f the linear interpolant on a step of width d has error
    <= d² sup ||f''|| / 8. Its norm cannot exceed the larger endpoint norm.
    Evaluate each knot from both sides, so jerk need not be continuous.
    """
    low, high = validate_settings(settings)
    totals = [[0.]*3 for _ in range(len(references)+2)]
    counts = []
    for i, segment in enumerate(curve.segments):
        a, b = curve.times[i:i+2]
        remainders = _remainders(jets, segment, b-a, references)
        observed = [[0.]*3 for _ in totals]
        count, start, stride = low, 0, 1
        while True:
            for k in range(start, count+1, stride):
                t = b if k == count else a+(b-a)*k/count
                state = curve.evaluate(t, side='left' if k == count else 'right')
                fk = jets.evaluate(state, references)
                for j, values in enumerate([fk, *fk['points'], fk]):
                    for m, key in enumerate(ANGULAR if j == len(totals)-1 else LINEAR):
                        observed[j][m] = max(observed[j][m], math.hypot(*values[key]))
            multiplier = ((b-a)/count)**2/8
            envelope = [[x+multiplier*y for x, y in zip(row, error)]
                        for row, error in zip(observed, remainders)]
            if count == high or all(bound[0] <= max(1., sample[0]*1.02)
                                    for sample, bound in zip(observed[:-1], envelope[:-1])):
                break
            count, start, stride = 2*count, 1, 2
        counts.append(count)
        for row, bound in zip(totals, envelope):
            for j, value in enumerate(bound):
                row[j] = max(row[j], value)
    return {'scope': 'numeric_interpolation_with_analytic_derivative_remainder',
            'formal_floating_point_certificate': False, 'intervals': sum(counts),
            'segment_subdivisions': counts, 'tool': dict(zip(LINEAR, totals[0])),
            'points': [dict(zip(LINEAR, row)) for row in totals[1:-1]],
            **dict(zip(ANGULAR, totals[-1])),
            **{key: max(row[i] for row in totals[:-1]) for i, key in enumerate(LINEAR)}}


def _check(points, kin, jets, references, settings, profile, caps):
    curve = motion.Curve(points)
    limits = profile['limits']
    if curve.times[0] != 0. or any(any(node[k]) for node in (points[0], points[-1]) for k in (V, A)):
        raise ValueError('Arm path must start and finish at rest')
    joint = motion.bounds(curve)
    for lo, hi, allowed in zip(joint[P]['min'], joint[P]['max'], kin.limits):
        if math.degrees(lo) < allowed[0]-1.e-7 or math.degrees(hi) > allowed[1]+1.e-7:
            raise ValueError('Retimed arm exceeds joint position range')
    fk = _fk_bounds(jets, curve, references, settings)
    factors = [(max(joint[k]['max_abs'])/cap)**(1/n)
               for n, (k, cap) in enumerate(zip((V, A, J), caps), 1)]
    if references:
        factors.extend((fk[key]/limits['sample_translation'][key])**(1/n)
                       for n, key in enumerate(LINEAR, 1))
        for n, (key, name) in enumerate(zip(ANGULAR,
                ('velocity_deg_s', 'acceleration_deg_s2', 'jerk_deg_s3')), 1):
            factors.append((fk[key]/math.radians(limits['sample_rotation'][name]))**(1/n))
    return curve, joint, fk, max(factors)


def _phase(original, kin, jets, references, settings, profile):
    loaded = bool(references)
    limits = profile['limits']
    caps = [limits['arm_loaded' if loaded else 'arm_empty'][k]
            for k in ('velocity_rad_s', 'acceleration_rad_s2', 'jerk_rad_s3')]
    linear = [limits['sample_translation'][k] for k in LINEAR] if loaded else []
    points = _plan([p[P] for p in original['points']], kin, caps, linear)
    # A local estimate never grants acceptance. Apply a final global correction
    # if required and repeat all interval checks after the JSON roundtrip.
    for _ in range(3):
        points = json.loads(json.dumps(points, allow_nan=False))
        curve, joint, fk, factor = _check(points, kin, jets, references, settings, profile, caps)
        if factor <= 1.:
            break
        points = motion.scale(points, factor*1.00001)
    else:
        raise ValueError('Arm PVA still exceeds dynamic limits')
    proof = workcell.validation.no_stop(curve, 0., curve.times[-1], jets, references, profile['routes'])
    return {'points': points, 'duration_s': curve.times[-1], 'joint_bounds': joint,
            'fk_bounds': fk, 'loaded': loaded, 'no_stop': proof,
            'timing': {'method': settings['method'], 'global_time_optimality_proved': False,
                       'previous_duration_s': original['duration_s'], 'final_limit_time_factor': factor}}


def optimize(program, settings):
    """Replace independent fleet arm channels only, preserving every spatial knot."""
    validate_settings(settings)
    s = program['definition']
    profile = json.loads(workcell.floor.assembly.validate_reference(s['limits_reference']).read_text())
    floor = workcell.floor
    spec, params, variant = floor.vehicle_source(floor.load(), floor.layout.load(validate_builds=False))
    tube = workcell.tube_geometry(floor.vehicle.expanded(spec, params, variant),
                                  s['cargo_slot_body'], s['cargo_grip_offset_from_top_mm'])
    r = tube['radius_mm']
    corners = [[x, y, z] for x in (-r, r) for y in (-r, r) for z in tube['tool_axial_bounds_mm']]
    for station in ('CF01', 'DNA', 'QC'):
        data = program['stations'][station]
        kin = workcell.actor_source(s, data['actor'])[2]
        jets = sample_motion.KinematicJets(kin)
        for direction in ('load', 'unload'):
            transfer = data['transfers'][direction]
            for name in ('empty_in', 'loaded', 'empty_out'):
                transfer[name] = _phase(transfer[name], kin, jets, corners if name == 'loaded' else [],
                                        settings, profile)


def main():
    digest = workcell.floor.robot.digest
    report = json.loads((ROOT/'cad/tr01-workcell/shared-build-report.json').read_text())
    path = report['files']['program']
    sources = {k: v for k, v in report['source_files_sha256'].items()
               if k not in ('scripts/tr01_workcell_player.html', 'scripts/render_tr01_workcell.py')}
    sources[path] = report['artifact_sha256']['program']
    for file in (SOURCE, Path(__file__).resolve()):
        sources[str(file.relative_to(ROOT))] = digest(file)
    workcell.floor.verify(sources)
    program = json.loads((ROOT/path).read_text())
    optimize(program, json.loads(SOURCE.read_text())['arm_timing'])
    workcell.floor.verify(sources)
    result = {'stations': program['stations'], 'source_files_sha256': sources}
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(result, allow_nan=False, separators=(',', ':'))+'\n')
    for key, station in result['stations'].items():
        for direction, phases in station.get('transfers', {}).items():
            print(key, direction, sum(phase['duration_s'] for phase in phases.values()))


if __name__ == '__main__':
    main()
