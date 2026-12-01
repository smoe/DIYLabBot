"""Load the versioned local work-order catalogue and its pinned T1 fixture."""
from pathlib import Path

from async_transport import verify_sources
import async_transport_domain as transport
from manual_tasks import digest


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'model/work-order-pilot.json'
RUNTIME_FILES = (
    'model/work-order-pilot.schema.json',
    'scripts/work_order_sources.py',
    'scripts/work_orders.py',
    'scripts/run_work_orders.py',
    'scripts/async_transport.py',
    'scripts/async_transport_adapters.py',
    'scripts/transport_cargo.py',
)
ROLES = ('source_endpoint', 'target_endpoint', 'owner', 'assigned_agent')
ORDER_INPUTS = {'rack_id': 'rack', 'source_endpoint': 'endpoint',
                'target_endpoint': 'endpoint', 'agent_id': 'agent'}
CONTRACTS = {
    'release_rack': {
        'responsible_role': 'source_endpoint',
        'allowed_execution': ['synthetic_person'],
        'inputs': {'rack_id': 'rack', 'source_endpoint': 'endpoint'},
        'outputs': {'release': 'rack_release'},
        'prerequisites': ['confirmed_source_placement'],
        'completion_evidence': ['source_release'],
    },
    'transfer_rack': {
        'responsible_role': 'owner',
        'allowed_execution': ['human_courier_mock', 'robot_courier_mock'],
        'inputs': {'release': 'rack_release', 'target_endpoint': 'endpoint', 'agent_id': 'agent'},
        'outputs': {'receipt': 'rack_transfer_receipt'},
        'prerequisites': ['authorized_release', 'reserved_target', 'assigned_agent'],
        'completion_evidence': ['transport_role_receipts', 'explicit_reconciliation'],
    },
    'accept_rack': {
        'responsible_role': 'target_endpoint',
        'allowed_execution': ['synthetic_person'],
        'inputs': {'receipt': 'rack_transfer_receipt'},
        'outputs': {'acceptance': 'rack_acceptance'},
        'prerequisites': ['confirmed_destination_placement'],
        'completion_evidence': ['receiver_acceptance'],
    },
}
STEPS = {'release': 'release_rack', 'transport': 'transfer_rack', 'accept': 'accept_rack'}


def _version(value):
    transport.require(type(value) is int and value >= 1, 'Positive integer routine or workflow version required')
    return value


def _identifiers(values):
    transport.require(isinstance(values, list), 'An identifier list is required')
    result = {transport.ident(value) for value in values}
    transport.require(len(result) == len(values), 'Duplicate identifier')
    return result


def _departments(rows, endpoints):
    transport.require(isinstance(rows, list) and len(rows) >= 3, 'Department and service catalogue required')
    departments, claimed = {}, set()
    for row in rows:
        transport.exact(row, 'id label kind status location endpoint_ids roles', 'department')
        identifier = transport.ident(row['id'])
        transport.reason_text(row['label'])
        transport.require(identifier not in departments, 'Duplicate department ' + identifier)
        kind, status, location = row['kind'], row['status'], row['location']
        if kind == 'department':
            transport.require(status in ('confirmed', 'unassigned'), 'Unsupported department status')
        else:
            transport.require(kind == 'shared_service' and status == 'synthetic_service', 'Unsupported service kind')
        if location is not None:
            transport.exact(location, 'site_id area', 'department location')
            transport.ident(location['site_id'])
            transport.reason_text(location['area'])
        else:
            transport.require(status != 'confirmed', 'A confirmed department needs an explicit location')
        bound = _identifiers(row['endpoint_ids'])
        roles = _identifiers(row['roles'])
        transport.require(bound <= endpoints and not (bound & claimed), 'Unknown or multiply assigned fixture endpoint')
        if kind == 'department':
            transport.require(roles <= set(ROLES[:2]), 'Unsupported endpoint role')
        else:
            transport.require(not bound and roles == set(ROLES[2:]), 'Shared service requires owner and courier roles')
        claimed.update(bound)
        departments[identifier] = row
    return departments


def _routines(rows, departments):
    transport.require(isinstance(rows, list), 'Routine catalogue required')
    routines = {}
    for row in rows:
        transport.exact(row, ('id', 'version', 'department_id', 'implementation', *CONTRACTS['release_rack']), 'routine')
        key = transport.ident(row['id']), _version(row['version'])
        implementation = transport.ident(row['implementation'])
        contract = CONTRACTS.get(implementation)
        transport.require(contract is not None and all(row[k] == v for k, v in contract.items()),
                          'Unsupported routine contract: ' + implementation)
        department = departments.get(transport.ident(row['department_id']))
        transport.require(department is not None and row['responsible_role'] in department['roles'],
                          'Routine requires a responsible department or service')
        transport.require(key not in routines, 'Duplicate routine revision')
        routines[key] = row
    return routines


def _workflow(workflow, routines):
    transport.exact(workflow, 'id version steps', 'workflow')
    transport.ident(workflow['id'])
    _version(workflow['version'])
    steps = workflow['steps']
    transport.require(isinstance(steps, list) and len(steps) == len(STEPS), 'Three pilot steps required')
    ports = {'order.' + name: kind for name, kind in ORDER_INPUTS.items()}
    selected = {}
    for (step_id, implementation), step in zip(STEPS.items(), steps):
        transport.exact(step, 'id routine_id routine_version input_from', 'workflow step')
        routine = routines.get((transport.ident(step['routine_id']), _version(step['routine_version'])))
        transport.require(step['id'] == step_id and routine is not None and routine['implementation'] == implementation,
                          'Pilot step needs a compatible routine revision: ' + step_id)
        inputs = routine['inputs']
        transport.exact(step['input_from'], inputs, 'step input binding')
        for name, raw in step['input_from'].items():
            reference = transport.ident(raw)
            expected_order_ref = 'order.' + name
            transport.require(ports.get(reference) == inputs[name]
                              and (name not in ORDER_INPUTS or reference == expected_order_ref),
                              'Incompatible input binding: ' + step_id + '.' + name)
        ports.update({step_id + '.' + name: kind for name, kind in routine['outputs'].items()})
        selected[step_id] = routine
    return selected


def _validate_pilot(pilot, definition, departments, selected):
    transport.exact(pilot, ORDER_INPUTS, 'pilot defaults')
    for value in pilot.values():
        transport.ident(value)
    racks = {row['id']: row['initial_endpoint'] for row in definition['racks']}
    agents = {row['id']: row['kind'] for row in definition['agents']}
    sources = departments[selected['release']['department_id']]['endpoint_ids']
    targets = departments[selected['accept']['department_id']]['endpoint_ids']
    transport.require(pilot['source_endpoint'] in sources and pilot['target_endpoint'] in targets
                      and selected['release']['department_id'] != selected['accept']['department_id']
                      and racks.get(pilot['rack_id']) == pilot['source_endpoint']
                      and pilot['agent_id'] in agents, 'Pilot defaults must bind a fixture rack, courier and two departments')
    principals = {row['id']: row['principal'] for row in definition['endpoints']}
    origin_roles = {principals[key] for key in sources}
    destination_roles = {principals[key] for key in targets}
    executor_roles = {row['principal'] for row in definition['agents']}
    owner = definition['owner_principal']
    transport.require(not (origin_roles & destination_roles or (origin_roles | destination_roles) & executor_roles)
                      and owner not in origin_roles | destination_roles | executor_roles,
                      'Separate source, target, courier and owner fixture principals required')


def load_definition(source=SOURCE):
    source = Path(source).resolve()
    transport.require(source.is_relative_to(ROOT), 'Repository work-order source required')
    raw = source.read_bytes()
    profile = transport._json(raw)
    transport.exact(profile, 'format id mode transport departments routines workflow pilot', 'work-order profile')
    transport.require(profile['format'] == 'solidcraftbot.work-order-pilot/1'
                      and profile['mode'] == 'synthetic_only', 'Unsupported work-order mode or profile version')
    transport.ident(profile['id'])
    reference = profile['transport']
    transport.exact(reference, 'source source_sha256', 'transport reference')
    path = Path(reference['source'])
    resolved = (ROOT / path).resolve()
    transport.require(not path.is_absolute() and '..' not in path.parts and resolved.is_relative_to(ROOT),
                      'Repository-relative transport source required')
    topology = transport.load_definition(resolved)
    pins = dict(topology['source_files_sha256'])
    transport.checksum(reference['source_sha256'])
    transport.require(pins[str(resolved.relative_to(ROOT))] == reference['source_sha256']
                      and topology['protocol']['source'] == 'model/async-lab-transport.protocol.json',
                      'Pinned T1 transport fixture required')
    departments = _departments(profile['departments'], {row['id'] for row in topology['endpoints']})
    routines = _routines(profile['routines'], departments)
    selected = _workflow(profile['workflow'], routines)
    _validate_pilot(profile['pilot'], topology, departments, selected)
    for name in RUNTIME_FILES:
        pins[name] = digest((ROOT / name).read_bytes())
    name = str(source.relative_to(ROOT))
    pins[name] = digest(raw)
    definition = {**profile, 'source': name, 'transport_definition': topology, 'source_files_sha256': pins}
    verify_sources(definition)
    return definition
