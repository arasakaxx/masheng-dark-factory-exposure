import base64
import hashlib
import json
import os
import re
from pathlib import Path
import threading
import zlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qsl, unquote, urlsplit

from fleet import Fleet, check, error, fields, string, validate

DASHBOARD = Path(__file__).with_name('dashboard.html').read_bytes()
ROUTES = [
    ('POST', r'/advisories/([^/]+)/amendments', 'amendments', ('feed',)),
    ('POST', r'/advisories/([^/]+)/withdrawal', 'withdrawal', ('feed',)),
    ('POST', r'/acceptances', 'acceptances', ('ops','team')),
    ('POST', r'/yanks', 'yanks', ('feed',)),
    ('POST', r'/freezes', 'freezes', ('ops', 'team')),
    ('POST', r'/releases', 'releases', ('feed',)),
    ('POST', r'/advisories', 'advisories', ('feed',)),
    ('POST', r'/advisories/([^/]+)/exploited', 'exploited', ('feed',)),
    ('POST', r'/deployments/([^/]+)/scans', 'scans', ('scanner',)),
    ('POST', r'/deployments/([^/]+)/changes', 'changes', ('ops',)),
    ('POST', r'/plans', 'plans', ('ops',)),
    ('POST', r'/tokens', 'tokens', ('ops',)),
    ('GET', r'/deployments/([^/]+)', 'deployment', ('ops', 'team')),
    ('GET', r'/advisories/([^/]+)', 'advisory', ('ops',)),
    ('GET', r'/summary', 'summary', ('ops',)),
    ('GET', r'/exposures', 'exposures', ('ops', 'team')),
]
INVALID = (ValueError, KeyError, TypeError, RecursionError, OverflowError, zlib.error)
STARTING = os.getenv('PLAN_POLICY') == 'starting'


def encode(obj):
    return json.dumps(obj, separators=(',', ':'), sort_keys=True).encode()


def response(pair):
    status, data = pair
    return status, encode(data)


def route(method, path):
    for verb, pattern, op, roles in ROUTES:
        if method == verb and (m := re.fullmatch(pattern, path)):
            return op, m[1] if m.groups() else None, roles
    return None, None, ()


def authorize(f, caller, op, ident, roles):
    if not caller:
        return error('unauthenticated', 401)
    if caller.split('/')[0] not in roles:
        return error('forbidden', 403)
    if ((op in ('advisory', 'exploited', 'amendments', 'withdrawal') and ident not in f.ads)
            or (op in ('scans', 'changes') and ident not in f.deps)
            or (op == 'deployment' and not f.visible(caller, ident))):
        return error('not_found', 404)


def original_shape(value):
    if isinstance(value, list):
        return [original_shape(x) for x in value]
    if isinstance(value, dict):
        return {k: original_shape(v) for k,v in value.items() if k != 'ecosystem'}
    return value


def apply_event(f, event, op, ident, era=4):
    caller, path, key, body, policy = event[:5]
    if len(event) == 6:
        check(op == 'plans')
        upgrades = event[5]
        if era == 1:
            for u in upgrades:
                fields(u, 'deployment_id package version')
            upgrades = [dict(u, ecosystem='plain') for u in upgrades]
        f.accept_saved_plan(body, upgrades)
        reply = 201, dict(plan=dict(body, upgrades=event[5]))
    else:
        reply = f.transition(op, ident, body, policy, caller, era)
        if op == 'plans' and reply[0] == 201:
            # Retain the chosen upgrades with the keyed request. Plans never
            # change installed versions, so replay only needs the day marker.
            event.append(reply[1]['plan']['upgrades'])
    if era < 4 and 'advisory' in reply[1]:
        reply = reply[0], dict(advisory={k:v for k,v in reply[1]['advisory'].items()
                                         if k not in ('amended_day','withdrawn_day')})
    if era < 3 and op == "releases" and reply[0] == 201:
        del reply[1]["release"]["requires"]
    if era == 1:
        reply = reply[0], original_shape(reply[1])
    status, result = response(reply)
    if status < 300:
        f.summary_cache = None
        f.day = max(f.day, body['day'])
    f.keys[caller, key] = path, body, (status, result)
    return status, result


def record(event):
    data = encode(event)
    return hashlib.sha256(data).hexdigest().encode() + b' ' + data + b'\n'


# The day at the schema 3 boundary is also the oldest readable day.
BOUNDARY = {'schema': 2}
CURRENT = {'schema': 3}
REVISIONS = {'schema': 4}


def restore(data, schema=1):
    era = 1
    f = None
    for line in data.splitlines(keepends=True):
        event = json.loads(line[65:])
        check(line == record(event))
        if f is None:
            f = Fleet(event)
            continue
        if event in (BOUNDARY, CURRENT, REVISIONS):
            era += 1
            check(era <= schema and line == record({'schema': era}))
            if era == 4:
                f.scan_floor = f.day
            if era == 3:
                f.floor = f.day
            continue
        check(type(event) is list and len(event) in (5, 6))
        caller, path, key, body, policy = event[:5]
        op, ident, roles = route('POST', string(path))
        check(op and string(caller) in f.tokens and not authorize(f, caller, op, ident, roles))
        check(len(string(key)) <= 200 and (caller, key) not in f.keys and type(policy) is bool)
        validate(op, body, f.ads.get(ident))
        if era < 4:
            check(op not in ('amendments','withdrawal','acceptances') and 'since' not in body)
        if op == 'acceptances':
            check(f.visible(caller,body['deployment_id']))
        check(era >= 3 or "requires" not in body)
        if era == 1:
            check(op not in ('yanks','freezes') and original_shape(body) == body)
        apply_event(f, event, op, ident, era)
    check(f is not None and era == schema)
    return f


def document(data):
    payload = base64.b64encode(zlib.compress(data, 1)).decode()
    return dict(format='exposure', schema=4, payload=payload,
                digest=hashlib.sha256(payload.encode()).hexdigest())


def unpack(obj):
    fields(obj, 'format schema payload digest')
    check(obj['format'] == 'exposure' and type(obj['schema']) is int and obj['schema'] in (1,2,3,4))
    payload = string(obj['payload'])
    check(hashlib.sha256(payload.encode()).hexdigest() == obj['digest'])
    decoder = zlib.decompressobj()
    data = decoder.decompress(base64.b64decode(payload, validate=True), 512 << 20)
    check(decoder.eof and not decoder.unused_data)
    fleet = restore(data, obj['schema'])
    if obj['schema'] == 1:
        data += record(BOUNDARY)
    if obj["schema"] < 3:
        fleet.floor = fleet.day
        data += record(CURRENT)
    if obj['schema'] < 4:
        fleet.scan_floor = fleet.day
        data += record(REVISIONS)
    return fleet, data


class Journal:
    """Each acknowledged mutation has a complete, synced event on disk."""
    def __init__(self):
        self.lock = threading.Lock()
        self.flush_lock = threading.Lock()
        self.serial = self.synced = 0
        self.cache = None
        self.file = open('events', 'a+b', buffering=0)
        self.file.seek(0)
        data = self.file.read()
        end = data.rfind(b'\n') + 1
        self.file.truncate(end)
        self.fleet = restore(data[:end], 4) if end else None

    def replace(self, fleet, data):
        with open('new', 'wb') as out:
            out.write(data)
            out.flush()
            os.fsync(out.fileno())
        os.replace('new', 'events')
        directory = os.open('.', os.O_RDONLY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
        self.file.close()
        self.file = open('events', 'a+b', buffering=0)
        self.fleet = fleet
        self.cache = None
        self.synced = self.serial
        return 204, b''

    def dispatch(self, method, url, headers, raw):
        f = self.fleet
        path = unquote(url.path)
        if method == 'POST' and path == '/_test/reset':
            b = json.loads(raw)
            return self.replace(Fleet(b), record(b)+record(BOUNDARY)+record(CURRENT)+record(REVISIONS))
        if method == 'POST' and path == '/_test/import':
            return self.replace(*unpack(json.loads(raw)))
        if method == 'GET' and path == '/_test/export' and f:
            if self.cache is None:
                with open('events', 'rb') as source:
                    self.cache = encode(document(source.read()))
            return 200, self.cache
        op, ident, roles = route(method, path)
        if not op:
            return response(error('not_found', 404))
        auth = headers.get('Authorization', '')
        caller = f.auth.get(auth[7:]) if f and auth.startswith('Bearer ') else None
        refusal = authorize(f, caller, op, ident, roles)
        if refusal:
            return response(refusal)
        if method == 'GET':
            q = dict(parse_qsl(url.query, keep_blank_values=True))
            if op in ('deployment','advisory'):
                check('known' not in q and (op != 'advisory' or 'as_of' not in q))
            if op == 'deployment':
                return response((200, dict(deployment=f.at(ident, f.as_of(q))[0])))
            if op == 'advisory':
                return response((200, dict(advisory=f.ads[ident])))
            if op == 'summary':
                return response((200, f.summary(*f.view(q))))
            return response(f.exposures(caller, q))
        b = json.loads(raw)
        validate(op, b, f.ads.get(ident))
        if op == 'acceptances' and not f.visible(caller,b['deployment_id']):
            return response(error('not_found',404))
        key = headers.get('Idempotency-Key', '')
        check(1 <= len(key) <= 200)
        prior = f.keys.get((caller, key))
        if prior:
            if prior[:2] == (path, b):
                return prior[2]
            return response(error('idempotency_key_reuse'))
        event = [caller, path, key, b, STARTING]
        result = apply_event(f, event, op, ident)
        line = record(event)
        if self.file.write(line) != len(line):
            os._exit(1)
        self.serial += 1
        self.cache = None
        return result

    def request(self, method, url, headers, raw):
        with self.lock:
            try:
                result = self.dispatch(method, url, headers, raw)
            except INVALID:
                result = response(error('validation_failed', 422))
            serial = self.serial
        # Concurrent writes may join a sync. Readers wait for the generation
        # they observed too. Duplicate the descriptor across atomic replaces.
        if serial > self.synced:
            with self.flush_lock:
                with self.lock:
                    if serial <= self.synced:
                        return result
                    target = self.serial
                    fd = os.dup(self.file.fileno())
                try:
                    os.fsync(fd)
                finally:
                    os.close(fd)
                with self.lock:
                    self.synced = max(self.synced, target)
        return result


class Handler(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'
    disable_nagle_algorithm = True

    def log_message(self, *args):
        pass

    def handle_request(self):
        try:
            size = int(self.headers.get('Content-Length', '0'))
            check(size >= 0)
            raw = self.rfile.read(size)
            check(len(raw) == size)
            url = urlsplit(self.path)
        except (ValueError, OverflowError):
            self.close_connection = True
            status, body = response(error('validation_failed', 422))
        else:
            if self.command == 'GET' and url.path == '/dashboard':
                status, body = 200, DASHBOARD
            elif self.command == 'GET' and url.path == '/health':
                status, body = 200, b'{"status":"ok"}'
            else:
                try:
                    status, body = journal.request(self.command, url, self.headers, raw)
                except OSError:
                    # A failed disk operation makes in-memory state unsafe.
                    os._exit(1)
        self.send_response_only(status)
        self.send_header('Content-Type', 'text/html; charset=utf-8' if body is DASHBOARD else 'application/json')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    do_GET = do_POST = do_DELETE = do_PUT = do_PATCH = do_OPTIONS = handle_request


if __name__ == '__main__':
    journal = Journal()
    ThreadingHTTPServer.request_queue_size = 128
    ThreadingHTTPServer(('0.0.0.0', int(os.getenv('PORT', '8080'))), Handler).serve_forever()
