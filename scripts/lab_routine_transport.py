"""Validate identity and environmental requirements for sample transport planning."""
import math

from async_transport_domain import exact, ident, require
from lab_routine_samples import sample_selection


PARAMETERS = 'mode carrier_id source_endpoint target_endpoint samples temperature'
TEMPERATURE_FIELDS = 'min_deg_c max_deg_c'


def _temperature(value):
    if value is None:
        return None
    exact(value, TEMPERATURE_FIELDS, 'transport temperature')
    low, high = (value[name] for name in TEMPERATURE_FIELDS.split())
    try:
        finite = all(type(bound) in (int, float) and math.isfinite(bound) for bound in (low, high))
    except OverflowError:
        finite = False
    require(finite and -273.15 <= low <= high, 'Finite ordered transport temperature bounds required')
    return {'min_deg_c': low, 'max_deg_c': high}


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
    exact(parameters, PARAMETERS, 'sample transport parameters')
    mode = parameters['mode']
    require(mode in ('rack', 'single_sample'), 'Rack or single-sample transport mode required')
    carrier = ident(parameters['carrier_id'])
    source = ident(parameters['source_endpoint'])
    target = ident(parameters['target_endpoint'])
    require(source != target, 'Transport requires distinct source and target endpoints')
    samples = _manifest(parameters['samples'], mode, carrier)
    temperature = _temperature(parameters['temperature'])

    blockers = ['physical_transport_unbound']
    if mode == 'single_sample':
        blockers.append('single_carrier_binding_unavailable')
    if temperature is not None:
        blockers.append('temperature_evidence_required')
    return {
        'parameters': {'mode': mode, 'carrier_id': carrier, 'source_endpoint': source,
                       'target_endpoint': target, 'samples': samples, 'temperature': temperature},
        'blockers': blockers,
        'dispatch_allowed': False,
        'mode': 'planning_only',
        'existing_t1_rack_demo_available': True,
    }
