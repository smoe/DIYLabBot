"""Run the checked synthetic pilot in the browser's private SQLite filesystem."""
import base64
import binascii
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory

import async_transport_domain as transport
import iegt_plate_demand as demand
from department_orders_view import (DepartmentView, NEXT_STEP, REQUEST_FIELDS, RequestError, actionable_summary, advance_order,
                                    advance_station, owner, request_key, station_snapshot)
from lab3003_orders import LabOrders, RUN_ID as LAB_RUN_ID, load_protocol, protocol_catalog
from manual_tasks import Journal, TaskError, digest, encoded
from work_order_sources import ROOT, load_definition
from work_orders import WorkOrders


RUN_ID = 'BrowserWorkOrders'


class IncompatibleJournal(TaskError):
    pass


def _inputs(profile, profile_sha256):
    definition = load_definition(ROOT / profile)
    if definition['source_files_sha256'][definition['source']] != profile_sha256:
        raise TaskError('Browser work-order profile differs from its manifest')
    return definition, load_protocol()


def _database_bytes(database):
    try:
        content = base64.b64decode(database, validate=True)
    except (TypeError, ValueError, binascii.Error):
        raise TaskError('Invalid browser work-order journal') from None
    if not content.startswith(b'SQLite format 3\0'):
        raise TaskError('Invalid browser work-order journal')
    return content


def _saved(journal, definition, protocol):
    saved, _ = journal.get_current(RUN_ID, verify=True)
    if saved.get('definition') != definition:
        raise IncompatibleJournal('Browser work-order journal belongs to another profile revision')
    laboratory, _ = journal.get_current(LAB_RUN_ID, verify=True)
    if laboratory.get('definition') not in (protocol, protocol_catalog(protocol)):
        raise IncompatibleJournal('Laboratory protocol differs from the saved revision')
    before = WorkOrders.open(journal, RUN_ID).state
    lab = LabOrders(journal, create=False)
    transport.require(lab.state['orders'].keys().isdisjoint(before['orders']),
                      'Laboratory and transport orders share an identifier')
    return before, lab


def journal_contract(profile, profile_sha256):
    """Derive storage identity from the two leading, source-checked definitions."""
    definition, protocol = _inputs(profile, profile_sha256)

    def identity(laboratory):
        return digest(encoded({'orders': definition, 'laboratory': laboratory}).encode())

    return encoded({'identity': identity(protocol_catalog(protocol)), 'previous_identity': identity(protocol)})


def inspect_journal(profile, profile_sha256, database):
    """Check a disposable copy without resume, admission, migration or effects."""
    definition, protocol = _inputs(profile, profile_sha256)
    try:
        content = _database_bytes(database)
        with TemporaryDirectory(prefix='order-journal-check-') as directory:
            path = Path(directory) / 'candidate.sqlite3'
            path.write_bytes(content)
            with Journal(path) as journal:
                state, lab = _saved(journal, definition, protocol)
                orders = sorted([*state['orders'], *lab.state['orders']])
                events = len(journal.history(RUN_ID)) + len(journal.history(LAB_RUN_ID))
            if path.read_bytes() != content:
                raise TaskError('Opening this journal would require changes; automatic migration is disabled')
        return encoded({'compatible': True, 'database_sha256': digest(content),
                        'order_ids': orders, 'events': events})
    except IncompatibleJournal as error:
        return encoded({'compatible': False, 'kind': 'incompatible', 'message': str(error)})
    except (TaskError, sqlite3.Error) as error:
        return encoded({'compatible': False, 'kind': 'invalid', 'message': str(error)})


class BrowserOrders:
    def __init__(self, path, profile, profile_sha256, database=None):
        self.path = Path(path)
        definition, protocol = _inputs(profile, profile_sha256)
        if self.path.exists():
            raise TaskError('Browser work-order journal already initialized')
        if database is not None:
            self.path.write_bytes(_database_bytes(database))
        self.journal = Journal(self.path)
        try:
            if database is None:
                self.flow = WorkOrders.create(self.journal, RUN_ID, definition)
                self.flow.act('admit', owner(self.flow.state), 'Browser.Admit')
                self.lab = LabOrders(self.journal, create=True)
            else:
                before, self.lab = _saved(self.journal, definition, protocol)
                pending_use = demand.enabled(definition) and any(
                    use['status'] == 'intended' and use['session'] == before['transport']['session']
                    for use in before.get('tips', {}).get('tip_uses', {}).values())
                if pending_use or any(order['status'] in ('transporting', 'delivering')
                                      for order in before['orders'].values()):
                    self.flow = WorkOrders.open(self.journal, RUN_ID, resume=True, principal=owner(before))
                else:
                    # A clean saved tab is the same logical session. An undispatched job
                    # can still be dispatched explicitly after switching walkthroughs.
                    self.flow = WorkOrders(self.journal, RUN_ID, before['transport']['session'])
            transport.require(self.lab.state['orders'].keys().isdisjoint(self.flow.state['orders']),
                              'Laboratory and transport orders share an identifier')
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
            order.setdefault('next_step', NEXT_STEP.get(order['status']))
        self.lab.include_in(snapshot)
        return snapshot

    def request(self, department_id, args):
        if (not isinstance(args, dict) or not {'request_id', 'order_id'} <= args.keys()
                or not args.keys() <= {'request_id', 'order_id', *REQUEST_FIELDS}):
            raise TaskError('Invalid browser work-order request fields')
        for value in args.values():
            transport.ident(value)
        state = self.flow.state
        view = DepartmentView(state, transport.ident(department_id))
        key = request_key(department_id, args['request_id'])
        if demand.enabled(state['definition']):
            transport.require(not args['order_id'].startswith(demand.PREFIX), 'Reserved tip supply order identifier')
        if args.get('routine_id') in self.lab.protocols:
            transport.require(args['order_id'] not in state['orders'] and key not in state['requests'],
                              'Transport order or request identity already exists')
            return self.lab.act(department_id, args, request=True)
        laboratory = self.lab.state
        transport.require(args['order_id'] not in laboratory['orders']
                          and 'routine_id' not in laboratory['requests'].get(args['request_id'], {}),
                          'Laboratory order or request identity already exists')
        bindings = view.request_arguments(args, state['requests'].get(key))
        self.flow.act('request', owner(state), key, **bindings)
        current = self.flow.state
        return {'request_id': args['request_id'], 'order': actionable_summary(current['orders'][args['order_id']], current)}

    def advance(self, department_id, args):
        if isinstance(args, dict) and transport.ident(args.get('order_id')) in self.lab.state['orders']:
            return self.lab.act(department_id, args)
        return advance_order(self.flow, department_id, args)

    def read_station(self, station_id):
        return station_snapshot(self.flow.state, station_id, True)

    def advance_station(self, station_id, args):
        return advance_station(self.flow, station_id, args)


_runner = None


def initialize(profile, profile_sha256, database=None):
    global _runner
    _runner = BrowserOrders(ROOT / 'session.sqlite3', ROOT / profile, profile_sha256, database)
    return encoded({'result': {'mode': 'synthetic_browser_session'}, 'database': _runner.database()})


def handle(operation, department_id, arguments):
    write = operation in {'request', 'advance', 'advance_station'}
    handlers = {'read': _runner.read, 'request': _runner.request, 'advance': _runner.advance,
                'read_station': _runner.read_station, 'advance_station': _runner.advance_station}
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
