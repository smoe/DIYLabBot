"""Adapt the verified independent L01 tracks to the building's single animation clock."""
import json
from pathlib import Path

import l01_independent_fleet as fleet
from render_tr01_workcell import file_digest


ROOT = Path(__file__).resolve().parents[1]
REPORT = 'cad/tr01-workcell/shared-build-report.json'
PRODUCERS = (
    'walkthrough_l01_fleet.py', 'walkthrough_l01_fleet.js',
    'tr01_workcell_player.html', 'l01_independent_fleet_view.js', 'l01_local_traffic_view.js',
)


def checked_preview():
    """Resolve the mesh and FK frames through the original workcell build index."""
    report = json.loads((ROOT / REPORT).read_text())
    if not all(report[key] is True for key in (
            'floor_interval_check_passed', 'arm_dynamics_passed', 'arm_discrete_collision_passed')):
        raise ValueError('The L01 workcell has incomplete motion checks')
    # As in the standalone player, presentation revisions are bound separately.
    fleet.floor.verify({path: sha for path, sha in report['source_files_sha256'].items()
                        if path not in ('scripts/tr01_workcell_player.html', 'scripts/render_tr01_workcell.py')})
    fleet.floor.verify({report['files'][key]: sha for key, sha in report['artifact_sha256'].items()})
    return json.loads((ROOT / report['files']['preview_data']).read_text())


def playback(preview, program):
    """Project fleet.validated() without mutating its journal or motion evidence."""
    report = json.loads((ROOT / REPORT).read_text())
    pins = program['source_files_sha256']
    traffic = program['traffic']
    if (program['format'] != 'solidcraftbot.fleet-handoffs-program/2'
            or traffic['native_pose_coverage']['passed'] is not True or not traffic['all_arrived']
            or traffic['duration_s'] != program['duration_s']
            or any(pins.get(report['files'][key]) != report['artifact_sha256'][key]
                   for key in ('program', 'freecad', 'vehicle'))
            or file_digest(ROOT / fleet.ARMS) != pins[fleet.ARMS]):
        raise ValueError('The independent L01 tracks require the matching checked workcell and arm curves')
    workcell = json.loads((ROOT / report['files']['program']).read_text())
    if any(preview[key] != workcell[key] for key in ('actors', 'definition')):
        raise ValueError('The L01 preview must use the exact workcell actor frames and definition')
    # The geometry preview carries the *serial* timings. Bind only the independent
    # arm curves, preserving every position, velocity and acceleration component.
    stations = json.loads((ROOT / fleet.ARMS).read_text())['stations']
    fields = ('time_s', *fleet.F[:3])
    curves = {
        name: {direction: {part: {'duration': curve['duration_s'],
                                  'points': [[point[k] for k in fields] for point in curve['points']]}
                           for part, curve in phases.items()}
               for direction, phases in station['transfers'].items()}
        for name, station in stations.items() if station['kind'] == 'robot'
    }
    return {
        'preview_sources_sha256': {REPORT: file_digest(ROOT / REPORT),
                                   report['files']['preview_data']: report['artifact_sha256']['preview_data']},
        'actors': preview['actors'], 'definition': preview['definition'],
        'fleet': {**{key: program[key] for key in ('missions', 'cargo_ids', 'initial_state', 'tracks',
                                                  'jobs', 'events', 'duration_s', 'program_sha256')},
                  'arm_curves': curves},
        'traffic': {key: traffic[key] for key in ('duration_s', 'trajectories', 'frames', 'settings',
                                                'person_epoch_s', 'person_full_envelope')},
    }


def javascript():
    """Reuse the standalone player's pure kernels, excluding its own clock and DOM."""
    scripts = ROOT / 'scripts'
    player = (scripts / 'tr01_workcell_player.html').read_text()
    traffic = (scripts / 'l01_local_traffic_view.js').read_text()
    independent = (scripts / 'l01_independent_fleet_view.js').read_text()

    def section(source, start, end):
        if source.count(start) != 1 or source.count(end) != 1:
            raise ValueError('Missing or ambiguous L01 playback kernel boundary: ' + start)
        first = source.index(start)
        return source[first:source.index(end, first)]

    shared = '\n'.join((
        section(player, 'const I=()=>', 'for(const c of [...data.routes'),
        section(traffic, 'const trafficCurves=', 'function trafficSnapshot('),
        section(independent, 'for(const transfers of', 'function guardIndependentFleet('),
        section(player, 'function cargoMatrix(', 'function add('),
    ))
    transforms = section(player, 'function transforms(', 'function render(')
    return ((scripts / 'walkthrough_l01_fleet.js').read_text()
            .replace('/*__L01_KERNELS__*/', shared).replace('/*__L01_TRANSFORMS__*/', transforms))
