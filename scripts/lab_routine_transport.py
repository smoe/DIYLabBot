"""Validate identity and environmental requirements for sample transport planning."""
from async_transport_domain import ident, require
from lab_routine_samples import sample_selection
from lab_routine_temperature import plan_staging, temperature_range


PARAMETERS = {'mode', 'carrier_id', 'source_endpoint', 'target_endpoint', 'samples', 'temperature'}


def _manifest(rows, mode, carrier):
    samples = sample_selection(rows)
    require(mode != 'single_sample' or len(samples) == 1, 'Single-sample transport requires exactly one vessel')
    require(all(carrier not in (row['sample_id'], row['vessel_id']) for row in samples),
            'The carrier needs an identity distinct from its sample and vessel')
    require(mode != 'rack' or all(row['rack_id'] == carrier for row in samples),
            'Every rack manifest row must identify the selected carrier rack')
    return sorted(samples, key=lambda row: (row['rack_id'], row['slot_id']))


def plan_transport(parameters):
    """Return a structured plan without building or dispatching a transport job."""
    require(isinstance(parameters, dict) and PARAMETERS <= parameters.keys() <= PARAMETERS | {'staging'},
            'Exact sample transport parameters required')
    mode = parameters['mode']
    require(mode in ('rack', 'single_sample'), 'Rack or single-sample transport mode required')
    carrier = ident(parameters['carrier_id'])
    source = ident(parameters['source_endpoint'])
    target = ident(parameters['target_endpoint'])
    require(source != target, 'Transport requires distinct source and target endpoints')
    samples = _manifest(parameters['samples'], mode, carrier)
    temperature = temperature_range(parameters['temperature'], 'transport temperature')
    staging_request, staging = plan_staging(parameters.get('staging'))

    blockers = ['physical_transport_unbound']
    if mode == 'single_sample':
        blockers.append('single_carrier_binding_unavailable')
    if temperature is not None:
        blockers.append('temperature_evidence_required')
    result = {
        'parameters': {'mode': mode, 'carrier_id': carrier, 'source_endpoint': source,
                       'target_endpoint': target, 'samples': samples, 'temperature': temperature},
        'blockers': blockers,
        'dispatch_allowed': False,
        'mode': 'planning_only',
        'existing_t1_rack_demo_available': True,
    }
    if 'staging' in parameters:
        result['parameters']['staging'] = staging_request
    if staging is not None:
        result['staging'] = staging
        blockers.extend(row['code'] for row in staging['blockers'])
    return result
