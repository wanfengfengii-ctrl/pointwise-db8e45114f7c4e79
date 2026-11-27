"""Dual-bench pair proof scenarios for the runnable studio demo."""
import copy

from tests.http_fixture import sample


def _value(reply, expected_status=200):
    status, payload = reply
    if status != expected_status:
        raise AssertionError(f'expected HTTP {expected_status}, got {status}: {payload!r}')
    return payload


def _line(label, value):
    print(f'  {label}: {value}')


def _cell(grid, cell):
    for entry in grid:
        if tuple(entry['cell']) == tuple(cell):
            return entry
    raise KeyError(cell)


def run_pair_day(service):
    _value(service.post('/register_art', sample('source')))
    _value(service.post('/release', sample('requests')['release']))

    print('双台校样 S1 —— 蓝笔迟交，红笔必须保留')
    _value(service.post('/pair/open', {'pair_id': 'S1', 'edition_id': 'Q1',
                                       'bench_ids': ['a', 'b']}))
    blue = _value(service.post('/pair/apply', {
        'pair_id': 'S1', 'bench_id': 'a', 'operation_id': 'B',
        'operation': {'kind': 'paint', 'color': '蓝', 'cells': [[0, 0], [1, 0]]}}))
    red = _value(service.post('/pair/apply', {
        'pair_id': 'S1', 'bench_id': 'b', 'operation_id': 'R',
        'operation': {'kind': 'paint', 'color': '红', 'cells': [[0, 0], [1, 0]]}}))
    erase = _value(service.post('/pair/apply', {
        'pair_id': 'S1', 'bench_id': 'a', 'operation_id': 'E',
        'operation': {'kind': 'erase', 'cells': [[0, 0], [1, 0]]}}))
    _line('a/E 逐格原目标', [(item['cell'], item['target']) for item in erase['targets']])
    # The bench may lose the reply, restart, and reclaim the same fixed receipt.
    service.restart()
    reclaimed = _value(service.post('/pair/apply', {
        'pair_id': 'S1', 'bench_id': 'a', 'operation_id': 'E',
        'operation': {'kind': 'erase', 'cells': [[0, 0], [1, 0]]}}))
    if reclaimed != erase:
        raise AssertionError('重开后同参复领应取回同一份擦单')
    # a then observes b's red brush; the fixed erase receipt stays unchanged.
    _value(service.post('/pair/observe', {'pair_id': 'S1', 'bench_id': 'a', 'receipt': red}))
    if _value(service.post('/pair/apply', {
            'pair_id': 'S1', 'bench_id': 'a', 'operation_id': 'E',
            'operation': {'kind': 'erase', 'cells': [[0, 0], [1, 0]]}})) != erase:
        raise AssertionError('领看不改写既有原单')
    # b observes a's erase, keeps its red brush visible, then erases [1,0].
    view = _value(service.post('/pair/observe', {'pair_id': 'S1', 'bench_id': 'b',
                                                 'receipt': erase}))
    if _cell(view, [1, 0])['source']['operation_id'] != 'R':
        raise AssertionError('b 领看擦单后仍应看见自己的红笔')
    follow = _value(service.post('/pair/apply', {
        'pair_id': 'S1', 'bench_id': 'b', 'operation_id': 'F',
        'operation': {'kind': 'erase', 'cells': [[1, 0]]}}))
    _line('b/F 原目标', follow['targets'][0]['target'])

    # Museum receives out of order: both erases and the red brush arrive before blue.
    _line('收 a/E', _value(service.post('/pair/receive', {'pair_id': 'S1', 'receipt': erase})))
    _line('收 b/R', _value(service.post('/pair/receive', {'pair_id': 'S1', 'receipt': red})))
    _line('收 b/F', _value(service.post('/pair/receive', {'pair_id': 'S1', 'receipt': follow})))
    holding = _value(service.get('/pair/progress', pair_id='S1'))
    _line('蓝笔欠交时两格现稿',
          [(entry['cell'], entry['color'],
            None if entry['source'] is None else entry['source']['operation_id'])
           for entry in holding['grid'][:2]])

    declarations = [
        _value(service.post('/pair/close', {'pair_id': 'S1', 'bench_id': 'a', 'close_id': 'ZA'})),
        _value(service.post('/pair/close', {'pair_id': 'S1', 'bench_id': 'b', 'close_id': 'ZB'})),
    ]
    blocked = _value(service.post('/pair/seal', {'pair_id': 'S1', 'book_id': 'K1',
                                                 'declarations': declarations}), 409)
    _line('欠件签册', blocked)

    # Blue arrives late; pending receipts verify automatically and red is retained.
    _line('补交 a/B', _value(service.post('/pair/receive', {'pair_id': 'S1', 'receipt': blue})))
    merged = _value(service.get('/pair/progress', pair_id='S1'))
    gray_cell, blank_cell = _cell(merged['grid'], [0, 0]), _cell(merged['grid'], [1, 0])
    _line('[0,0] 终稿', (gray_cell['color'], gray_cell['source']['bench_id'],
                        gray_cell['source']['operation_id']))
    _line('[1,0] 终稿', (blank_cell['color'], blank_cell['source']))
    if (gray_cell['color'], gray_cell['source']['operation_id']) != ('红', 'R'):
        raise AssertionError('蓝笔补交后红色必须保留')
    if blank_cell['color'] is not None:
        raise AssertionError('空格擦去红笔后仍应为空')
    # Re-delivery must not repeat a stroke or revive an erased brush.
    _value(service.post('/pair/receive', {'pair_id': 'S1', 'receipt': blue}))
    if _value(service.get('/pair/progress', pair_id='S1'))['grid'] != merged['grid']:
        raise AssertionError('原单重投不得改变稿面')

    book = _value(service.post('/pair/seal', {'pair_id': 'S1', 'book_id': 'K1',
                                              'declarations': declarations}))
    _line('册内索引顺序（笔次, 台号, 原单号）',
          [(entry['rank'], entry['bench_id'], entry['operation_id'])
           for entry in book['receipt_index']])
    service.restart()
    if _value(service.get('/pair/lookup', book_id='K1')) != book:
        raise AssertionError('重开后应查回同一固定双台册')
    _line('重开查册 K1', '与签册内容一致')

    print('双台校样 S2 —— 同色同号两笔按原出处辨清')
    _value(service.post('/pair/open', {'pair_id': 'S2', 'edition_id': 'Q1',
                                       'bench_ids': ['a', 'b']}))
    first = _value(service.post('/pair/apply', {
        'pair_id': 'S2', 'bench_id': 'a', 'operation_id': 'P',
        'operation': {'kind': 'paint', 'color': '蓝', 'cells': [[0, 0]]}}))
    _value(service.post('/pair/observe', {'pair_id': 'S2', 'bench_id': 'b',
                                          'receipt': first}))
    second = _value(service.post('/pair/apply', {
        'pair_id': 'S2', 'bench_id': 'b', 'operation_id': 'P',
        'operation': {'kind': 'paint', 'color': '蓝', 'cells': [[0, 0]]}}))
    _value(service.post('/pair/observe', {'pair_id': 'S2', 'bench_id': 'a',
                                          'receipt': second}))
    same_erase = _value(service.post('/pair/apply', {
        'pair_id': 'S2', 'bench_id': 'a', 'operation_id': 'E',
        'operation': {'kind': 'erase', 'cells': [[0, 0]]}}))
    _line('同色两笔的擦色目标', same_erase['targets'][0]['target'])
    _line('擦后本台结果', (same_erase['visible'][0]['color'],
                          same_erase['visible'][0]['source']['bench_id'],
                          same_erase['visible'][0]['source']['operation_id']))
    _value(service.post('/pair/receive', {'pair_id': 'S2', 'receipt': first}))
    _line('先收 a/P 与擦单', _value(service.post('/pair/receive',
                                                 {'pair_id': 'S2', 'receipt': same_erase})))
    forged = copy.deepcopy(same_erase)
    forged['targets'][0]['target'] = {'bench_id': 'a', 'operation_id': 'P'}
    conflict = _value(service.post('/pair/receive', {'pair_id': 'S2', 'receipt': forged}), 409)
    _line('篡改原目标的矛盾件', conflict)
    _line('补交 b/P 后自动核定', _value(service.post('/pair/receive',
                                                     {'pair_id': 'S2', 'receipt': second})))
    final_cell = _cell(_value(service.get('/pair/progress', pair_id='S2'))['grid'], [0, 0])
    _line('该格终稿来源', (final_cell['color'], final_cell['source']['bench_id'],
                          final_cell['source']['operation_id']))
    if (final_cell['color'], final_cell['source']['bench_id'],
            final_cell['source']['operation_id']) != ('蓝', 'a', 'P'):
        raise AssertionError('同色两笔必须按原出处辨清，终稿应为 a/P 的蓝')
