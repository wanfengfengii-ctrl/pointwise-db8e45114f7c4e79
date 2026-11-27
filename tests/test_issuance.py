import copy

from tests.http_fixture import ProofCase, sample, scenario


class IssuanceTests(ProofCase):
    def test_mapping(self):
        proof = self.issue()['proof']
        expected = {'cell': [0, 0], 'grid': [1, 1], 'paper': [13, 23], 'base_color': '灰'}
        expected_visible = {'cell': [0, 0], 'color': '灰',
                            'source': {'kind': 'paper', 'art_id': 'A1', 'grid': [1, 1], 'paper': [13, 23]}}
        actual = proof['cells'][0]
        visible = self.progress()['grid'][0]
        self.assertEqual(proof['size'], [2, 2])
        self.assertEqual(actual, expected)
        self.assertEqual(visible, expected_visible)
        scenario('mapping', {'anchors': sample('source')['anchors'], 'window': proof['window'], 'cell': [0, 0]},
                 expected, actual, expected_visible, visible,
                 ['artwork/calibration.py', 'artwork/windows.py', 'edition/proof.py', 'intake/progress.py'],
                 '两轴斜率均为 3。局部原点加窗偏移得 (1,1)，纸点是 (10,20)+3×(1,1)。')

    def test_mapping_registration_checks(self):
        source = sample('source')
        invalid_endpoints = [
            {'grid': [0, 0], 'paper': [10, 20]},
            {'grid': [2, 1], 'paper': [15, 23]},
            {'grid': [2, 1], 'paper': [16, 24]},
            {'grid': [0, 1], 'paper': [11, 23]},
            {'grid': [2, 1], 'paper': [4, 17]},
        ]
        for endpoint in invalid_endpoints:
            with self.subTest(endpoint=endpoint):
                invalid = {**source, 'anchors': [source['anchors'][0], endpoint]}
                self.response(self.service.post('/register_art', invalid), 400, 'invalid_calibration')
        wrong_color = copy.deepcopy(source)
        wrong_color['rows'][0][0] = '白'
        self.response(self.service.post('/register_art', wrong_color), 400, 'unknown_color')
        ragged = copy.deepcopy(source)
        ragged['rows'][1].pop()
        self.response(self.service.post('/register_art', ragged), 400, 'invalid_grid')
        registered = self.post('/register_art', source)
        self.assertEqual(registered['calibration'], {'origin': [10, 20], 'pitch': 3})
        self.assertEqual(registered['size'], [4, 3])
        self.assertEqual(self.post('/register_art', source), registered)
        wrong_color['rows'][0][0] = '蓝'
        self.response(self.service.post('/register_art', wrong_color), 409, 'art_conflict')
        self.assertEqual(self.post('/register_art', source), registered)

    def test_mapping_explicit_blank(self):
        proof = self.issue()['proof']
        self.assertEqual(proof['cells'][1], {'cell': [1, 0], 'grid': [2, 1],
                                            'paper': [16, 23], 'base_color': None})
        self.assertEqual(self.progress()['grid'][1], {'cell': [1, 0], 'color': None, 'source': None})

    def test_outside(self):
        self.post('/register_art', sample('source'))
        request = sample('requests')['release']
        self.response(self.service.post('/release', {**request, 'window': [1, 1, 5, 3]}), 400, 'invalid_window')
        self.assertEqual(self.post('/release', request)['window'], [1, 1, 3, 3])
        self.response(self.service.post('/release', {**request, 'window': [0, 0, 2, 2]}), 409, 'edition_conflict')
        self.assertEqual(self.post('/release', request)['window'], [1, 1, 3, 3])

    def test_outside_empty_window(self):
        self.post('/register_art', sample('source'))
        request = sample('requests')['release']
        for bounds in ([1, 1, 1, 3], [1, 2, 3, 2], [1, 1, 3, True]):
            self.response(self.service.post('/release', {**request, 'window': bounds}), 400, 'invalid_window')
        self.assertEqual(self.post('/release', request)['size'], [2, 2])

    def test_outside_edge_equal(self):
        self.post('/register_art', sample('source'))
        request = sample('requests')['release']
        self.response(self.service.post('/release', {**request, 'window': [1, 1, 5, 3]}), 400, 'invalid_window')
        proof = self.post('/release', {**request, 'window': [1, 1, 4, 3]})
        self.assertEqual(proof['size'], [3, 2])
        self.assertEqual(proof['cells'][-1], {'cell': [2, 1], 'grid': [3, 2],
                                              'paper': [19, 26], 'base_color': '灰'})

    def test_frozen(self):
        old = self.issue()
        other = self.post('/release', {'edition_id': 'Q2', 'art_id': 'A1', 'window': [0, 0, 2, 2]})
        self.assertEqual(other['cells'][0]['grid'], [0, 0])
        self.assertEqual(self.post('/claim', sample('requests')['claim']), old)
        self.assertEqual(self.post('/release', sample('requests')['release']), old['proof'])

    def test_frozen_claim_binding(self):
        request = sample('requests')['claim']
        self.response(self.service.post('/claim', request), 404, 'unknown_edition')
        prior = self.issue()
        first = self.paint('before-reclaim', '蓝')
        self.response(self.service.post('/claim', {**request, 'bench_id': 'different'}), 409, 'claim_conflict')
        self.assertEqual(self.post('/claim', request), prior)
        self.assertEqual(self.paint('before-reclaim', '蓝'), first)
        self.assertEqual(self.paint('after-reclaim', '红')['ordinal'], 2)
