"""Run the checked synthetic pilot in the browser's private SQLite filesystem."""
import base64
import binascii
import json
from pathlib import Path
import sqlite3

import async_transport_domain as transport
from async_transport_adapters import HumanTeleportMock, RobotTeleportMock
from department_orders_view import DepartmentView, RequestError, order_summary, owner, request_key
from manual_tasks import Journal, TaskError, digest, encoded
from work_order_sources import ROOT, load_definition
from work_orders import WorkOrders


RUN_ID = 'BrowserWorkOrders'
NEXT_STEP = {'requested': 'release', 'released': 'transport', 'awaiting_acceptance': 'accept',
             'awaiting_reconciled_acceptance': 'accept'}
STEP_OPERATION = {'release': 'release', 'transport': 'dispatch', 'accept': 'accept'}


def browser_summary(order):
    return {**order_summary(order), 'next_step': NEXT_STEP.get(order['status'])}


class BrowserOrders:
    def __init__(self, path, profile, profile_sha256, database=None):
        self.path = Path(path)
        definition = load_definition(profile)
        if definition['source_files_sha256'][definition['source']] != profile_sha256:
            raise TaskError('Browser work-order profile differs from its manifest')
        if self.path.exists():
            raise TaskError('Browser work-order journal already initialized')
        if database is not None:
            try:
                content = base64.b64decode(database, validate=True)
            except (TypeError, ValueError, binascii.Error):
                raise TaskError('Invalid browser work-order journal') from None
            if not content.startswith(b'SQLite format 3\0'):
                raise TaskError('Invalid browser work-order journal')
            self.path.write_bytes(content)
        self.journal = Journal(self.path)
        try:
            if database is None:
                self.flow = WorkOrders.create(self.journal, RUN_ID, definition)
                self.flow.act('admit', owner(self.flow.state), 'Browser.Admit')
            else:
                before = WorkOrders.open(self.journal, RUN_ID).state
                if definition != before['definition']:
                    raise TaskError('Browser work-order journal belongs to another profile revision')
                if any(order['status'] == 'transporting' for order in before['orders'].values()):
                    self.flow = WorkOrders.open(self.journal, RUN_ID, resume=True, principal=owner(before))
                else:
                    # A clean saved tab is the same logical session. An undispatched job
                    # can still be dispatched explicitly after switching walkthroughs.
                    self.flow = WorkOrders(self.journal, RUN_ID, before['transport']['session'])
        except Exception:
            self.journal.close()
            raise

    def close(self):
        self.journal.close()

    def database(self):
        return base64.b64encode(self.path.read_bytes()).decode('ascii')

    def read(self, department_id):
        view = DepartmentView(self.flow.state, transport.ident(department_id))
        snapshot = view.snapshot(True, include_finished=True)
        for order in snapshot['orders']:
            order['next_step'] = NEXT_STEP.get(order['status'])
        return snapshot

    def request(self, department_id, args):
        if (not isinstance(args, dict) or not {'request_id', 'order_id'} <= args.keys()
                or not args.keys() <= {'request_id', 'order_id', 'routine_id', 'rack_id'}):
            raise TaskError('Invalid browser work-order request fields')
        for value in args.values():
            transport.ident(value)
        state = self.flow.state
        view = DepartmentView(state, transport.ident(department_id))
        key = request_key(department_id, args['request_id'])
        bindings = view.request_arguments(args, state['requests'].get(key))
        self.flow.act('request', owner(state), key, **bindings)
        order = self.flow.state['orders'][args['order_id']]
        return {'request_id': args['request_id'], 'order': browser_summary(order)}

    def advance(self, department_id, args):
        transport.exact(args, 'request_id order_id step', 'browser advance')
        request_id, order_id, step = (transport.ident(args[k]) for k in ('request_id', 'order_id', 'step'))
        operation = STEP_OPERATION.get(step)
        if operation is None:
            raise TaskError('Unknown browser workflow step')
        state = self.flow.state
        view = DepartmentView(state, transport.ident(department_id))
        order = state['orders'].get(order_id)
        if order is None or not view.owns_step(order['plan']['steps']):
            raise TaskError('Order is outside this department')
        key = 'BrowserAdvance.' + digest(encoded([department_id, request_id]).encode())
        previous = state['requests'].get(key)
        if previous is not None:
            if previous['operation'] != operation or previous['arguments']['order_id'] != order_id:
                raise TaskError('Request identifier already used for a different order step')
        else:
            if NEXT_STEP.get(order['status']) != step:
                raise TaskError('Work order is not ready for this step')
            self._apply(state, order, key, step)
            order = self.flow.state['orders'][order_id]
        return {'request_id': request_id, 'order': browser_summary(order)}

    def _apply(self, state, order, key, step):
        order_id = order['order_id']
        if step == 'release':
            endpoint_id = order['parameters']['source_endpoint']
            endpoints = state['definition']['transport_definition']['endpoints']
            source = next(row['principal'] for row in endpoints if row['id'] == endpoint_id)
            self.flow.act('release', source, key, order_id=order_id)
        elif step == 'transport':
            self.flow.act('dispatch', owner(state), key, order_id=order_id)
            envelope = self.flow.envelope(order_id)
            adapter = {'human': HumanTeleportMock, 'robot': RobotTeleportMock}[envelope['agent_kind']]
            for record in adapter(envelope['agent_id']).submit(envelope):
                arguments = record['args'].copy()
                arguments['order_id'] = arguments.pop('job_id')
                self.flow.act(record['operation'], record['principal'], record['request_id'], **arguments)
        else:
            envelope = self.flow.envelope(order_id)
            self.flow.act('accept', envelope['target_principal'], key, order_id=order_id,
                          endpoint_id=envelope['target_endpoint'], rack_id=envelope['rack_id'],
                          manifest=envelope['manifest'])


_runner = None


def initialize(profile, profile_sha256, database=None):
    global _runner
    _runner = BrowserOrders(ROOT / 'session.sqlite3', ROOT / profile, profile_sha256, database)
    return encoded({'result': {'mode': 'synthetic_browser_session'}, 'database': _runner.database()})


def handle(operation, department_id, arguments):
    write = operation in {'request', 'advance'}
    handlers = {'read': _runner.read, 'request': _runner.request, 'advance': _runner.advance}
    try:
        function = handlers.get(operation)
        if function is None:
            raise TaskError('Unsupported browser work-order operation')
        result = function(department_id, json.loads(arguments)) if write else function(department_id)
        response = {'result': result}
    except (RequestError, TaskError, sqlite3.Error) as error:
        response = {'error': str(error)}
    if write:
        response['database'] = _runner.database()
    return encoded(response)
