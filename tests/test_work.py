from tests.http_fixture import ProofCase, scenario


class WorkTests(ProofCase):
    def test_reveal(self):
        self.issue()
        first = self.paint('blue', '蓝')
        cover = self.paint('red', '红')
        erase = self.erase('erase')
        for receipt in (first, cover, erase):
            self.receive(receipt)
        expected = {'cell': [0, 0], 'color': '蓝',
                    'source': {'kind': 'paint', 'claim_id': 'C1', 'operation_id': 'blue', 'ordinal': 1}}
        bench = erase['visible'][0]
        museum = self.progress()['grid'][0]
        self.assertEqual(cover['visible'][0]['color'], '红')
        self.assertEqual(bench, expected)
        self.assertEqual(museum, expected)
        scenario('reveal', [first['operation'], cover['operation'], erase['operation']], expected, bench,
                 expected, museum, ['bench/painting.py', 'bench/erasing.py', 'intake/projection.py', 'intake/receive.py'],
                 '灰底之上依序叠蓝和红。擦一次只弹出红层，留下任次 1 的蓝笔。')

    def test_reveal_same_color(self):
        self.issue()
        first = self.paint('B1', '蓝')
        second = self.paint('B2', '蓝')
        erase = self.erase('E')
        self.assertEqual(second['visible'][0]['source']['operation_id'], 'B2')
        self.assertEqual(erase['visible'][0]['source']['operation_id'], 'B1')
        for receipt in (first, second, erase):
            self.receive(receipt)
        actual = self.progress()['grid'][0]
        self.assertEqual((actual['color'], actual['source']['operation_id']), ('蓝', 'B1'))

    def test_reveal_floor_and_blank(self):
        self.issue()
        receipt = self.erase('nothing', [[1, 0], [0, 0], [1, 0]])
        self.assertEqual(receipt['ordinal'], 1)
        self.assertEqual(receipt['operation']['cells'], [[0, 0], [1, 0]])
        original = {'kind': 'paper', 'art_id': 'A1', 'grid': [1, 1], 'paper': [13, 23]}
        self.assertEqual(receipt['visible'], [{'cell': [0, 0], 'color': '灰', 'source': original},
                                              {'cell': [1, 0], 'color': None, 'source': None}])
        self.receive(receipt)
        self.assertEqual(self.progress()['grid'][:2], receipt['visible'])
        self.assertEqual(self.erase('nothing', [[0, 0], [1, 0]]), receipt)

    def test_reveal_atomic_grid(self):
        self.issue()
        for operation, code in [({'kind': 'paint', 'color': '蓝', 'cells': [[0, 0], [2, 0]]}, 'unknown_cell'),
                                ({'kind': 'paint', 'color': '白', 'cells': [[0, 0], [1, 0]]}, 'unknown_color'),
                                ({'kind': 'erase', 'cells': []}, 'empty_cells')]:
            request = {'claim_id': 'C1', 'operation_id': 'available', 'operation': operation}
            self.response(self.service.post('/apply', request), 400, code)
        probe = self.erase('available', [[0, 0], [1, 0]])
        self.assertEqual(probe['ordinal'], 1)
        self.assertEqual([cell['color'] for cell in probe['visible']], ['灰', None])
        self.receive(probe)
        self.assertEqual(self.progress()['received_ordinals'], [1])

    def test_retry(self):
        self.issue()
        request = {'claim_id': 'C1', 'operation_id': 'lost',
                   'operation': {'kind': 'paint', 'cells': [[0, 0]], 'color': '蓝'}}
        self.assertEqual(self.service.post('/apply', request, discard=True), (200, None))
        self.service.restart()
        reply = self.post('/apply', request)
        self.assertEqual(reply['ordinal'], 1)
        self.assertEqual(reply['visible'][0]['color'], '蓝')
        changed = {**request, 'operation': {**request['operation'], 'color': '红'}}
        self.response(self.service.post('/apply', changed), 409, 'operation_conflict')
        erased = self.erase('probe')
        self.assertEqual(erased['ordinal'], 2)
        self.assertEqual(erased['visible'][0]['source']['kind'], 'paper')

    def test_retry_after_later_apply(self):
        self.issue()
        original = self.paint('first', '蓝', [[1, 0], [0, 0]])
        self.paint('second', '红')
        self.service.restart()
        self.assertEqual(self.paint('first', '蓝', [[0, 0], [1, 0], [1, 0]]), original)
        self.assertEqual(original['visible'][0]['color'], '蓝')
        current = self.erase('third')
        self.assertEqual(current['ordinal'], 3)
        self.assertEqual(current['visible'][0]['source']['operation_id'], 'first')
