"""Plan the use of CF01 against its synthetic fixture without running a job."""
import math

import assembly_model
import centrifuge_model as station
import centrifuge_protocol as protocol
import cf01_rack_batch as fixture
from lab_routine_samples import sample_selection
from lab_routine_temperature import plan_staging, temperature_range
import synthetic_workspace as workspace


REQUIRED_FIELDS = {'samples', 'rcf_x_g', 'duration_s', 'overflow_policy'}
RAMP_FIELDS = ('acceleration_rpm_s', 'braking_rpm_s')
OPTIONAL_FIELDS = {*RAMP_FIELDS, 'temperature', 'staging'}
OVERFLOW_POLICIES = ('sequential_batches', 'single_load_required')


def _positive_number(value, name):
    try:
        valid = type(value) in (int, float) and value > 0 and math.isfinite(value)
    except OverflowError:
        valid = False
    if not valid:
        raise ValueError(f'{name} must be a finite positive number')
    return value


def _inputs(parameters):
    if (not isinstance(parameters, dict) or not REQUIRED_FIELDS <= parameters.keys()
            or not parameters.keys() <= REQUIRED_FIELDS | OPTIONAL_FIELDS):
        raise ValueError('Centrifuge needs samples, rcf_x_g, duration_s and overflow_policy, with optional ramps, temperature and staging')
    result = {**parameters, 'samples': sample_selection(parameters['samples'])}
    if result['overflow_policy'] not in OVERFLOW_POLICIES:
        raise ValueError('Unknown CF01 overflow policy')
    for name in ('rcf_x_g', 'duration_s'):
        _positive_number(result[name], name)
    for name in RAMP_FIELDS:
        value = result.setdefault(name, None)
        if value is not None:
            _positive_number(value, name)
    return result


def plan_centrifuge(parameters):
    """Group the requested sample identities using the pinned full-rotor mock."""
    parameters = _inputs(parameters)
    chamber = temperature_range(parameters.get('temperature'), 'centrifuge chamber temperature')
    staging_request, staging = plan_staging(parameters.get('staging'))
    if 'temperature' in parameters:
        parameters['temperature'] = chamber
    if 'staging' in parameters:
        parameters['staging'] = staging_request
    batch_fixture = fixture.load()
    workspace_path = assembly_model.validate_reference(batch_fixture['workspace'])
    pinned_station = workspace.load(workspace_path)['devices']['CF01']['source']
    station_path = assembly_model.validate_reference(pinned_station)
    if station_path != station.SOURCE.resolve():
        raise ValueError('The CF01 batch fixture and planner must refer to the same station source')
    spec = station.load(station_path)
    rotor = spec['rotor']
    capacity = rotor['slots']
    required = len(batch_fixture['samples'])
    qualification = batch_fixture['simulation_qualification']

    blockers = []
    for name in RAMP_FIELDS:
        if parameters[name] is not None:
            blockers.append({'code': 'requires_supported_ramp', 'parameter': name,
                             'message': 'The current CF01 simulator cannot apply an explicit ramp.'})
    if chamber is not None:
        blockers.extend([
            {'code': 'requires_centrifuge_temperature_control', 'parameter': 'temperature',
             'message': 'The current CF01 contract has no chamber temperature control.'},
            {'code': 'requires_chamber_temperature_evidence', 'parameter': 'temperature',
             'message': 'The requested chamber range requires its own temperature evidence.'},
        ])
    if staging is not None:
        blockers.extend(staging['blockers'])

    rcf = parameters['rcf_x_g']
    rcf_limit = min(rotor['target_rcf_x_g'], qualification['assembly_rcf_x_g'], qualification['tube_rcf_x_g'])
    rpm_limit = min(qualification['rotor_rpm'], qualification['drive_rpm'])
    radius = station.parameters(spec)['bottom_radius']
    rpm = station.rpm_for_rcf(rcf, radius) if rcf <= rcf_limit else None
    if rpm is None or rpm > rpm_limit:
        blockers.append({'code': 'requires_supported_spin_setting', 'parameter': 'rcf_x_g',
                         'message': 'The requested RCF exceeds the current CF01 fixture RCF or RPM limit.'})

    samples = parameters['samples']
    single_load = parameters['overflow_policy'] == 'single_load_required'
    group_size = len(samples) if single_load else capacity
    batches = []
    global_blockers = bool(blockers)
    for index, start in enumerate(range(0, len(samples), group_size), start=1):
        group = samples[start:start + group_size]
        batch_id = f'CF01.Batch{index:02d}'
        status = 'blocked' if global_blockers else 'planned'
        if len(group) > capacity:
            blockers.append({'code': 'requires_single_load_capacity', 'batch_id': batch_id,
                             'selected_count': len(group), 'rotor_slots': capacity,
                             'message': 'The selection needs more rotor places than a single load provides.'})
            status = 'blocked'
        elif len(group) != required:
            blockers.append({'code': 'requires_full_rotor_load', 'batch_id': batch_id,
                             'selected_count': len(group), 'required_count': required,
                             'message': 'The CF01 mock waits for a complete compatible load; no samples are added.'})
            status = 'waiting_for_full_load'
        batches.append({'id': batch_id, 'index': index, 'status': status, 'samples': group})

    settings = None if blockers else {
        'rcf_x_g': rcf, 'derived_rpm': rpm, 'duration_s': parameters['duration_s'],
        'acceleration_rpm_s': None, 'braking_rpm_s': None,
    }
    result = {
        'routine_id': 'Centrifuge', 'parameters': parameters, 'status': 'blocked' if blockers else 'planned',
        'capacity': {'rotor_slots': capacity, 'mock_required_slots': required},
        'batches': batches, 'blockers': blockers, 'settings': settings, 'performed': False,
        'execution_prerequisites': ['current_total_vessel_masses', 'confirmed_opposite_pair_balance',
                                    'seated_closed_tubes', 'locked_lid_clear_arm_and_parked_lift'],
        'sources': {path.relative_to(station.ROOT).as_posix(): station.digest(path)
                    for path in (fixture.SOURCE, workspace_path, station_path, protocol.SOURCE)},
    }
    if staging is not None:
        result['staging'] = staging
    return result
