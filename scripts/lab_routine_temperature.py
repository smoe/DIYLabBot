"""Shared temperature requirements and staging decisions for routine plans."""
import math

from async_transport_domain import exact, ident, require


TEMPERATURE_FIELDS = 'min_deg_c max_deg_c'
STAGING_FIELDS = 'policy method endpoint_id sample_temperature max_wait_s'


def _finite(value):
    try:
        return type(value) in (int, float) and math.isfinite(value)
    except OverflowError:
        return False


def temperature_range(value, label):
    if value is None:
        return None
    exact(value, TEMPERATURE_FIELDS, label)
    low, high = (value[name] for name in TEMPERATURE_FIELDS.split())
    require(_finite(low) and _finite(high) and -273.15 <= low <= high,
            f'Finite ordered {label} bounds required')
    return {'min_deg_c': low, 'max_deg_c': high}


def plan_staging(value):
    """Project a requested place and condition without confirming either."""
    if value is None:
        return None, None
    exact(value, STAGING_FIELDS, 'sample staging')
    policy, method, endpoint = (value[name] for name in ('policy', 'method', 'endpoint_id'))
    require(policy in ('hold_on_vehicle', 'set_down'), 'Unknown sample staging policy')
    require(method in ('ice_bath', 'ambient'), 'Ice bath or ambient staging method required')
    sample_temperature = temperature_range(value['sample_temperature'], 'staged sample temperature')
    max_wait = value['max_wait_s']
    require(max_wait is None or (_finite(max_wait) and max_wait >= 0),
            'Staging maximum wait must be finite and nonnegative or null')

    if policy == 'hold_on_vehicle':
        require(endpoint is None, 'On-vehicle staging cannot claim a set-down endpoint')
        reservation = 'retained'
        prerequisites = ['confirmed_vehicle_parking_place', 'confirmed_payload_still_on_vehicle']
        blockers = [{'code': 'requires_confirmed_on_vehicle_staging', 'parameter': 'staging',
                     'message': 'Confirm the vehicle parking place and retained payload before staging.'}]
    else:
        require(endpoint is not None, 'Set-down staging requires an endpoint')
        ident(endpoint)
        reservation = 'release_after_confirmed_handoff'
        prerequisites = ['bound_free_staging_endpoint', 'matching_payload_handoff_receipt',
                         'confirmed_staging_custody', 'confirmed_empty_vehicle_load_bay']
        blockers = [{'code': 'requires_confirmed_staging_handoff', 'parameter': 'staging',
                     'message': 'Confirm the set-down place, payload handoff and empty load bay before releasing the vehicle.'}]

    if sample_temperature is not None:
        prerequisites.append('staged_sample_temperature_evidence')
        blockers.append({'code': 'requires_staged_sample_temperature_evidence', 'parameter': 'staging.sample_temperature',
                         'message': 'The staging method alone does not establish sample temperature.'})
    if max_wait is not None:
        prerequisites.append('staging_elapsed_time_evidence')
        blockers.append({'code': 'requires_staging_elapsed_time_evidence', 'parameter': 'staging.max_wait_s',
                         'message': 'The elapsed staging time must be established against the requested maximum.'})

    return ({**value, 'sample_temperature': sample_temperature},
            {'vehicle_reservation': reservation, 'vehicle_released': False, 'conditions_verified': False,
             'prerequisites': prerequisites, 'blockers': blockers})
