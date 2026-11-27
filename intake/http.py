import argparse
import json
import sqlite3
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

from artwork.intake import initialize_artwork, register_art
from bench.closeout import close, initialize_bench_closeouts
from bench.receipts import initialize_receipts
from bench.session import apply, initialize_bench
from book.lookup import lookup
from book.seal import IncompleteSeal, initialize_books, seal
from edition.catalog import initialize_catalog
from edition.claims import claim, initialize_claims
from edition.releases import release
from intake.closeout import initialize_intake_closeouts
from intake.progress import ProgressReport, progress
from intake.receive import initialize_intake, receive
from pair.book import IncompletePairSeal, pair_lookup, pair_seal
from pair.catalog import open_pair
from pair.closeout import pair_close
from pair.intake import pair_progress, pair_receive
from pair.session import pair_apply, pair_observe
from pair.storage import initialize_pair
from proof_contract import Problem, canonical, fields


_POST = {
    '/register_art': (register_art, ('art_id', 'palette', 'rows', 'anchors')),
    '/release': (release, ('edition_id', 'art_id', 'window')),
    '/claim': (claim, ('claim_id', 'edition_id', 'bench_id')),
    '/apply': (apply, ('claim_id', 'operation_id', 'operation')),
    '/receive': (receive, ('claim_id', 'receipt')),
    '/close': (close, ('claim_id', 'close_id')),
    '/seal': (seal, ('book_id', 'claim_id', 'declaration')),
    '/pair/open': (open_pair, ('pair_id', 'edition_id', 'bench_ids')),
    '/pair/observe': (pair_observe, ('pair_id', 'bench_id', 'receipt')),
    '/pair/apply': (pair_apply, ('pair_id', 'bench_id', 'operation_id', 'operation')),
    '/pair/receive': (pair_receive, ('pair_id', 'receipt')),
    '/pair/close': (pair_close, ('pair_id', 'bench_id', 'close_id')),
    '/pair/seal': (pair_seal, ('pair_id', 'book_id', 'declarations')),
}
_GET = {'/progress': (progress, 'claim_id'), '/lookup': (lookup, 'book_id'),
        '/pair/progress': (pair_progress, 'pair_id'),
        '/pair/lookup': (pair_lookup, 'book_id')}
_INITIALIZERS = (initialize_artwork, initialize_catalog, initialize_claims, initialize_bench,
                 initialize_receipts, initialize_bench_closeouts, initialize_intake,
                 initialize_intake_closeouts, initialize_books, initialize_pair)


def _connect(database):
    conn = sqlite3.connect(database, isolation_level=None)
    conn.execute('PRAGMA foreign_keys = ON')
    return conn


def initialize_database(database):
    with closing(_connect(database)) as conn, conn:
        conn.execute('BEGIN IMMEDIATE')
        for initialize in _INITIALIZERS:
            initialize(conn)


def _json_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('duplicate JSON key')
        result[key] = value
    return result


def _reject_constant(token):
    raise ValueError('non-finite JSON value: ' + token)


def _finite_float(token):
    import math

    value = float(token)
    if not math.isfinite(value):
        _reject_constant(token)
    return value


class ProofRequestHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self._respond(False)

    def do_POST(self):
        self._respond(True)

    def _body(self):
        if self.headers.get_content_type() != 'application/json':
            raise Problem(415, 'expected_json')
        lengths = self.headers.get_all('Content-Length', [])
        if len(lengths) != 1 or self.headers.get('Transfer-Encoding') is not None:
            raise Problem(400, 'invalid_content_length')
        try:
            length = int(lengths[0])
            if length <= 0:
                raise ValueError('empty request')
            data = self.rfile.read(length)
            if len(data) != length:
                raise ValueError('incomplete request')
            return json.loads(data.decode('utf-8'), object_pairs_hook=_json_object,
                              parse_constant=_reject_constant, parse_float=_finite_float)
        except (ValueError, OverflowError, RecursionError) as error:
            raise Problem(400, 'invalid_json') from error

    def _request(self, write):
        try:
            target = urlsplit(self.path)
        except ValueError as error:
            raise Problem(400, 'invalid_target') from error
        if not write and target.path == "/health" and not target.query:
            return 200, {"status": "ready"}
        route = (_POST if write else _GET).get(target.path)
        if route is None:
            raise Problem(404, 'unknown_route')
        action, parameters = route
        if write:
            if target.query:
                raise Problem(400, 'unexpected_query')
            argument = fields(self._body(), parameters)
        else:
            try:
                query = parse_qs(target.query, keep_blank_values=True, strict_parsing=True)
            except ValueError as error:
                raise Problem(400, 'invalid_query') from error
            if set(query) != {parameters} or len(query[parameters]) != 1:
                raise Problem(400, 'invalid_query', expected=[parameters])
            argument = {parameters: query[parameters][0]}
        with closing(_connect(self.server.database)) as conn, conn:
            conn.execute('BEGIN IMMEDIATE' if write else 'BEGIN')
            result = action(conn, **argument)
        if isinstance(result, IncompleteSeal):
            return 409, {'error': 'incomplete', 'missing_ordinals': result.missing_ordinals}
        if isinstance(result, IncompletePairSeal):
            return 409, {'error': 'incomplete', 'missing_ordinals': result.missing_ordinals}
        if isinstance(result, ProgressReport):
            result = result.to_json()
        return 200, result

    def _respond(self, write):
        try:
            status, payload = self._request(write)
        except Problem as error:
            status, payload = error.status, error.body
        except sqlite3.OperationalError as error:
            if getattr(error, 'sqlite_errorname', '') not in ('SQLITE_BUSY', 'SQLITE_LOCKED'):
                raise
            status, payload = 503, {'error': 'database_busy'}
        encoded = canonical(payload).encode('ascii')
        try:
            self.send_response(status)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.send_header('Content-Length', str(len(encoded)))
            self.end_headers()
            self.wfile.write(encoded)
        except (BrokenPipeError, ConnectionResetError):
            # A caller may discard a reply after the operation commits.
            pass


def create_server(database, port, handler=ProofRequestHandler):
    initialize_database(database)
    server = ThreadingHTTPServer(('127.0.0.1', port), handler)
    server.database = database
    server.daemon_threads = False
    return server


def run_service(database, port):
    with create_server(database, port) as server:
        print(f'Listening on http://127.0.0.1:{server.server_port}', flush=True)
        server.serve_forever()


def main():
    parser = argparse.ArgumentParser(description='Community studio proof service')
    parser.add_argument('--db', required=True)
    parser.add_argument("--host", choices=("127.0.0.1",), default="127.0.0.1")
    parser.add_argument('--port', type=int, default=8765)
    args = parser.parse_args()
    try:
        run_service(args.db, args.port)
    except KeyboardInterrupt:
        return


if __name__ == '__main__':
    main()
