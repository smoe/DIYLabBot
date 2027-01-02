"""Bound complete interactive door swings during the independent L01 playback."""
import math

import building_fleet_lab3003_clearance as bounds
import l01_independent_fleet as fleet
import robot_spec as robot
from check_lab3003_cf01_transfer_freecad import _swept_box, lower_distance
from walkthrough_mechanisms import COLD_STORAGE


def _local_boxes(program):
    """Cover active stations, parked arms, the pedestrian and all PVA intervals."""
    duration = program['duration_s']
    traffic = program['traffic']
    radius = traffic['radius_mm']
    if not math.isfinite(radius) or radius <= 0 or duration != traffic['duration_s']:
        raise ValueError('Invalid L01 vehicle envelope or clock')
    person = traffic['person_full_envelope']
    yield 0, duration, (*person['min'], *person['max'])
    heights = []
    for job in program['jobs']:
        workspace = program['workspace_jobs'][job['station'] + ':' + job['direction']]
        if workspace['box'] != job['box'] or not 0 <= job['start_s'] < job['end_s'] <= duration:
            raise ValueError('L01 job outside the checked workspace or clock')
        # The complete arm hull includes its park pose and both handoff endpoints.
        arm = workspace['arm']
        yield 0, duration, (*arm['min'], *arm['max'])
        yield job['start_s'], job['end_s'], (*job['box']['min'], *job['box']['max'])
        vehicle = workspace['vehicle']
        heights.extend((vehicle['min'][2], vehicle['max'][2]))
    low, high = min(heights), max(heights)
    for trajectory in traffic['trajectories']:
        points = [fleet.as_point(*row) for row in trajectory['points']]
        if points[0]['time_s'] != 0 or points[-1]['time_s'] != duration:
            raise ValueError('L01 vehicle coverage must include parked times')
        for left, right in zip(points, points[1:]):
            controls = bounds.pva_control(left, right, fleet.F[:3], 3)
            x, y, _ = zip(*controls)
            # The full horizontal radius covers all yaw angles, including turns
            # between knots. The vertical extent comes from the covered vehicle.
            yield left['time_s'], right['time_s'], (
                min(x)-radius, min(y)-radius, low, max(x)+radius, max(y)+radius, high)


def door_intervals(payload, program, room_to_world, island_transform):
    """Return merged closed time intervals per door. An empty list means free."""
    lap = payload['tr01_lap']
    margins = lap['minimum_clearance_mm'], program['clearance_summary']['required_mm']
    if not all(math.isfinite(v) and v > 0 for v in margins):
        raise ValueError('Positive clearance required for L01 door checks')
    required = max(margins)
    envelopes = sorted((start, end, bounds.padded(bounds.transform_box(room_to_world, local)))
                       for start, end, local in _local_boxes(program))
    groups = {g['id']: g for g in payload['scenes']['building']['groups']}
    result = {}
    for obj in payload['objects']:
        name, joint = obj['id'], obj.get('joint', {})
        if (name not in lap['fixture_states'] or joint.get('type') != 'revolute'
                or obj.get('parent_object_id') or not (
                    obj.get('asset') in COLD_STORAGE or obj.get('mechanism') == 'room_door'
                    or 'Door' in joint.get('id', '') or 'Flap' in joint.get('id', ''))):
            continue
        # These native bodies are already in building coordinates. Only the
        # central island follows the additional rigid workcell placement.
        frame = island_transform if name.startswith('Lab3003.Island') else robot.identity()
        reference = obj['states'][obj['reference_state']]
        motion = {'type': 'revolute', 'axis': joint['axis'], 'origin': joint['origin_mm'],
                  'limits': tuple(v-reference for v in joint['limits_deg'])}
        sweep = bounds.padded(bounds.merge_boxes(
            _swept_box(bounds.body_box(groups[body]), frame, motion) for body in obj['moving_body_ids']))
        blocked = []
        for start, end, volume in envelopes:
            if lower_distance(sweep, volume) < required:
                if blocked and start <= blocked[-1][1]:
                    blocked[-1][1] = max(blocked[-1][1], end)
                else:
                    blocked.append([start, end])
        result[name] = blocked
    return result
