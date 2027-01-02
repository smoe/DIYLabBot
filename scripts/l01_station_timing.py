"""Bind independent station timing to the original verified workcell."""
import json
from pathlib import Path

import l01_dock_timing as dock
import tr01_floor_motion as floor

ROOT = Path(__file__).resolve().parents[1]
ARMS = 'exports/tr01-workcell/independent-arms.json'
MODEL = 'model/l01-independent-fleet.demo.json'


def timed_workcell(config, report):
    program_path = report['files']['program']
    arms = json.loads((ROOT / ARMS).read_text())
    pins = dict(arms['source_files_sha256'])
    for path in (MODEL, 'scripts/l01_arm_timing.py', program_path):
        if path not in pins:
            raise ValueError('Missing arm timing input: ' + path)
    floor.verify(pins)
    if pins[program_path] != report['artifact_sha256']['program']:
        raise ValueError('Arm timing uses a different workcell')
    program = json.loads((ROOT / program_path).read_text())
    for name in ('DNA', 'CF01', 'QC'):
        program['stations'][name]['transfers'] = arms['stations'][name]['transfers']
    dock.optimize(program, config['dock_timing'])
    for path in (ARMS, 'scripts/l01_station_timing.py', 'scripts/l01_dock_timing.py'):
        pins[path] = floor.robot.digest(ROOT / path)
    return program, pins
