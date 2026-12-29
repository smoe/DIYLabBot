"""Serve a local monitor-wall preview and its synthetic work-order journal."""
import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import re
import sqlite3
import sys
from threading import Lock

import async_transport_domain as transport
import iegt_plate_demand as demand
from department_orders_view import (DepartmentView, NEXT_STEP, REQUEST_FIELDS, RequestError, advance_order, advance_station,
                                    order_summary, owner, request_key, station_snapshot)
from manual_tasks import Journal, TaskError, digest, encoded
from run_async_transport import parse_json
from run_material_lifecycle import runtime_path
from work_order_sources import HUMAN_STATION_SOURCE, ROOT, SOURCE, TIP_DEMAND_SOURCE, load_definition
from work_orders import WorkOrders


HOST = '127.0.0.1'
MAX_BODY = 4096
DEPARTMENT_PATH = re.compile(r'/__department_orders/([A-Za-z0-9_.-]{1,160})')
ADVANCE_PATH = re.compile(r'/__department_orders/([A-Za-z0-9_.-]{1,160})/advance')
STATION_PATH = re.compile(r'/__human_stations/([A-Za-z0-9_.-]{1,160})')


class DepartmentOrders:
    """Access one journal root using only the synthetic owner chosen at startup."""

    def __init__(self, store, run_id, mode='read_only', *, profile=None, preview_profile_sha256=None):
        self.store = Path(store)
        self.run_id = transport.ident(run_id)
        self.lock = Lock()
        self.session = None
        self.preview_profile_sha256 = preview_profile_sha256
        if profile is not None and mode != 'create':
            raise TaskError('Only a newly created root can select a work-order profile')
        if mode != 'create' and not self.store.is_file():
            raise TaskError('Existing work-order journal required')
        definition = None
        if mode == 'create' and preview_profile_sha256 is not None:
            if profile is None:
                profile = next((path for path in (HUMAN_STATION_SOURCE, TIP_DEMAND_SOURCE)
                                if digest(path.read_bytes()) == preview_profile_sha256), SOURCE)
            definition = load_definition(profile or SOURCE)
            self._check_profile(definition)
        with Journal(self.store) as journal:
            if mode == 'create':
                flow = WorkOrders.create(journal, self.run_id, definition=definition or profile)
                flow.act('admit', owner(flow.state), 'DepartmentWall.Admit')
            else:
                flow = WorkOrders.open(journal, self.run_id)
                state = flow.state
                self._check_profile(state['definition'])
                if mode == 'resume':
                    if not state['transport']['admitted']:
                        raise TaskError('An admitted work-order root is required for write access')
                    flow = WorkOrders.open(journal, self.run_id, resume=True, principal=owner(state))
            self.session = flow.session

    def read(self, department_id):
        with self.lock, Journal(self.store) as journal:
            state = WorkOrders(journal, self.run_id, self.session).state
            self._check_profile(state['definition'])
            demo_stations = bool(state['definition'].get('stations'))
            snapshot = DepartmentView(state, department_id).snapshot(self._can_write(state), include_finished=demo_stations)
            if demo_stations:
                for order in snapshot['orders']:
                    order.setdefault('next_step', NEXT_STEP.get(order['status']))
            return snapshot

    def read_station(self, station_id):
        with self.lock, Journal(self.store) as journal:
            state = WorkOrders(journal, self.run_id, self.session).state
            self._check_profile(state['definition'])
            return station_snapshot(state, station_id, self._can_write(state))

    def advance(self, scope_id, body, *, station=False):
        with self.lock, Journal(self.store) as journal:
            flow = WorkOrders(journal, self.run_id, self.session)
            state = flow.state
            self._check_profile(state['definition'])
            order = state['orders'].get(body.get('order_id'), {})
            service = 'return_trip' in order or order.get('plan', {}).get('kind') in ('tip_supply', 'result')
            if not self._can_write(state) or not (service or state['definition'].get('stations')):
                raise RequestError(403, 'The pilot journal is read-only for this action')
            action = advance_station if station else advance_order
            return action(flow, scope_id, body)

    def request(self, department_id, body):
        with self.lock, Journal(self.store) as journal:
            flow = WorkOrders(journal, self.run_id, self.session)
            state = flow.state
            self._check_profile(state['definition'])
            view = DepartmentView(state, department_id)
            if not self._can_write(state):
                raise RequestError(403, 'The monitor wall is read-only for this journal session')
            request_id = request_key(department_id, body['request_id'])
            arguments = view.request_arguments(body, state['requests'].get(request_id))
            result = flow.act('request', owner(state), request_id, **arguments)
            order = result['result']['order']
            if demand.enabled(state['definition']):
                state = flow.state
                order = state['orders'][body['order_id']]
            return {'request_id': body['request_id'], 'order': order_summary(order, state)}

    def _can_write(self, state):
        queue = state['transport']
        return self.session is not None and self.session == queue['session'] and queue['admitted']

    def _check_profile(self, definition):
        if (self.preview_profile_sha256 is not None
                and definition['source_files_sha256'][definition['source']] != self.preview_profile_sha256):
            raise TaskError('Monitor-wall preview and work-order root use different profile revisions')


class DepartmentMonitorServer(ThreadingHTTPServer):
    def __init__(self, port, orders, html=None):
        super().__init__((HOST, port), DepartmentMonitorHandler)
        self.orders = orders
        self.html = html
        self.host_header = HOST if self.server_port == 80 else f'{HOST}:{self.server_port}'
        self.origin = f'http://{self.host_header}'


class DepartmentMonitorHandler(BaseHTTPRequestHandler):
    def setup(self):
        self.request.settimeout(5)
        super().setup()

    def do_GET(self):
        self._dispatch(write=False)

    def do_POST(self):
        self._dispatch(write=True)

    def log_message(self, *_):
        pass

    def _dispatch(self, *, write):
        try:
            self._check_origin(write)
            if not write and self.path == '/' and self.server.html is not None:
                self._send(200, self.server.html, 'text/html; charset=utf-8')
                return
            department = DEPARTMENT_PATH.fullmatch(self.path)
            advance = ADVANCE_PATH.fullmatch(self.path) if write else None
            station = STATION_PATH.fullmatch(self.path)
            if station:
                result = (self.server.orders.advance(station[1], self._read_request(advance=True), station=True)
                          if write else self.server.orders.read_station(station[1]))
            elif advance:
                result = self.server.orders.advance(advance[1], self._read_request(advance=True))
            elif department:
                result = (self.server.orders.request(department[1], self._read_request())
                          if write else self.server.orders.read(department[1]))
            else:
                raise RequestError(404, 'Unknown local resource')
        except RequestError as error:
            self._json(error.status, {'error': str(error)})
        except transport.DomainError as error:
            self._json(409 if write else 503, {'error': str(error) if write else 'Local journal unavailable'})
        except (TaskError, OSError, sqlite3.Error):
            self._json(503, {'error': 'Local journal unavailable'})
        else:
            self._json(200, result)

    def _check_origin(self, write):
        if self.headers.get_all('Host') != [self.server.host_header]:
            raise RequestError(403, 'Unexpected Host')
        origins = self.headers.get_all('Origin')
        if (origins != [self.server.origin] and (write or origins is not None)
                or self.headers.get('Sec-Fetch-Site') in {'cross-site', 'same-site'}):
            raise RequestError(403, 'Same-origin request required')

    def _read_request(self, *, advance=False):
        if self.headers.get_all('Transfer-Encoding'):
            raise RequestError(400, 'Request transfer encoding is unsupported')
        lengths = self.headers.get_all('Content-Length', [])
        if len(lengths) != 1 or not re.fullmatch(r'[0-9]{1,4}', lengths[0]):
            raise RequestError(400, 'A bounded Content-Length is required')
        length = int(lengths[0])
        if not 0 < length <= MAX_BODY:
            raise RequestError(413, 'Request body size outside the allowed range')
        if len(self.headers.get_all('Content-Type', [])) != 1 or self.headers.get_content_type() != 'application/json':
            raise RequestError(415, 'An application/json request is required')
        try:
            raw = self.rfile.read(length)
            if len(raw) != length:
                raise ValueError('Incomplete body')
            body = parse_json(raw.decode('utf-8'))
            required = {'request_id', 'order_id'}
            optional = REQUEST_FIELDS
            if advance:
                required = {*required, 'step'}
                optional = set()
            if not isinstance(body, dict) or not required <= body.keys() <= required | optional:
                raise ValueError('Unexpected request fields')
            for value in body.values():
                transport.ident(value)
        except (ValueError, TimeoutError, RecursionError):
            raise RequestError(400, 'Invalid work-order request JSON') from None
        return body

    def _json(self, status, data):
        self._send(status, encoded(data).encode(), 'application/json; charset=utf-8')

    def _send(self, status, body, content_type):
        self.send_response(status)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Security-Policy', "frame-ancestors 'none'")
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('X-Frame-Options', 'DENY')
        self.end_headers()
        self.wfile.write(body)


def _preview(path):
    if path is None:
        return None, None
    path = path.resolve()
    output = ROOT / 'exports'
    if not path.is_relative_to(output) or path.suffix.lower() != '.html' or not path.is_file():
        raise TaskError('Preview must be a generated .html file in this project exports/ directory')
    receipt_path = path.with_name('placement-report.json').resolve()
    if not receipt_path.is_relative_to(output) or not receipt_path.is_file():
        raise TaskError('Preview requires its associated placement-report.json')
    receipt = parse_json(receipt_path.read_text(encoding='utf-8'))
    html = path.read_bytes()
    if (not isinstance(receipt, dict) or receipt.get('format') != 'solidcraftbot.department-wall-preview/1'
            or receipt.get('preview_html_sha256') != digest(html)):
        raise TaskError('Monitor-wall HTML differs from its checked preview receipt')
    profile_sha256 = receipt.get('work_order_profile_sha256')
    transport.checksum(profile_sha256)
    return html, profile_sha256


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--store', required=True, type=Path, help='Work-order journal under exports/')
    parser.add_argument('--run-id', required=True, help='Identifier of the synthetic journal root')
    parser.add_argument('--port', type=int, default=8765, help='Loopback port, or 0 for a free port')
    parser.add_argument('--html', type=Path, help='Generated .html file under exports/ served at /')
    parser.add_argument('--profile', type=Path, help='Repository-local work-order profile, only with --create')
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument('--create', dest='mode', action='store_const', const='create', help='Admit a new synthetic root')
    modes.add_argument('--resume', dest='mode', action='store_const', const='resume', help='Adopt an existing root for writes')
    modes.add_argument('--read-only', dest='mode', action='store_const', const='read_only', help='Read an existing root')
    parser.set_defaults(mode='read_only')
    args = parser.parse_args(argv)
    try:
        if not 0 <= args.port <= 65535:
            raise TaskError('TCP port must be between 0 and 65535')
        html, profile_sha256 = _preview(args.html)
        with DepartmentMonitorServer(args.port, None, html) as server:
            server.orders = DepartmentOrders(runtime_path(args.store), args.run_id, args.mode, profile=args.profile,
                                             preview_profile_sha256=profile_sha256)
            print(encoded({'url': server.origin + '/', 'run_id': args.run_id,
                           'write_enabled': server.orders.session is not None}), flush=True)
            server.serve_forever()
    except KeyboardInterrupt:
        return 0
    except (ValueError, OSError, sqlite3.Error) as error:
        print(str(error), file=sys.stderr)
        return 2
    return 0


if __name__ == '__main__':
    sys.exit(main())
