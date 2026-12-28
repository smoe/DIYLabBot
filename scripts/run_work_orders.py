"""Run the local synthetic two-department work-order pilot."""
import argparse
from contextlib import nullcontext
import json
from pathlib import Path
import sqlite3
import sys
import uuid

import async_transport_domain as transport
from async_transport_adapters import HumanTeleportMock, RobotTeleportMock
from manual_tasks import Journal, TaskError
from manual_workflow import resolve_store
from run_async_transport import parse_json
from run_material_lifecycle import runtime_path
from work_order_sources import SOURCE, load_definition
from work_orders import WorkOrders


DEMO_ORDER = 'RackHandover'


def start_demo(journal, run_id, definition, *, missing_receipt):
    """Record the physical-effect-free fixture's dispatch and observations."""
    flow = WorkOrders.create(journal, run_id, definition=definition)
    topology = definition['transport_definition']
    owner = topology['owner_principal']
    pilot = definition['pilot']
    source = next(endpoint['principal'] for endpoint in topology['endpoints']
                  if endpoint['id'] == pilot['source_endpoint'])
    flow.act('admit', owner, 'Demo.Admit')
    flow.act('request', owner, 'Demo.Request', order_id=DEMO_ORDER)
    flow.act('release', source, 'Demo.Release', order_id=DEMO_ORDER)
    flow.act('dispatch', owner, 'Demo.Dispatch', order_id=DEMO_ORDER)
    envelope = flow.envelope(DEMO_ORDER)
    adapter_type = {'human': HumanTeleportMock, 'robot': RobotTeleportMock}[envelope['agent_kind']]
    messages = adapter_type(envelope['agent_id']).submit(envelope)
    for message in messages:
        operation = message['operation']
        arguments = message['args'].copy()
        order_id = arguments.pop('job_id')
        if (missing_receipt and operation == 'observe'
                and arguments['observation']['role'] == 'delivery_accept'):
            continue
        flow.act(operation, message['principal'], message['request_id'], order_id=order_id, **arguments)
    return flow, envelope


def accept_demo(flow, envelope):
    return flow.act('accept', envelope['target_principal'], 'Demo.Accept', order_id=DEMO_ORDER,
                    endpoint_id=envelope['target_endpoint'], rack_id=envelope['rack_id'],
                    manifest=envelope['manifest'])


def run_demo(store, run_id, definition, *, missing_receipt=False):
    """Run the fixture, reopening the persisted journal for the recovery case."""
    with Journal(store) as journal:
        flow, envelope = start_demo(journal, run_id, definition, missing_receipt=missing_receipt)
        if not missing_receipt:
            accept_demo(flow, envelope)
            return flow.report()

    with Journal(store) as journal:
        return recover_demo(journal, run_id, definition['transport_definition']['owner_principal'])


def recover_demo(journal, run_id, owner):
    """Exercise explicit fixture recovery without submitting a new transport."""
    flow = WorkOrders.open(journal, run_id, resume=True, principal=owner, request_id='Demo.Resume')
    envelope = flow.envelope(DEMO_ORDER)
    checkpoint = flow.state['orders'][DEMO_ORDER]['status']
    if checkpoint != 'reconciliation_required':
        raise TaskError('Restart did not require reconciliation of the missing receipt')
    try:
        flow.act('dispatch', owner, 'Demo.BlockedRedispatch', order_id=DEMO_ORDER)
    except TaskError:
        pass
    else:
        raise TaskError('Restart allowed a second dispatch before reconciliation')
    flow.act('reconcile', owner, 'Demo.Reconcile', order_id=DEMO_ORDER,
             outcome='performed',
             location={'kind': 'endpoint', 'endpoint_id': envelope['target_endpoint']},
             manifest=envelope['manifest'],
             reason='Explicit fixture observation of the rack at the reserved destination')
    accept_demo(flow, envelope)
    return {**flow.report(), 'demo_recovery': {
        'checkpoint': checkpoint, 'redispatch_blocked': True}}


def apply_actions(flow, stream):
    """Apply explicit local fixture messages through the same role checks."""
    for line in stream:
        if not line.strip():
            continue
        message = parse_json(line)
        transport.exact(message, 'operation principal request_id args', 'work-order session message')
        if not isinstance(message['args'], dict):
            raise TaskError('Explicit work-order arguments object required')
        if message['operation'] == 'advance_tip_mock':
            transport.exact(message['args'], 'order_id step', 'supply mock step')
            flow.advance_tip_mock(message['principal'], message['request_id'], **message['args'])
        else:
            flow.act(message['operation'], message['principal'], message['request_id'],
                     **message['args'])
    return flow.report()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--store', type=Path, help='Shared journal under exports/')
    commands = parser.add_subparsers(dest='command', required=True)
    for name in ('create', 'demo'):
        command = commands.add_parser(name)
        command.add_argument('--profile', type=Path, default=SOURCE)
        command.add_argument('--run-id')
        if name == 'demo':
            command.add_argument('--missing-receipt', action='store_true',
                                 help='Exercise recovery after a missing destination receipt')
            command.add_argument('--out', type=Path)
    for name in ('status', 'report', 'session'):
        command = commands.add_parser(name)
        command.add_argument('run_id')
        if name == 'report':
            command.add_argument('--out', type=Path)
        if name == 'session':
            command.add_argument('--resume', action='store_true')
            command.add_argument('--principal', required=True, help='Synthetic fixture owner')
            command.add_argument('--request-id', required=True, help='Resume request ID')
            command.add_argument('--actions', type=Path, help='JSONL fixture messages, or read stdin')
    args = parser.parse_args(argv)
    try:
        requested_store = resolve_store(args.store)
        if args.command not in {'create', 'demo'} and not requested_store.is_file():
            raise TaskError('Existing work-order journal required')
        if args.command == 'session' and not args.resume:
            raise TaskError('A new writing session requires explicit --resume')
        store = runtime_path(requested_store)
        output = getattr(args, 'out', None)
        if output is not None:
            output = runtime_path(output)
            if output == store or output.suffix != '.json' or output.exists():
                raise TaskError('Use a new JSON report path, separate from the journal')
        if args.command in {'create', 'demo'}:
            definition = load_definition(args.profile)
            run_id = args.run_id or 'SYN.WorkOrders.' + uuid.uuid4().hex
        else:
            run_id = args.run_id
        if args.command == 'demo':
            result = run_demo(store, run_id, definition, missing_receipt=args.missing_receipt)
            if not result['passed']:
                raise TaskError('Synthetic work-order pilot did not complete')
        else:
            with Journal(store) as journal:
                if args.command == 'create':
                    result = WorkOrders.create(journal, run_id, definition=definition).report()
                elif args.command == 'session':
                    actions = args.actions.open(encoding='utf-8') if args.actions else nullcontext(sys.stdin)
                    with actions as stream:
                        flow = WorkOrders.open(journal, run_id, resume=True,
                                               principal=args.principal, request_id=args.request_id)
                        result = apply_actions(flow, stream)
                else:
                    result = WorkOrders.open(journal, run_id).report()
        content = json.dumps(result, ensure_ascii=False, allow_nan=False, indent=2) + '\n'
        if output is not None:
            with output.open('x', encoding='utf-8') as stream:
                stream.write(content)
        print(content, end='')
        return 0
    except (TaskError, ValueError, TypeError, KeyError, OSError, sqlite3.Error) as error:
        print(json.dumps({'error': str(error)}, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
