"""Load the versioned local work-order catalogue and its pinned T1 fixture."""
from pathlib import Path

from async_transport import verify_sources
import async_transport_domain as transport
import iegt_rack_orders as returns
import iegt_results as results
import iegt_tip_orders as tips
from manual_tasks import digest


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'model/work-order-pilot.json'
TIP_DEMAND_SOURCE = ROOT / 'model/iegt-tip-demand.json'
HUMAN_STATION_SOURCE = ROOT / 'model/human-work-stations.json'
HUMAN_STATION_FORMAT = 'solidcraftbot.human-work-stations/1'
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
    if isinstance(profile, dict) and profile.get('format') == HUMAN_STATION_FORMAT:
        return _load_human_stations(profile, source, raw)
    if isinstance(profile, dict) and profile.get('format') == 'solidcraftbot.iegt-tip-demand/1':
        transport.exact(profile, 'format id mode base logistics plan', 'IEGT demand profile')
        base = SOURCE.read_bytes()
        transport.require(profile['mode'] == 'synthetic_only'
                          and profile['base'] == {'source': SOURCE.relative_to(ROOT).as_posix(),
                                                  'source_sha256': digest(base)},
                          'Unchanged work-order pilot required')
        resolved = transport._json(base)
        resolved['id'] = profile['id']
        services = resolved['services']
        services['logistics'] = profile['logistics']
        plan = profile['plan']
        transport.require(isinstance(plan, dict) and plan.get('id') == 'PreparePlate'
                          and plan.get('version') == 2, 'Expected PreparePlate/2')
        services['plans'] = [plan if p['id'] == 'PreparePlate' else p for p in services['plans']]
        definition = _load_base(resolved, source, raw)
        definition['source_files_sha256'][SOURCE.relative_to(ROOT).as_posix()] = digest(base)
        verify_sources(definition)
        return definition
    return _load_base(profile, source, raw)


def _services(config, selected, pins):
    transport.exact(config, 'department_id logistics logical_receivers plans', 'department services')
    transport.require(config['department_id'] == selected['release']['department_id'],
                      'Services must belong to the requesting department')
    _identifiers(config['logical_receivers'])
    supported = {tips.ID, *returns.IDS, *results.IDS}
    seen = set()
    transport.require(isinstance(config['plans'], list) and config['plans'], 'Service plans required')
    for row in config['plans']:
        transport.exact(row, 'id version label', 'service binding')
        identifier = transport.ident(row['id'])
        version = _version(row['version'])
        transport.require(identifier in supported - seen
                          and (version == 1 or (identifier == 'PreparePlate' and version == 2)),
                          'Unknown or duplicate service revision')
        transport.reason_text(row['label'])
        seen.add(identifier)
    for path in (ROOT / 'scripts/iegt_rack_orders.py', returns.CYCLE, ROOT / 'scripts/iegt_tip_orders.py'):
        pins[path.relative_to(ROOT).as_posix()] = digest(path.read_bytes())
    pins.update(results.source_pins())
    supply = tips.binding(config)
    if any(p['version'] == 2 for p in config['plans']):
        transport.require(tips.ID in seen and 'store' in supply and 'PS01' in tips.receivers(supply),
                          'PreparePlate/2 requires PS01 and the staffed tip store')
        name = 'scripts/iegt_plate_demand.py'
        pins[name] = digest((ROOT / name).read_bytes())
    pins.update(supply['source_files_sha256'])
    return supply


def _load_base(profile, source, raw):
    fields = 'format id mode transport departments routines workflow pilot'
    transport.exact(profile, fields + (' services' if 'services' in profile else ''), 'work-order profile')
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
    if 'services' in profile:
        definition['supply'] = _services(profile['services'], selected, pins)
    verify_sources(definition)
    return definition


def _load_human_stations(profile, source, raw):
    transport.exact(profile, 'format id base site_id stations fixtures', 'human station profile')
    identity = transport.ident(profile['id'])
    site = transport.ident(profile['site_id'])
    reference = profile['base']
    transport.exact(reference, 'source source_sha256', 'work-order base reference')
    path = Path(reference['source'])
    base = (ROOT / path).resolve()
    transport.require(not path.is_absolute() and '..' not in path.parts and base.is_relative_to(ROOT),
                      'Repository work-order base required')
    base_raw = base.read_bytes()
    transport.checksum(reference['source_sha256'])
    transport.require(digest(base_raw) == reference['source_sha256'],
                      'Human station profile differs from its pinned base')
    definition = _load_base(transport._json(base_raw), base, base_raw)
    topology = definition['transport_definition']
    topology['id'] = identity + '.Transport'
    topology['source_files_sha256'][source.relative_to(ROOT).as_posix()] = digest(raw)
    departments = {row['id']: row for row in definition['departments']}
    endpoints = {row['id']: row for row in topology['endpoints']}
    selected = _workflow(definition['workflow'], _routines(definition['routines'], departments))
    transport.require(isinstance(profile['fixtures'], list) and isinstance(profile['stations'], list),
                      'Human station and fixture lists required')
    for row in profile['fixtures']:
        transport.exact(row, 'rack_id place_id material_kind', 'station demo rack')
        rack, place = transport.ident(row['rack_id']), transport.ident(row['place_id'])
        transport.require(row['material_kind'] in {'sample', 'reagent'}, 'Unsupported station demo material')
        added = []
        for step, parameter in (('release', 'source_endpoint'), ('accept', 'target_endpoint')):
            department = departments[selected[step]['department_id']]
            template = endpoints[definition['pilot'][parameter]]
            point = template['holder_id'] + '.' + place
            topology['endpoints'].append({**template, 'id': point, 'place_id': place})
            department['endpoint_ids'].append(point)
            added.append(point)
        vessel = rack + '.Container01'
        topology['racks'].append({'id': rack, 'initial_endpoint': added[0], 'closed': True})
        topology['initial_vessels'].append({
            'id': vessel, 'location': {'kind': 'rack', 'rack_id': rack, 'place_id': 'Slot01'}})
        topology['initial_materials'].append({
            'id': rack + '.Material01', 'kind': row['material_kind'], 'vessel_id': vessel,
            'quantity': {'value': None, 'unit': 'uL'}, 'origin_id': rack + '.Origin01'})
    stations, principals = {}, {row['principal'] for row in (*topology['endpoints'], *topology['agents'])}
    principals.add(topology['owner_principal'])
    for spec in profile['stations']:
        transport.exact(spec, 'id label department_id level_id area_id operator_principal slots material_kinds display',
                        'human station')
        station = transport.ident(spec['id'])
        transport.reason_text(spec['label'])
        for key in ('level_id', 'area_id'):
            transport.ident(spec[key])
        transport.exact(spec['display'], 'wall_id fraction viewpoint_setback_mm viewpoint_eye_height_mm',
                        'station display mounting')
        transport.ident(spec['display']['wall_id'])
        principal = transport.ident(spec['operator_principal'])
        transport.require(station not in stations and principal not in principals, 'Duplicate station or operator')
        department = departments.get(spec['department_id'])
        transport.require(department is not None and department['kind'] == 'department'
                          and department['id'] == selected['release']['department_id']
                          and department['status'] == 'confirmed' and department['location']['site_id'] == site,
                          'Station needs its assigned source department at this site')
        kinds = _identifiers(spec['material_kinds'])
        transport.require(kinds and kinds <= {'sample', 'control', 'reagent'}, 'Unsupported station material kinds')
        slots = _identifiers(spec['slots'])
        transport.require(slots, 'A human station needs handover slots')
        station_endpoints = []
        for place in spec['slots']:
            point = station + '.' + place
            topology['endpoints'].append({'id': point, 'site_id': site, 'lab_id': spec['area_id'],
                                          'holder_id': station, 'place_id': place, 'principal': principal})
            station_endpoints.append(point)
        principals.add(principal)
        stations[station] = {**spec, 'endpoint_ids': station_endpoints}
    transport.require(stations, 'At least one human work station required')
    transport._validate_definition(topology)
    work = {'id': 'HumanStationWork', 'version': 1, 'implementation': 'human_station_work',
            'department_id': selected['release']['department_id'], 'responsible_role': 'station_operator',
            'allowed_execution': ['synthetic_person'], 'inputs': {'receipt': 'rack_transfer_receipt'},
            'outputs': {'release': 'rack_release'},
            'prerequisites': ['station_receipt', 'operator_start'],
            'completion_evidence': ['operator_finish']}
    transport.require(all((row['id'], row['version']) != (work['id'], work['version'])
                          for row in definition['routines']), 'Human station routine identity already in use')
    transport.require(any(row['kind'] == 'robot' for row in topology['agents']), 'A synthetic robot courier is required')
    definition['routines'].append(work)
    release, delivery, accept = definition['workflow']['steps']
    inbound = {**delivery, 'input_from': {**delivery['input_from'], 'target_endpoint': 'station.endpoint_id'}}
    manual = {'id': 'manual', 'routine_id': work['id'], 'routine_version': work['version'],
              'input_from': {'receipt': 'transport.receipt'}}
    onward = {**delivery, 'id': 'pickup', 'input_from': {**delivery['input_from'], 'release': 'manual.release'}}
    finish = {**accept, 'input_from': {'receipt': 'pickup.receipt'}}
    definition.update(id=identity, source=source.relative_to(ROOT).as_posix(), stations=stations, station_site_id=site,
                      station_workflow={'id': 'HumanStationHandover', 'version': 1,
                                        'steps': [release, inbound, manual, onward, finish]})
    definition['source_files_sha256'].update(topology['source_files_sha256'])
    verify_sources(definition)
    return definition
