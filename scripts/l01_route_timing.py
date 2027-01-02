"""Aisle travel with independent yaw on the omnidirectional TR01 chassis."""
import copy
import math

import l01_opposing_traffic as traffic
from l01_dock_timing import interval_dynamics


class DockHeadings:
    """Orient from the source dock to the destination over the whole trip.

    The yielding mission has identical dock headings, so backing up or taking
    the long way around cannot change its final attitude.
    """
    def __init__(self, ring, mission, motion, stations):
        self.ring = ring
        self.length, self.step, self.ends = ring.length, ring.step, ring.ends
        self.station, self.project = ring.station, ring.project
        self.start = ring.station(motion, mission['from'])
        goal = ring.station(motion, mission['to'])
        sign = mission['initial_direction']
        length = sign * ((goal-self.start)*sign % ring.length)
        self.yaw = stations[mission['from']]['dock_pose_mm_rad'][2]
        target = stations[mission['to']]['dock_pose_mm_rad'][2]
        self.rate = math.remainder(target-self.yaw, 2*math.pi) / length
        if sign < 0 and self.rate != 0:
            raise ValueError('Reversible mission needs compatible dock headings')

    def evaluate(self, s):
        p, d1, d2 = self.ring.evaluate(s)
        p[2] = self.yaw + (s-self.start)*self.rate
        d1[2], d2[2] = self.rate, 0.
        return p, d1, d2


class AisleController(traffic.MissionController):
    """Account for curvature when the stop before reversing is near a bend."""

    def new_driver(self, start):
        driver = super().new_driver(start)
        if self.direction == self.mission['initial_direction']:
            return driver
        # The local yield rule changes direction only at rest. Use the same
        # PVA recorder and integration times to size the new launch ramp.
        # This is an offline limit calculation, never a clearance observation.
        dt = self.cfg['integration_step_s']
        limit = self.limits['jerk']
        for _ in range(6):
            clock = traffic.floor.motion.Curve(traffic.floor.motion.rest_to_rest(
                driver.goal-driver.y, self.limits['velocity'], self.limits['acceleration'],
                self.limits['jerk']))
            ramp_end = clock.times[3]
            trial = copy.copy(self)
            trial.history = []
            trial.driver = super().new_driver(start)
            trial.driver.set_plan(clock, 0., 'driving')
            trial.record(0., start, 0., 0.)
            for i in range(math.ceil(ramp_end/dt)):
                trial.advance(i*dt, (i+1)*dt)
            peak = interval_dynamics(traffic.floor.motion.Curve(trial.history),
                                     self.radius)['linear']['jerk']
            if peak <= limit * (1+1e-6):
                return driver
            # Reserve the excess Cartesian jerk for the path curvature.
            jerk = self.limits['jerk'] - (peak-limit)
            if jerk <= 0:
                break
            self.limits = {**self.limits, 'jerk': jerk}
            driver = super().new_driver(start)
        raise ValueError('No jerk budget for curved launch after yielding')


def controller(mission, ring, motion, stations, profile, radius, rule):
    path = DockHeadings(ring, mission, motion, stations)
    k = abs(path.rate)
    limits = motion['limits']
    # Reserve the simultaneous rotational contribution at the outermost
    # carried point. The final curved Cartesian export is checked separately.
    point = limits['carried_points']
    use = profile['controller']['motion_limit_utilization']
    def cap(key, nonlinear):
        linear = limits['linear'][key]
        angular = limits['angular'][key] / k if k else math.inf
        return use * min(linear, angular, (point[key]-radius*nonlinear)/(1+radius*k))
    v = cap('velocity', 0.)
    a = cap('acceleration', (k*v)**2)
    j = cap('jerk', 3*k*k*v*a+(k*v)**3)
    cfg = {**profile['sensor'], **profile['controller'], 'desired_speed_mm_s': v}
    if min(v, a, j) <= 0 or v > cfg['maximum_obstacle_closing_speed_mm_s']:
        raise ValueError('Unsupported local motion or sensor envelope')
    return AisleController(mission, path, motion, cfg,
                                     dict(velocity=v, acceleration=a, jerk=j), radius, rule)
