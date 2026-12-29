"""Bind the PS01 reserve carriers to one assumed L01 cupboard and a human courier."""
from pathlib import Path

from async_transport import verify_sources
import async_transport_domain as domain
from async_transport_domain import exact, ident, require
import lab_room_model as room
from manual_tasks import digest
import ps01_logistics as ps


ROOT = ps.ROOT
SOURCE = ROOT / 'model/ps01-logistics-tip-store.variant.json'


def _replace_supply(binding, variant):
    """Keep the original carriers, receiver ports and transport identities."""
    spec, topology = binding['source'], binding['topology']
    original = spec['supply_station']
    store, agent, slots = variant['store'], variant['agent'], variant['slots']
    name = ident(store['id'])
    require(name not in {e['lab_id'] for e in topology['endpoints']}, 'Store conflicts with an existing station')
    exact(agent, 'id kind principal', 'store agent')
    require(agent['kind'] == 'human', 'Only a person may collect a box inside the cupboard')
    reserve = {row['id'] for row in spec['fixture'] if row['initial_endpoint'].startswith(original + '.')}
    exact(slots, reserve, 'reserve carrier assignments')
    require({ident(slot) for slot in slots.values()} == {f'S{i:02d}' for i in range(1, len(reserve) + 1)},
            'Each reserve carrier needs a distinct compartment slot')

    spec['supply_station'] = name
    spec['stations'] = [{'id': name} if row['id'] == original else row for row in spec['stations']]
    for row in spec['fixture'] + topology['racks']:
        if row['id'] in slots:
            row['initial_endpoint'] = name + '.' + slots[row['id']]
    topology['endpoints'] = [row for row in topology['endpoints'] if row['lab_id'] != original]
    topology['agents'] = [row for row in topology['agents'] if row['id'] != original + 'TransferArm']
    for place in [*sorted(slots.values()), 'Outfeed']:
        holder = name + '.Handoff' if place == 'Outfeed' else store['compartment']
        topology['endpoints'].append({'id': name + '.' + place, 'site_id': spec['id'], 'lab_id': name,
                                      'holder_id': holder, 'place_id': place, 'principal': name + '.Endpoint'})
    require(ident(agent['principal']) != topology['owner_principal']
            and all(row['principal'] != agent['principal'] for row in topology['agents'] + topology['endpoints']),
            'A distinct courier principal is required')
    topology['agents'].append(agent)
    domain._validate_topology(topology)


def definition(path=SOURCE, logical_receivers=()):
    """Resolve the pinned variant without adding inventory, CAD poses or door observations."""
    path = Path(path).resolve()
    require(path.is_relative_to(ROOT), 'Repository tip store variant required')
    raw = path.read_bytes()
    variant = domain._json(raw)
    exact(variant, 'format base room store agent slots', 'tip store variant')
    require(variant['format'] == 'solidcraftbot.ps01-tip-store/1', 'Unsupported tip store variant')
    for key, source in [('base', ps.SOURCE), ('room', room.SOURCE)]:
        ref = variant[key]
        exact(ref, 'source source_sha256', 'tip store reference')
        require(ref['source'] == source.relative_to(ROOT).as_posix()
                and ref['source_sha256'] == digest(source.read_bytes()), 'Tip store reference changed: ' + key)

    store = variant['store']
    exact(store, 'id compartment use_confirmed capacity_boxes dimensions_mm', 'cupboard assumptions')
    require(store['use_confirmed'] is False and store['capacity_boxes'] is None and store['dimensions_mm'] is None,
            'Cupboard use, capacity and dimensions are unconfirmed')
    spec = room.load()
    references = room.expanded(spec, room.parameters(spec))['storage']
    matches = [ref for ref in references if ref['id'] == store['compartment']]
    require(len(matches) == 1 and matches[0]['access_kind'] == 'front_shelf' and matches[0]['joints'],
            'One L01 compartment behind doors is required')

    binding = ps.definition(ps.SOURCE, logical_receivers=logical_receivers, inventory_only=True)
    _replace_supply(binding, variant)
    binding['store'] = {**store, 'agent_id': variant['agent']['id'], 'joints': matches[0]['joints']}
    pins = binding['source_files_sha256']
    pins[path.relative_to(ROOT).as_posix()] = digest(raw)
    collector = domain._json(ps.station.tips.collector.SOURCE.read_bytes())
    paths = [room.SOURCE, *room.source_dependencies(spec), Path(__file__).resolve(),
             ps.station.assembly.project_path(collector['marking_asset'])]
    paths.extend(ROOT / 'scripts' / name for name in ('lab_room_model.py', 'assembly_model.py', 'robot_spec.py',
                 'pipetting_station.py', 'labware_transfer.py', 'tip_supply_model.py', 'tip_collector_model.py'))
    pins.update({p.relative_to(ROOT).as_posix(): digest(p.read_bytes()) for p in paths})
    verify_sources(binding)
    return binding
