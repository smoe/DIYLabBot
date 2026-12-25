"""Prepare a laboratory routine from an explicit parameter request."""
import argparse
import json
from pathlib import Path
import sys

from lab_routine_centrifuge import plan_centrifuge
from lab_routine_transport import plan_transport
from run_async_transport import parse_json


ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / 'model/lab-routine-catalog.json'
PLANNERS = {'Centrifuge': plan_centrifuge, 'SampleTransport': plan_transport}


def load_catalog():
    catalog = parse_json(CATALOG.read_bytes())
    if catalog['format'] != 'solidcraftbot.lab-routine-catalog/1':
        raise ValueError('Unsupported laboratory routine catalogue')
    return catalog


def compile_request(request):
    if not isinstance(request, dict) or set(request) != {'routine_id', 'routine_version', 'parameters'}:
        raise ValueError('Expected routine_id, routine_version and parameters')
    catalog = load_catalog()
    identifier, version = request['routine_id'], request['routine_version']
    if not isinstance(identifier, str) or type(version) is not int:
        raise ValueError('Explicit routine identifier and integer version required')
    routine = next((row for row in catalog['routines'] if row['id'] == identifier and 1 <= version <= row['version']), None)
    if routine is None or identifier not in PLANNERS:
        raise ValueError('Unknown laboratory routine revision')
    parameters = request['parameters']
    fields = [row for row in routine['parameters'] if row.get('introduced_in', 1) <= version]
    allowed = {row['id'] for row in fields}
    required = {row['id'] for row in fields if not row.get('optional')}
    if not isinstance(parameters, dict) or not required <= parameters.keys() <= allowed:
        raise ValueError('Parameters must match the selected routine revision')
    return {
        'format': 'solidcraftbot.lab-routine-plan/1',
        'mode': 'planning_only',
        'routine': {'id': identifier, 'version': version, 'label': routine['label']},
        'steps': [{**{key: step[key] for key in ('id', 'kind', 'label')}, 'status': 'pending'}
                  for step in routine['steps'] if step.get('introduced_in', 1) <= version],
        'plan': PLANNERS[identifier](parameters),
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    commands.add_parser('catalog', help='Show the two routine definitions')
    plan = commands.add_parser('plan', help='Plan an explicitly bound routine')
    plan.add_argument('request', type=Path)
    arguments = parser.parse_args(argv)
    try:
        result = load_catalog() if arguments.command == 'catalog' else compile_request(parse_json(arguments.request.read_bytes()))
        print(json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False))
    except (OSError, ValueError, KeyError) as error:
        print(str(error), file=sys.stderr)
        return 2
    return 0


if __name__ == '__main__':
    sys.exit(main())
