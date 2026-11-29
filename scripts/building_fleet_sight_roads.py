"""Direction-specific public drive proposals on the checked static building map."""
import copy
import math
import re

from building_fleet_navigation import point_in_polygon


def room_circulation(profile):
    """Validate the optional ground-floor traffic arrangement."""
    if 'ground_room_circulation' in profile:
        circuit = profile['ground_room_circulation']
        if (profile['patrol'].get('traffic_policy') != 'local_sight' or not isinstance(circuit, dict)
                or set(circuit) != {'rooms', 'entry_room', 'exit_room', 'connector_opening'}
                or type(circuit['rooms']) is not list or len(circuit['rooms']) < 2
                or any(type(room) is not str or not re.fullmatch(r'R0_[A-Za-z0-9]+', room)
                       for room in circuit['rooms'])
                or len(set(circuit['rooms'])) != len(circuit['rooms'])
                or circuit['entry_room'] not in circuit['rooms']
                or circuit['exit_room'] not in circuit['rooms']
                or circuit['entry_room'] == circuit['exit_room']
                or type(circuit['connector_opening']) is not str
                or not re.fullmatch(r'D0_[A-Za-z0-9_]+', circuit['connector_opening'])):
            raise ValueError('Invalid sight-driving room circulation')
        return circuit
    return None


def depot_passing_opening(profile):
    """Select exactly one source opening for a checked two-way depot approach."""
    opening = profile.get('ground_depot_passing_opening')
    if 'ground_depot_passing_opening' in profile and (
            profile['patrol'].get('traffic_policy') != 'local_sight' or type(opening) is not str
            or not re.fullmatch(r'D0_[A-Za-z0-9_]+', opening)):
        raise ValueError('Invalid sight-driving depot opening')
    return opening


def depot_approach_policy(profile, depot=None):
    """Bind an inner parking slot and optional outer corridor to the two-way depot door."""
    if 'ground_depot_approaches' not in profile:
        return None
    approach = profile['ground_depot_approaches']
    opening = depot_passing_opening(profile)
    options = {'inner_approach_slot', 'outer_circulation_area'}
    if (not opening or not isinstance(approach, dict) or 'depot_area' not in approach
            or options.isdisjoint(approach) or approach.keys() - (options | {'depot_area'})
            or type(approach['depot_area']) is not str
            or not re.fullmatch(r'R0_[A-Za-z0-9]+', approach['depot_area'])):
        raise ValueError('Invalid source depot approach or missing sight-driving opening')
    if 'outer_circulation_area' in approach:
        outer = approach['outer_circulation_area']
        if type(outer) is not str or not re.fullmatch(r'C0_[A-Za-z0-9]+', outer) or outer == approach['depot_area']:
            raise ValueError('The outer approach needs a distinct ground-floor corridor')
    if 'inner_approach_slot' in approach:
        slot = approach['inner_approach_slot']
        if type(slot) is not int or slot < 0:
            raise ValueError('Depot approach needs a nonnegative source slot number')
        if depot is not None and slot >= depot['slots']:
            raise ValueError('Selected approach lies outside the source slot range')
    if depot is not None:
        if profile.get('vehicle_count', depot['slots']) == depot['slots']:
            raise ValueError('The full reference fleet retains its original depot routes')
        if approach['depot_area'] not in depot['areas']:
            raise ValueError('Selected approach lies outside the source depot')
    return {'opening': opening, **approach}


def bay_departure_lane(profile):
    """An optional map-bound departure from a single waiting bay."""
    if 'bay_departure_lane' not in profile:
        return None
    lane = profile['bay_departure_lane']
    if (profile['patrol'].get('traffic_policy') != 'local_sight' or not isinstance(lane, dict)
            or set(lane) != {'level', 'waiting_slot', 'circulation_area', 'inspection_area', 'wall_body'}
            or type(lane['waiting_slot']) is not int or lane['waiting_slot'] < 0
            or any(type(lane[k]) is not str or not re.fullmatch(r'[A-Za-z0-9_]+', lane[k])
                   for k in ('level', 'circulation_area', 'inspection_area', 'wall_body'))
            or lane['circulation_area'] == lane['inspection_area']
            or not lane['wall_body'].startswith(lane['level'] + '__Wall_')):
        raise ValueError('Invalid source wall or inspection for sight-driving bay departure')
    return lane


def bay_departure_points(nav, route, lane, own, grants, goal):
    """Keep the owned bay and hub, then use the clear side of the specified hall wall."""
    points = route['points_mm']
    level, slot = lane['level'], lane['waiting_slot']
    grant = grants.get('waiting_place', {})
    if (route['level'] != level or own['level'] != level or goal.get('level') != level
            or goal.get('kind') != 'inspection_pass' or goal.get('area') != lane['inspection_area']
            or any(grant.get(k) != v for k, v in (('status', 'granted'), ('role', 'start'),
                                                  ('level', level), ('slot', slot)))):
        return points
    if slot >= len(nav.waits[level]):
        raise ValueError('Selected waiting slot is missing from the source map')
    wait = nav.waits[level][slot]
    pose = own['pose_mm_rad']
    if (math.dist(pose[:2], wait[:2]) > 1e-6 or abs(math.remainder(pose[2] - wait[2], math.tau)) > 1e-6
            or math.dist(points[0], nav.road_hubs[level]) > 1e-6):
        return points
    wall = next((g for g in nav.mesh.scene['groups'] if g['id'] == lane['wall_body']
                 and g['level_id'] == level and g['role'] == 'concept_storey_wall'), None)
    if wall is None or lane['circulation_area'] not in nav.polygons[level]:
        raise ValueError('Missing source wall or circulation area for the selected departure')
    bounds = nav.mesh.bounds(wall)
    # The modelled wall is an axis-aligned prism. Use its actual inside face,
    # including wall thickness, rather than a room polygon's wall centreline.
    low, high = bounds['min'], bounds['max']
    normal = min((0, 1), key=lambda k: high[k] - low[k])
    along = 1 - normal
    hub = points[0]
    if not low[along] < hub[along] < high[along] or low[normal] <= hub[normal] <= high[normal]:
        raise ValueError('The source road hub is not beside the selected wall')
    mesh = nav.mesh.scene
    margin = (nav.radius + nav.reserve + nav.navigation_margin_mm + mesh['linear_tessellation_deflection_mm']
              + math.sqrt(3) * mesh['maximum_float32_error_mm'])
    side = 1 if hub[normal] < low[normal] else -1
    face = low[normal] if side == 1 else high[normal]
    lateral = face - side * margin
    if (lateral - hub[normal]) * side <= 0:
        raise ValueError('No clear width between the road hub and selected wall')
    hall = nav.polygons[level][lane['circulation_area']]
    fixed = {0, 1, len(points) - 1}
    # Historical exclusive fallback spans cover the whole hall. Only the
    # sight policy uses this proposal; physical portals and speed anchors stay fixed.
    exclusive = route.get('bottleneck_spans', ())
    spans = [r for r in route.get('resources', ()) if r not in exclusive or 'crossing_mm' in r]
    for span in (*spans, *route.get('right_lane_segments', ()), *route.get('zone_segments', ())):
        fixed.update(range(span['start_index'], span['end_index'] + 1))
    changed = set()
    proposed = list(points)
    for i in range(2, len(points) - 1):
        point = points[i]
        if not low[along] < point[along] < high[along] or not point_in_polygon(point, hall):
            break
        if i in fixed:
            break
        candidate = list(point)
        candidate[normal] = lateral
        if not point_in_polygon(candidate, hall):
            raise ValueError('Bay departure lane leaves the source circulation area')
        if candidate != point:
            proposed[i] = candidate
            changed.update((i - 1, i))
    if not changed:
        raise ValueError('The selected departure has no movable public connection beside the wall')
    if any(nav._straight_hits(level, proposed[i], proposed[i + 1]) for i in changed):
        raise ValueError('Bay departure lane lacks native straight clearance')
    return proposed


def right_hand_road(navigation, route):
    """Choose the rightmost connected swept lane on the existing public route.

    Endpoints and original zone boundaries are retained. Offsets use only the
    building and the vehicle footprint. The normal downstream C2, support and
    simultaneous occupancy checks still apply to the chosen action.
    """
    original = route['points_mm']
    if len(original) < 2:
        return route
    level = route['level']
    probe = navigation
    mesh = getattr(navigation, 'mesh', None)
    if mesh is not None:
        # Extra proposal clearance accommodates smoothed bends and mesh error.
        # The immutable native sources and the independently checked 85 mm
        # operating reserve are kept on the original navigation object.
        probe = copy.copy(navigation)
        probe.reserve += (mesh.scene['linear_tessellation_deflection_mm']
                          + math.sqrt(3) * mesh.scene['maximum_float32_error_mm']
                          + navigation.config['geometry']['localization_tolerance_mm'])
        if not hasattr(navigation, '_sight_road_sweeps'):
            navigation._sight_road_sweeps = {}
        probe._straight_cache = navigation._sight_road_sweeps
    width = navigation.envelope['width_mm']
    offset = max(width + 2 * navigation.reserve, 2 * navigation.radius)
    # The lane may need to return to its original line at a narrow doorway.
    # Keep enough straight lead for the ordinary rounded route constructor.
    spacing = 2 * offset
    points = [original[0]]
    original_indices = [0]
    for start, end in zip(original, original[1:]):
        count = max(1, math.ceil(math.dist(start, end) / spacing))
        points.extend([[x + (y - x) * i / count for x, y in zip(start, end)]
                       for i in range(1, count)])
        points.append(end)
        original_indices.append(len(points) - 1)

    frozen = {0, len(points) - 1}
    home_areas = {home['area'] for home in getattr(navigation, 'homes', {}).values()
                  if home['level'] == level}
    for area in home_areas.union(route.get('one_way_areas', ())):
        polygon = navigation.polygons[level][area]
        frozen.update(i for i, point in enumerate(points) if point_in_polygon(point, polygon))
    # The legacy generator has already proved both straight lanes here.
    for lane in route.get('right_lane_segments', []):
        frozen.update(range(original_indices[lane['start_index']],
                            original_indices[lane['end_index']] + 1))

    # A narrow portal may already occupy the rightmost traversable lane. A
    # connected sequence may therefore use a full lane shift on the roomy
    # side and zero on the wall side. Always retain the original alternative.
    fractions = (1., .75, .5, .25, .125, .0625, .03125, 0.)
    choices = []
    for index, point in enumerate(points):
        if index in frozen:
            choices.append([point])
            continue
        before, after = points[index - 1], points[index + 1]
        u = [point[k] - before[k] for k in (0, 1)]
        v = [after[k] - point[k] for k in (0, 1)]
        lu, lv = math.hypot(*u), math.hypot(*v)
        if min(lu, lv) < 1e-6:
            choices.append([point])
            continue
        tx, ty = (u[k] / lu + v[k] / lv for k in (0, 1))
        norm = math.hypot(tx, ty)
        if norm < 1e-5:
            choices.append([point])
            continue
        # Cap the normal displacement beside short kinks. Near-collinear
        # boundary splits, including millimetre-long ones, share a right line.
        turn = abs(u[0] * v[1] - u[1] * v[0]) / (lu * lv)
        step = min(offset, min(lu, lv) / max(1e-6, 2 * turn))
        choices.append([[point[0] + fraction * step * ty / norm,
                         point[1] - fraction * step * tx / norm] for fraction in fractions])

    # Starting from a proved centreline, improve only when the incoming and
    # outgoing sweeps both fit. Never invent a line through an obstacle.
    offsets = [len(options) - 1 for options in choices]
    accepted = list(points)
    changed = True
    while changed:
        changed = False
        for indices in (range(1, len(points) - 1), range(len(points) - 2, 0, -1)):
            for index in indices:
                for candidate_index in range(offsets[index]):
                    candidate = choices[index][candidate_index]
                    if (not probe._straight_hits(level, accepted[index - 1], candidate)
                            and not probe._straight_hits(level, candidate, accepted[index + 1])):
                        accepted[index] = candidate
                        offsets[index] = candidate_index
                        changed = True
                        break
    if max(math.dist(before, after) for before, after in zip(points, accepted)) < (width + navigation.reserve) / 2:
        return route
    # Drop auxiliary probes on a straight line. Otherwise their spacing would
    # unnecessarily change the corner trim of an unchanged neighbouring bend.
    source_knots = set(original_indices)
    retained = []
    index_map = {}
    for i, point in enumerate(accepted):
        if i not in source_knots:
            a, b = accepted[i-1], accepted[i+1]
            u = [point[k] - a[k] for k in (0, 1)]
            v = [b[k] - point[k] for k in (0, 1)]
            if (abs(u[0]*v[1] - u[1]*v[0]) <= 1e-9*math.hypot(*u)*math.hypot(*v)
                    and u[0]*v[0] + u[1]*v[1] > 0):
                continue
        index_map[i] = len(retained)
        retained.append(point)
    original_indices = [index_map[i] for i in original_indices]
    zones = [{**zone, 'start_index': original_indices[zone['start_index']],
              'end_index': original_indices[zone['end_index']]} for zone in route['zone_segments']]
    return {'points_mm': retained, 'zone_segments': zones, 'source_indices': original_indices}


def _lift_lobby_lanes(nav, level, points, public_interior, boundaries, events):
    """Keep through traffic in opposite lanes past the reserved lift bays."""
    identity = list(range(len(points)))
    bays = getattr(nav, 'waiting_bay_polygons', {}).get(level, ())
    if not bays:
        return points, identity
    # Locate the actual lobby containing every bay and its two open ends.
    layouts = [area for area, polygon in nav.polygons[level].items()
               if all(point_in_polygon(point, polygon) for bay in bays for point in bay)]
    if len(layouts) != 1:
        return points, identity
    area = layouts[0]
    gates = [g for g in nav.portals[level] if area in g['areas']]
    if len(gates) != 2 or any(g['kind'] != 'open_boundary' for g in gates):
        return points, identity
    origin, end = (g['centre_mm'] for g in gates)
    length = math.dist(origin, end)
    if not length:
        return points, identity
    direction = [(b - a) / length for a, b in zip(origin, end)]
    right = [direction[1], -direction[0]]
    if any(abs(sum(x*y for x, y in zip(g['normal'], direction))) < 1 - 1e-6 for g in gates):
        return points, identity

    def ordinate(point, axis):
        return sum((coord - start) * component for coord, start, component in zip(point, origin, axis))

    half = min(g['opening_width_mm'] for g in gates) / 2
    occupied = [ordinate(p, right) for bay in bays for p in bay]
    sides = [(-half, min(occupied)), (max(occupied), half)]
    low, high = max(sides, key=lambda span: span[1] - span[0])
    centre_margin = (math.hypot(nav.envelope['length_mm'] / 2 + nav.reserve, nav.envelope['width_mm'] / 2 + nav.reserve)
                     + nav.config['geometry']['localization_tolerance_mm'] + getattr(nav, 'navigation_margin_mm', 0))
    separation = max(2 * nav.radius, nav.envelope['width_mm'] + 2 * nav.reserve)
    if high - low <= 2 * centre_margin + separation:
        return points, identity
    centre = (low + high) / 2
    left_lane, right_lane = centre - separation / 2, centre + separation / 2

    def lane_point(along, cross):
        return [coord + along * d + cross * r for coord, d, r in zip(origin, direction, right)]

    polygon = nav.polygons[level][area]
    stations = [ordinate(point, direction) for point in points]
    inside = {i for i in public_interior if point_in_polygon(points[i], polygon)}
    replacements = {}
    halo = centre_margin
    for first in sorted(i for i in inside if i - 1 not in inside):
        last = first
        while last + 1 in inside:
            last += 1
        a, b = stations[first - 1], stations[last + 1]
        through = a <= 1e-6 and b >= length - 1e-6 or b <= 1e-6 and a >= length - 1e-6
        same_gate = gates[0] if max(a, b) <= 1e-6 else gates[1] if min(a, b) >= length - 1e-6 else None
        if not through and same_gate is None:
            continue
        while first - 1 in public_interior and -halo < stations[first - 1] < length + halo:
            first -= 1
        while last + 1 in public_interior and -halo < stations[last + 1] < length + halo:
            last += 1
        indices = range(first, last + 1)
        if events.intersection(indices) or any(start <= first <= replacement[0] for start, replacement in replacements.items()):
            continue
        if not through:
            # A public road can briefly leave and re-enter the same corridor
            # across the same open end. Keep private spurs and all zone cuts.
            # The shortcut must fit wholly in that corridor with a native sweep.
            from building_fleet_routes import segment_in_polygon
            adjacent = next((a for a in same_gate['areas'] if a != area), None)
            corridor = nav.polygons[level].get(adjacent)
            p, q = points[first - 1], points[last + 1]
            if (corridor and not boundaries.intersection(indices) and math.dist(p, q) > 1e-6
                    and all(point_in_polygon(points[i], polygon) or point_in_polygon(points[i], corridor)
                            for i in indices)
                    and segment_in_polygon(p, q, corridor) and not nav._straight_hits(level, p, q)):
                # Removed vertices have no events or zone boundaries attached.
                # Keep source-index translation valid on the retained entry.
                replacements[first] = last, [], [-1] * len(indices)
            continue
        # Reproject a zone boundary at its exact transverse station. Preserve
        # its original source area(s), order and speed restriction. Functional
        # anchors (including lift allocations and inspections) stay immutable.
        cross = right_lane if a < b else left_lane
        zone_indices = [i for i in indices if i in boundaries]
        zone_stations = [stations[i] for i in zone_indices]
        ordered = sorted(zone_stations, reverse=a > b)
        if zone_stations != ordered or any(abs(y - x) < 1e-6 for x, y in zip(ordered, ordered[1:])):
            continue
        changed_area = any(point_in_polygon(points[i], poly) != point_in_polygon(lane_point(stations[i], cross), poly)
                      for i in zone_indices for poly in nav.polygons[level].values())
        if changed_area:
            continue
        lane_stations = sorted({-halo, length + halo, *zone_stations}, reverse=a > b)
        lane = [lane_point(v, cross) for v in lane_stations]
        edges = [points[first - 1], *lane, points[last + 1]]
        if any(nav._straight_hits(level, x, y) for x, y in zip(edges, edges[1:])):
            continue
        index_map = [min(range(len(lane)), key=lambda j: abs(lane_stations[j] - stations[i])) for i in indices]
        replacements[first] = last, lane, index_map
    if not replacements:
        return points, identity
    new, mapping = [], []
    i = 0
    while i < len(points):
        if i not in replacements:
            new.append(points[i])
            mapping.append(len(new) - 1)
            i += 1
            continue
        last, lane, indices = replacements[i]
        mapping.extend(len(new) + k for k in indices)
        new.extend(lane)
        i = last + 1
    return new, mapping


def _depot_lane_dimensions(nav, gate):
    """Use the same aperture, localization reserve and straight door leads for both joins."""
    width, body_width = gate['opening_width_mm'], nav.envelope['width_mm']
    offset = (width - body_width) / 2 - nav.reserve - nav.config['geometry']['localization_tolerance_mm']
    if 2 * offset - body_width < nav.reserve:
        return None
    reach = max(math.dist(gate['approach_mm'][0], gate['centre_mm']), 2 * (nav.radius + nav.reserve))
    return offset, reach, max(reach, width + 2 * nav.radius)


def _depot_door_lanes(nav, level, points, boundaries, events, opening):
    """Fit opposite lanes through the selected complete depot door crossing."""
    from building_fleet_routes import segment_in_polygon
    from building_fleet_sim import point_segment_distance

    identity = list(range(len(points)))
    if not opening:
        return points, identity
    gate = next((g for g in nav.portals[level] if g.get('opening') == opening), None)
    if not gate or gate['kind'] != 'door' or None in gate['approach_areas']:
        raise ValueError('The selected depot door needs two known approach areas')
    sides = gate['approach_areas']
    depots = nav.config['depot']['areas']
    if len(set(sides)) != 2 or sum(area in depots for area in sides) != 1:
        raise ValueError('The selected door must connect one depot to its approach')
    centre = gate['centre_mm']
    normal = gate['normal']
    right = [normal[1], -normal[0]]
    width = gate['opening_width_mm']
    dimensions = _depot_lane_dimensions(nav, gate)
    if dimensions is None:
        return points, identity
    offset, approach, depot_reach = dimensions
    reaches = [depot_reach if area in depots else approach for area in sides]

    def ordinate(point, axis):
        return sum((coord - start) * component for coord, start, component in zip(point, centre, axis))

    def owners(point):
        # A source zone cut can lie exactly on the common wall of both areas.
        return {area for area, polygon in nav.polygons[level].items()
                if point_in_polygon(point, polygon) or any(
                    point_segment_distance(point, a, b) <= 1e-7 for a, b in zip(polygon, polygon[1:] + polygon[:1]))}

    stations = [ordinate(p, normal) for p in points]
    cross = [ordinate(p, right) for p in points]
    def near(i):
        return -reaches[0] <= stations[i] <= reaches[1] and abs(cross[i]) < width / 2 + 1.25 * approach

    out, mapping, consumed = [], [], 0
    for k, (a, b) in enumerate(zip(stations, stations[1:])):
        if k < consumed or a * b > 0 or abs(b - a) < 1e-7:
            continue
        if abs(cross[k] + a / (a - b) * (cross[k+1] - cross[k])) > width / 2:
            continue
        before, after = k, k + 1
        while before > consumed and near(before):
            before -= 1
        while after < len(points)-1 and near(after):
            after += 1
        indices = range(before + 1, after)
        forward = b > a
        if not indices or stations[before] * stations[after] >= 0 or events.intersection(indices):
            continue
        sign = 1 if forward else -1
        def lane(s):
            return [o + s*n + sign*offset*r for o, n, r in zip(centre, normal, right)]

        cuts = [stations[i] for i in indices if i in boundaries]
        if (cuts != sorted(cuts, reverse=not forward) or
                any(abs(q-p) < 1e-7 for p,q in zip(cuts,cuts[1:])) or
                any(owners(points[i]) != owners(lane(stations[i])) for i in indices if i in boundaries)):
            continue
        knots = sorted({-reaches[0], reaches[1], *cuts}, reverse=not forward)
        strip = [lane(s) for s in knots]
        if any(nav._straight_hits(level, p, q) for p, q in zip(strip, strip[1:])):
            continue
        approaches = []
        for (p, q), area in zip(((points[before], strip[0]), (strip[-1], points[after])),
                                sides if forward else reversed(sides)):
            polygon = nav.polygons[level][area]
            if not point_in_polygon(p, polygon) or not point_in_polygon(q, polygon):
                break
            if segment_in_polygon(p, q, polygon) and not nav._straight_hits(level, p, q):
                approaches.append([])
                continue
            try:
                link = nav._area_route(level, area, p, q)
            except ValueError:
                break
            if (not link or link[0] != p or link[-1] != q or any(
                    not segment_in_polygon(x, y, polygon) or nav._straight_hits(level, x, y)
                    for x, y in zip(link, link[1:]))):
                break
            approaches.append(link[1:-1])
        if len(approaches) != 2:
            continue
        for i in range(consumed, before+1):
            mapping.append(len(out))
            out.append(points[i])
        out.extend(approaches[0])
        base = len(out)
        mapping.extend(base + min(range(len(knots)), key=lambda j: abs(knots[j] - stations[i]))
                       for i in indices)
        out.extend(strip)
        out.extend(approaches[1])
        consumed = after
    if not consumed:
        return points, identity
    mapping.extend(range(len(out), len(out) + len(points) - consumed))
    out.extend(points[consumed:])
    return out, mapping


def _depot_outer_turn(nav, level, points, strip_end, protected, axis, xy, corridor):
    """Use the connected outer side of the hallway bend beyond the split door."""
    from building_fleet_routes import segment_in_polygon

    corner = strip_end + 1
    if corner + 1 >= len(points):
        return points
    before, turn, after = points[strip_end:corner+2]
    local = [axis(p) for p in (before, turn, after)]
    (entry, side), (depth, across), (_, next_across) = local
    if not (depth > entry and next_across < across < side):
        return points
    if not all(point_in_polygon(p, corridor) for p in (before, turn, after)):
        raise ValueError('The selected depot turn must stay inside the adjacent hallway')
    if corner in protected:
        raise ValueError('The depot hallway turn cannot replace a protected event or zone cut')
    edges = [axis(p) for p in corridor]
    crossings = [s + (end-s) * (across-t) / (other-t)
                 for (s,t),(end,other) in zip(edges,edges[1:]+edges[:1])
                 if min(t,other) < across <= max(t,other)]
    outer = min((s for s in crossings if s > depth), default=None)
    if outer is None:
        raise ValueError('The depot hallway turn has no connected outer wall')

    def clear(station):
        p = xy(station, across)
        return all(segment_in_polygon(a,b,corridor) and not nav._straight_hits(level,a,b)
                   for a,b in ((before,p),(p,after)))
    margin = nav.navigation_margin_mm
    lo, hi = depth, outer - nav.radius - nav.reserve - margin
    if not clear(lo):
        raise ValueError('No checked pair of straight approaches to the depot hallway turn')
    while hi-lo > margin:
        middle = (lo + hi)/2
        if clear(middle):
            lo = middle
        else:
            hi = middle
    # Leave room for the turning corners of the complete chassis. Full C2,
    # occupied homes, static mesh and floor checks follow on the actual curve.
    proposed = lo - (nav.radius - nav.envelope['width_mm']/2) - margin
    if proposed <= depth or not clear(proposed):
        raise ValueError('The connected depot hallway has no usable wider turn')
    return points[:corner] + [xy(proposed, across)] + points[corner+1:]


def refine_depot_approach(nav, level, points, boundaries, events, policy, terminal, corner_trim_mm):
    """Refine only the outbound split lane of the selected source home bay."""
    from building_fleet_routes import segment_in_polygon

    original = points, list(range(len(points)))
    if not policy or level != nav.config['depot']['level'] or not points or not terminal:
        return original
    depot = policy['depot_area']
    home = next((h for h in nav.homes.values() if h['level'] == level and h['area'] == depot
                 and math.dist(h['pose_mm_rad'][:2], points[0]) <= 1e-6), None)
    if not home or terminal.get('level') != level:
        return original
    inner = home['slot'] == policy.get('inner_approach_slot') and terminal.get('kind') == 'capacity_home'
    hall = policy.get('outer_circulation_area')
    if not inner and hall is None:
        return original
    gate = next((g for g in nav.portals[level] if g.get('opening') == policy['opening']
                 and g['kind'] == 'door' and depot in g['approach_areas']), None)
    if gate is None:
        return original
    sides = gate['approach_areas']
    direction = 1 if sides[0] == depot else -1
    normal = [direction*v for v in gate['normal']]
    right = [normal[1], -normal[0]]
    centre = gate['centre_mm']
    dimensions = _depot_lane_dimensions(nav, gate)
    if dimensions is None:
        return original
    offset, reach, depot_reach = dimensions

    def world(station, lateral):
        return [p + station*n + lateral*r for p,n,r in zip(centre, normal, right)]

    def projected(point, axis):
        return sum((q-p)*v for p,q,v in zip(centre, point, axis))

    margin = nav.radius + nav.reserve
    inside, outside = world(-depot_reach, offset), world(reach, offset)
    entry = next((i for i,p in enumerate(points) if math.dist(p, inside) <= 1e-6), None)
    if entry is None or entry == 0:
        return original
    exit_index = next((i for i in range(entry+1,len(points)) if math.dist(points[i], outside) <= 1e-6), None)
    if exit_index is None:
        return original
    strip = points[entry:exit_index+1]
    stations = [projected(p, normal) for p in strip]
    if (any(abs(projected(p, right)-offset) > 1e-6 for p in strip)
            or any(a >= b for a,b in zip(stations,stations[1:]))):
        return original
    if hall is not None:
        if set(sides) != {depot, hall} or hall not in nav.polygons[level]:
            raise ValueError('The outer depot approach requires the adjacent source hallway')
        def axes(p):
            return projected(p, normal), projected(p, right)
        points = _depot_outer_turn(nav, level, points, exit_index, boundaries | events,
                                   axes, world, nav.polygons[level][hall])
    if not inner:
        return points, original[1]
    if entry in boundaries or entry in events:
        raise ValueError('The inner depot approach cannot replace a protected source cut')
    prev, common = points[entry-1:entry+1]
    lead = max(2*margin, 4*corner_trim_mm + nav.navigation_margin_mm)
    length = math.dist(prev, common)
    if lead >= length:
        raise ValueError('Insufficient incoming straight for the selected depot approach')
    # Keep the first bend and its complete trim exactly as before.
    retained = [a + (b-a)*lead/length for a,b in zip(prev,common)]
    depth = gate['opening_width_mm'] + margin + nav.navigation_margin_mm
    transverse = projected(common, right)
    tangent, join = world(-depth,transverse-2*margin), world(-depth,transverse)
    if -depth >= stations[1]:
        raise ValueError('The inner depot approach would reorder its next source cut')
    polygon = nav.polygons[level][depot]
    proposal = [prev, retained, tangent, join, points[entry+1]]
    if any(not segment_in_polygon(a,b,polygon) or nav._straight_hits(level,a,b)
           for a,b in zip(proposal,proposal[1:])):
        raise ValueError('The inner depot approach lacks an unobstructed source sweep')
    mapping = [i if i < entry else i+2 for i in range(len(points))]
    return points[:entry] + proposal[1:-1] + points[entry+1:], mapping


def selected_roads(navigation, level, points, zones, marks, caps, routes, cache, depot_opening=None,
                   depot_approaches=None, terminal=None, corner_trim_mm=None):
    """Refine only complete public subpaths of the selected mission candidate."""
    starts = {}
    for route in routes:
        original = route['points_mm']
        if len(original) > 1:
            starts.setdefault(tuple(original[0]), []).append(route)
    refined = [points[0]]
    indices = [0]
    public_interior = set()
    first = 0
    while first < len(points) - 1:
        match = None
        for route in starts.get(tuple(points[first]), ()):
            original = route['points_mm']
            if points[first:first + len(original)] == original:
                match = route
                break
        if match is None:
            refined.append(points[first + 1])
            indices.append(len(refined) - 1)
            first += 1
            continue
        original = match['points_mm']
        key = (level, tuple(original[0]), tuple(original[-1]))
        if key not in cache:
            cache[key] = right_hand_road(navigation, match)
        road = cache[key]
        base = len(refined) - 1
        mapping = road.get('source_indices', range(len(original)))
        refined.extend(road['points_mm'][1:])
        public_interior.update(range(base + 1, len(refined) - 1))
        indices.extend(base + index for index in mapping[1:])
        first += len(original) - 1

    # A source polygon cut can land a millimetre before a grid vertex. Two
    # bends there would force sub-millimetre trims at an ordinary doorway.
    # Retain the exact zone cut and every functional/trim anchor. Only drop
    # an unmarked public vertex if its replacement sweep clears the building.
    boundaries = {indices[z[key]] for z in zones for key in ('start_index', 'end_index')}
    event_indices = {indices[m['point_index']] for m in [*marks, *(caps or [])]}
    anchors = boundaries | event_indices
    tolerance = navigation.config['geometry']['localization_tolerance_mm']
    refined, lobby_indices = _lift_lobby_lanes(
        navigation, level, refined, public_interior, boundaries, event_indices)
    protected = {j for i, j in enumerate(lobby_indices) if i not in public_interior}
    public_interior = {lobby_indices[i] for i in public_interior} - protected
    anchors = {lobby_indices[i] for i in anchors}
    boundaries = {lobby_indices[i] for i in boundaries}
    indices = [lobby_indices[i] for i in indices]
    removed = set()
    for i in sorted(public_interior - anchors):
        if i-1 in removed:
            continue
        if any(j in boundaries and math.dist(refined[i], refined[j]) <= tolerance
               for j in (i-1, i+1)) and not navigation._straight_hits(level, refined[i-1], refined[i+1]):
            removed.add(i)
    if removed:
        kept, mapping = [], []
        for i, point in enumerate(refined):
            if i not in removed:
                kept.append(point)
            mapping.append(len(kept)-1)
        refined = kept
        indices = [mapping[i] for i in indices]

    if depot_opening:
        boundaries = {indices[z[k]] for z in zones for k in ('start_index', 'end_index')}
        events = {indices[m['point_index']] for m in [*marks, *(caps or [])]}
        refined, door_indices = _depot_door_lanes(navigation, level, refined, boundaries, events, depot_opening)
        indices = [door_indices[i] for i in indices]
        if depot_approaches:
            boundaries = {door_indices[i] for i in boundaries}
            events = {door_indices[i] for i in events}
            refined, approach_indices = refine_depot_approach(
                navigation, level, refined, boundaries, events, depot_approaches, terminal, corner_trim_mm)
            indices = [approach_indices[i] for i in indices]

    zones = [{**zone, 'start_index': indices[zone['start_index']],
              'end_index': indices[zone['end_index']]} for zone in zones]
    marks = [{**mark, 'point_index': indices[mark['point_index']]} for mark in marks]
    caps = [{**cap, 'point_index': indices[cap['point_index']]} for cap in caps or []]
    return refined, zones, marks, caps


def circulation_route(navigation, graph, original, policy):
    """Use separate single-file entry and exit doors of a connected room suite."""
    level = original['level']
    entry, exit = policy['entry_room'], policy['exit_room']
    rooms = policy['rooms']
    start, finish = original['points_mm'][0], original['points_mm'][-1]
    def room_at(point):
        return next((room for room in rooms if point_in_polygon(
            point, navigation.polygons[level][room])), None)

    origin, destination = room_at(start), room_at(finish)
    leaving = origin is not None and origin != exit and destination is None
    entering = origin is None and destination == exit
    if not leaving and not entering:
        return {**original, 'one_way_areas': rooms}
    portal = next((p for p in navigation.portals[level]
                   if p.get('opening') == policy['connector_opening']
                   and set(p['areas']) == {entry, exit}), None)
    if portal is None:
        raise ValueError('The sight circulation requires its actual source room connector')
    connector = navigation._portal(level, portal, entry)['points_mm']
    entry_anchor = navigation.inspections[level, entry]['points_mm'][0]
    exit_anchor = navigation.inspections[level, exit]['points_mm'][0]
    upstream = original if leaving else graph.route(level, start, entry_anchor)
    downstream = graph.route(level, exit_anchor, finish) if leaving else {
        'points_mm': [finish], 'zone_segments': []}

    def splice(route, area, anchor, forward):
        # Join a real point of the sealed route inside the correct source room.
        # Try a native straight before a room-constrained grid detour. Never
        # use a bounding box or a connection across an unrelated wall.
        from building_fleet_routes import segment_in_polygon
        points = route['points_mm']
        polygon = navigation.polygons[level][area]
        lengths = [0.]
        for first, last in zip(points, points[1:]):
            lengths.append(lengths[-1] + math.dist(first, last))
        eligible = sorted(
            ((lengths[i] if forward else lengths[-1] - lengths[i]) + math.dist(point, anchor), i)
            for i, point in enumerate(points) if point_in_polygon(point, polygon))
        for detour in (False, True):
            for _, i in eligible:
                a, b = (points[i], anchor) if forward else (anchor, points[i])
                if detour:
                    try:
                        link = navigation._area_route(level, area, a, b)
                    except ValueError:
                        continue
                elif segment_in_polygon(a, b, polygon):
                    link = [a, b]
                else:
                    continue
                if not any(navigation._straight_hits(level, p, q) for p, q in zip(link, link[1:])):
                    return i, link
        raise ValueError('No native-checked connection to the one-way suite in ' + area)

    i, before = splice(upstream, entry, connector[0], True)
    j, after = splice(downstream, exit, connector[1], False)
    points = [*upstream['points_mm'][:i + 1], *before[1:], connector[1], *after[1:]]
    first_exit = len(points)-1
    points.extend(downstream['points_mm'][j + 1:])
    zones = [{**z, 'end_index': min(z['end_index'], i)} for z in upstream['zone_segments']
             if z['start_index'] < i]
    zones.append({'start_index': i, 'end_index': first_exit,
                  'velocity_mm_s': navigation.config['motion']['zone_velocity_mm_s']})
    zones.extend({**z, 'start_index': first_exit + max(z['start_index'], j) - j,
                  'end_index': first_exit + z['end_index'] - j} for z in downstream['zone_segments']
                 if z['end_index'] > j)
    return {'level': level, 'points_mm': points, 'zone_segments': zones, 'one_way_areas': rooms}
