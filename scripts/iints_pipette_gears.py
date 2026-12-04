"""Illustrative equal spur gears and clearance checks for the SP03 drive."""

import math


def gear_radii(teeth, module_mm, pressure_angle_deg):
    """Return pitch, base, addendum and root radii in millimetres."""
    if type(teeth) is not int or teeth < 6:
        raise ValueError('Expected at least six gear teeth')
    if not math.isfinite(module_mm) or module_mm <= 0:
        raise ValueError('Gear module must be positive')
    if not math.isfinite(pressure_angle_deg) or not 0 < pressure_angle_deg < 45:
        raise ValueError('Expected a pressure angle between zero and 45 degrees')
    pitch = teeth * module_mm / 2
    base = pitch * math.cos(math.radians(pressure_angle_deg))
    return pitch, base, pitch + module_mm, pitch - 1.25 * module_mm


def gear_outline(teeth, module_mm, pressure_angle_deg, backlash_mm, phase_deg=0):
    """Return an open CCW XZ polygon, with a tooth centred on +X at zero phase.

    Positive phase turns from +X toward +Z. Half the pair's circular backlash
    is removed from each gear's pitch-circle tooth thickness. Sampled involute
    flanks join circular tip and root outlines. The short connections below
    the base circle are radial, so this is not a cutter-generated root fillet.
    """
    pitch, base, tip, root = gear_radii(teeth, module_mm, pressure_angle_deg)
    if not math.isfinite(backlash_mm) or not 0 <= backlash_mm < math.pi * module_mm:
        raise ValueError('Backlash must be nonnegative and below one circular pitch')
    if not math.isfinite(phase_deg):
        raise ValueError('Gear phase must be finite')

    tooth_pitch = math.tau / teeth
    pressure_angle = math.radians(pressure_angle_deg)
    half_tooth_at_pitch = (math.pi * module_mm - backlash_mm) / (4 * pitch)
    pitch_involute = math.tan(pressure_angle) - pressure_angle
    first_roll = math.sqrt((max(root, base) / base) ** 2 - 1)
    last_roll = math.sqrt((tip / base) ** 2 - 1)

    flank = []
    for index in range(4):
        roll = first_roll + (last_roll - first_roll) * index / 3
        radius = base * math.hypot(1, roll)
        half_tooth = half_tooth_at_pitch + pitch_involute - (roll - math.atan(roll))
        flank.append((radius, half_tooth))
    if not 0 < flank[-1][1] <= flank[0][1] < tooth_pitch / 2:
        raise ValueError('Gear dimensions leave no positive tip or root gap')

    tooth = [(radius, -half_angle) for radius, half_angle in flank]
    if root < base:
        tooth.insert(0, (root, -flank[0][1]))
    tooth.append((tip, 0))
    tooth.extend((radius, half_angle) for radius, half_angle in reversed(flank))
    if root < base:
        tooth.append((root, flank[0][1]))
    tooth.append((root, tooth_pitch / 2))

    phase = math.radians(phase_deg % 360)
    points = []
    for index in range(teeth):
        centre = phase + index * tooth_pitch
        for radius, angle in tooth:
            points.append([radius * math.cos(centre + angle), radius * math.sin(centre + angle)])
    return points


def _edges(outline, angle, centre_x, min_x, max_x):
    """Rotate and keep edges that can approach the opposing gear."""
    cosine, sine = math.cos(angle), math.sin(angle)
    points = [(centre_x + x * cosine - z * sine, x * sine + z * cosine)
              for x, z in outline]
    edges = []
    for a, b in zip(points, points[1:] + points[:1]):
        left, right = sorted((a[0], b[0]))
        if right >= min_x and left <= max_x:
            bottom, top = sorted((a[1], b[1]))
            edges.append((a, b, left, right, bottom, top))
    return edges


def _point_distance_squared(point, start, end):
    dx, dz = end[0] - start[0], end[1] - start[1]
    px, pz = point[0] - start[0], point[1] - start[1]
    fraction = min(1.0, max(0.0, (px * dx + pz * dz) / (dx * dx + dz * dz)))
    return (px - fraction * dx) ** 2 + (pz - fraction * dz) ** 2


def _orientation(a, b, c):
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def _clearance(outline, output_x, tip, motor_phase, output_phase, limit):
    """Minimum edge distance capped at limit, zero for intersection or contact."""
    motor = _edges(outline, motor_phase, 0, output_x - tip - limit, output_x + tip + limit)
    output = _edges(outline, output_phase, output_x, -tip - limit, tip + limit)
    best = limit ** 2
    for a, b, left, right, bottom, top in motor:
        for c, d, other_left, other_right, other_bottom, other_top in output:
            dx = max(0, left - other_right, other_left - right)
            dz = max(0, bottom - other_top, other_bottom - top)
            if dx * dx + dz * dz >= best:
                continue
            if dx == 0 and dz == 0 and (
                _orientation(a, b, c) * _orientation(a, b, d) <= 0
                and _orientation(c, d, a) * _orientation(c, d, b) <= 0
            ):
                return 0.0
            best = min(best, _point_distance_squared(a, c, d), _point_distance_squared(b, c, d),
                       _point_distance_squared(c, a, b), _point_distance_squared(d, a, b))
    return math.sqrt(best)


def check_mesh(teeth, module_mm, pressure_angle_deg, backlash_mm, samples_per_tooth=96):
    """Check both meshes over one cyclic tooth period of ideal 1:1 motion.

    Equal outlines have equal area, so neither can contain the other whenever
    both closed boundaries are disjoint. Both output gears start at half a
    tooth pitch and rotate in the direction opposite to the motor. Checking
    one complete period covers both directions of rotation.

    The intersample bound subtracts the maximum combined motion of the two
    addendum-radius points to the nearest sampled pose. This verifies modeled
    polygon clearance, not loaded tooth contact, tolerances or manufacturing.
    """
    if teeth % 2:
        raise ValueError('The symmetric three-gear check requires even tooth counts')
    if type(samples_per_tooth) is not int or samples_per_tooth < 2:
        raise ValueError('Expected at least two samples per tooth period')
    pitch, _, tip, root = gear_radii(teeth, module_mm, pressure_angle_deg)
    outline = gear_outline(teeth, module_mm, pressure_angle_deg, backlash_mm)
    tooth_pitch = math.tau / teeth
    angular_step = tooth_pitch / samples_per_tooth
    sampled = {}
    for side, output_x in (('left', -2 * pitch), ('right', 2 * pitch)):
        sampled[side] = min(
            _clearance(outline, output_x, tip, index * angular_step,
                       tooth_pitch / 2 - index * angular_step, module_mm)
            for index in range(samples_per_tooth)
        )
    unsampled_motion = 4 * tip * math.sin(angular_step / 4)
    bound = min(sampled.values()) - unsampled_motion
    return {
        'passed': bound > 1e-8,
        'samples_per_mesh': samples_per_tooth,
        'centre_distance_mm': 2 * pitch,
        'output_phase_deg': 180 / teeth,
        'addendum_radius_mm': tip,
        'root_radius_mm': root,
        'tip_root_radial_clearance_mm': 2 * pitch - tip - root,
        'sampled_clearance_mm_capped_at_module': sampled,
        'intersample_motion_bound_mm': unsampled_motion,
        'continuous_clearance_lower_bound_mm': bound,
        'scope': 'Unloaded clearance of nominal polygon outlines; ideal 1:1 external meshes.',
    }
