import http.client
import json
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.parse import urlencode

from intake.http import ProofRequestHandler, create_server


class QuietHandler(ProofRequestHandler):
    def log_message(self, format, *args):
        return


class LocalProof:
    def __init__(self, database):
        self.database = database
        self.server = None
        self.thread = None

    def start(self):
        self.server = create_server(self.database, 0, QuietHandler)
        self.thread = threading.Thread(target=self.server.serve_forever, kwargs={'poll_interval': 0.02})
        self.thread.start()
        return self

    def stop(self):
        if self.server is not None:
            self.server.shutdown()
            self.server.server_close()
            self.thread.join()
            self.server = None
            self.thread = None

    def restart(self):
        self.stop()
        self.start()

    def __enter__(self):
        return self.start()

    def __exit__(self, *_):
        self.stop()

    def _request(self, method, path, body=None, discard=False):
        client = http.client.HTTPConnection('127.0.0.1', self.server.server_port, timeout=5)
        try:
            if body is None:
                client.request(method, path)
            else:
                client.request(method, path, json.dumps(body), {'Content-Type': 'application/json'})
            response = client.getresponse()
            try:
                # Headers arrive after commit. Discard the representation before a caller can use it.
                return (response.status, None) if discard else (response.status, json.loads(response.read()))
            finally:
                response.close()
        finally:
            client.close()

    def post(self, path, body, *, discard=False):
        return self._request('POST', path, body, discard)

    def get(self, path, **query):
        return self._request('GET', path + '?' + urlencode(query))


def sample(name):
    path = Path(__file__).resolve().parents[1] / 'samples' / (name + '.json')
    return json.loads(path.read_text(encoding='utf-8'))


def scenario(case_id, input_data, expected, actual, downstream_expected, downstream_actual, paths, oracle):
    print('POINTWISE_SCENARIO ' + json.dumps({
        'case_id': case_id, 'input': input_data, 'expected': expected, 'actual': actual,
        'downstream_expected': downstream_expected, 'downstream_actual': downstream_actual,
        'code_paths': paths, 'oracle': oracle,
    }, ensure_ascii=False, separators=(',', ':')), flush=True)


class ProofCase(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.service = LocalProof(Path(temporary.name) / 'proof.sqlite3').start()
        self.addCleanup(self.service.stop)

    def response(self, reply, status=200, error=None):
        found_status, value = reply
        self.assertEqual(found_status, status, value)
        if error is not None:
            self.assertEqual(value['error'], error)
        return value

    def post(self, path, payload):
        return self.response(self.service.post(path, payload))

    def issue(self):
        day = sample('requests')
        self.post('/register_art', sample('source'))
        self.post('/release', day['release'])
        return self.post('/claim', day['claim'])

    def apply(self, operation_id, operation, claim_id='C1'):
        return self.post('/apply', {'claim_id': claim_id, 'operation_id': operation_id, 'operation': operation})

    def paint(self, operation_id, color, cells=None, claim_id='C1'):
        return self.apply(operation_id, {'kind': 'paint', 'color': color,
                                        'cells': [[0, 0]] if cells is None else cells}, claim_id)

    def erase(self, operation_id, cells=None, claim_id='C1'):
        return self.apply(operation_id, {'kind': 'erase', 'cells': [[0, 0]] if cells is None else cells}, claim_id)

    def receive(self, receipt, claim_id='C1'):
        return self.post('/receive', {'claim_id': claim_id, 'receipt': receipt})

    def progress(self, claim_id='C1'):
        return self.response(self.service.get('/progress', claim_id=claim_id))

    def close(self, claim_id='C1', close_id='end'):
        return self.post('/close', {'claim_id': claim_id, 'close_id': close_id})

    def seal(self, declaration, book_id='book', claim_id='C1'):
        return self.post('/seal', {'book_id': book_id, 'claim_id': claim_id, 'declaration': declaration})

    def lookup(self, book_id='book'):
        return self.response(self.service.get('/lookup', book_id=book_id))
