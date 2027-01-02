"""Direct L01 station approaches using the existing floor-vehicle limits."""
import math

import tr01_floor_motion as floor


KINDS = ('linear', 'angular', 'carried_points')
METRICS = ('velocity', 'acceleration', 'jerk')


def interval_dynamics(curve, radius):
    """Combine conservative rigid-body bounds only within each PVA interval.

    The extrema of a translation on one leg and of a turn on a different
    leg need not be added together. Each interval includes both of its
    endpoints, so adjacent pieces cover both one-sided jerk values.
    """
    if type(radius) not in (int, float) or not math.isfinite(radius) or radius <= 0:
        raise ValueError('Positive vehicle radius required')
    result = {kind: dict.fromkeys(METRICS, 0.) for kind in KINDS}
    for a, b in zip(curve.points, curve.points[1:]):
        bounds = floor.dynamics(floor.motion.Curve([a, b]), radius)
        for kind in KINDS:
            for name in METRICS:
                result[kind][name] = max(result[kind][name], bounds[kind][name])
    return {
        **result,
        'radius_mm': radius,
        'method': 'Maximum of polynomial component and rigid-yaw point bounds per PVA interval, both jerk sides',
    }


def _clock(length, source):
    """Snap the seven S-curve phases to the clock before generating PVA."""
    quantum = source['curve']['time_quantum_s']
    limits = source['limits']
    speed, acceleration, jerk = (min(limits[k][name] for k in ('linear', 'carried_points'))
                                 for name in METRICS)
    speed = min(speed, source['curve']['nominal_speed_mm_s'])
    reference = floor.motion.rest_to_rest(length, speed, acceleration, jerk)
    # All three direct L01 legs attain the speed cap with a cruise interval.
    # Recompute the limits from the rounded ramp and cruise durations. A
    # simple timestamp edit would invalidate the velocity/acceleration jets.
    if len(reference) != 8:
        raise ValueError('L01 docking requires a full seven-phase S-curve')
    t = [p['time_s'] for p in reference]
    ramp = math.ceil(t[1] / quantum) * quantum
    rise = ramp + math.ceil((t[2] - t[1]) / quantum) * quantum
    cruise = (math.floor((t[4] - t[3]) / quantum) + 1) * quantum
    speed = length / (ramp + rise + cruise)
    acceleration = speed / rise
    return floor.motion.rest_to_rest(length, speed, acceleration, acceleration / ramp)


def _approach(program, station, source):
    original = program['approaches'][station]
    radius = original['dynamics']['radius_mm']
    start = original['points'][0]['pose_mm_rad'][:2]
    dock = program['definition']['stations'][station]['dock_pose_mm_rad']
    length = math.dist(start, dock[:2])
    clock = _clock(length, source)
    direction = [(b - a) / length for a, b in zip(start, dock[:2])]
    quantum = source['curve']['time_quantum_s']
    position, velocity, acceleration = floor.F[:3]
    nodes = []
    for p in clock:
        nodes.append({
            'time_s': round(p['time_s'] / quantum) * quantum,
            position: [a + u * p[position][0] for a, u in zip(start, direction)] + [dock[2]],
            velocity: [u * p[velocity][0] for u in direction] + [0.],
            acceleration: [u * p[acceleration][0] for u in direction] + [0.],
        })
    nodes[-1][position] = list(dock)
    curve = floor.motion.Curve(nodes)
    proof = floor.no_stop(curve)
    if not proof['passed']:
        raise ValueError('Internal docking stop: ' + station)
    dynamics = interval_dynamics(curve, radius)
    for kind in KINDS:
        for name in METRICS:
            if dynamics[kind][name] > source['limits'][kind][name]:
                raise ValueError(f'Excessive {kind} {name} while docking at {station}')
    return {
        'id': original['id'], 'from': station, 'to': station,
        'duration_s': curve.times[-1], 'points': floor.public(nodes),
        'dynamics': dynamics, 'no_stop': proof,
    }


def optimize(program, settings):
    """Install direct approach curves for the three robotic stations only."""
    if settings != {'mode': 'direct_dock_heading'}:
        raise ValueError('Explicit direct docking with station heading required')
    source = floor.load()
    routes = {name: _approach(program, name, source) for name in ('DNA', 'CF01', 'QC')}
    program['approaches'].update(routes)
