import tempfile
from pathlib import Path

from samples.pair_demo import run_pair_day
from tests.http_fixture import LocalProof, sample, scenario


def _value(reply, expected_status=200):
    status, payload = reply
    if status != expected_status:
        raise AssertionError(f'expected HTTP {expected_status}, got {status}: {payload!r}')
    return payload


def _match(actual, expected):
    if actual != expected:
        raise AssertionError(f'expected {expected!r}, got {actual!r}')


def run_day(service, *, demonstrate_gap=False):
    source = sample('source')
    plan = sample('requests')
    golden = sample('expected_book')
    _value(service.post('/register_art', source))
    _value(service.post('/release', plan['release']))
    claim = _value(service.post('/claim', plan['claim']))
    _match(claim['proof'], golden['pages']['proof'])
    claim_id = claim['claim_id']
    receipts = [_value(service.post('/apply', operation)) for operation in plan['operations']]
    _match(receipts, golden['receipt_index'])
    for receipt in receipts[:-1]:
        _value(service.post('/receive', {'claim_id': claim_id, 'receipt': receipt}))
    declaration = _value(service.post('/close', plan['close']))
    _match(declaration, golden['declaration'])
    seal_request = {**plan['seal'], 'declaration': declaration}
    expected_missing = {'error': 'incomplete', 'missing_ordinals': [3]}
    if demonstrate_gap:
        actual_missing = _value(service.post('/seal', seal_request), 409)
        _match(actual_missing, expected_missing)
        report = _value(service.get('/progress', claim_id=claim_id))
        _match(report['received_ordinals'], [1, 2])
        _match(report['missing_ordinals'], [3])
        _match(report['grid'][0]['color'], '红')
    _value(service.post('/receive', {'claim_id': claim_id, 'receipt': receipts[-1]}))
    _match(_value(service.post('/seal', seal_request)), golden)
    if demonstrate_gap:
        service.restart()
    actual_book = _value(service.get('/lookup', book_id=plan['seal']['book_id']))
    _match(actual_book, golden)
    if demonstrate_gap:
        scenario('incomplete', {'source': source, 'requests': plan, 'received_before_seal': [1, 2]},
                 expected_missing, actual_missing, golden, actual_book,
                 ['intake/receive.py', 'intake/closeout.py', 'book/eligibility.py', 'book/layout.py', 'book/lookup.py'],
                 '收台末任次是 3，首封前只收到 1、2。手算第三笔只擦红，纸点 (13,23) 的蓝层来自首笔。')
    return actual_book


def main():
    with tempfile.TemporaryDirectory() as directory:
        with LocalProof(Path(directory) / 'demo.sqlite3') as service:
            run_day(service, demonstrate_gap=True)
            run_pair_day(service)


if __name__ == '__main__':
    main()
