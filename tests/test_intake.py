import copy

from tests.http_fixture import ProofCase


class IntakeTests(ProofCase):
    def _other_claim(self, edition_id):
        if edition_id != 'Q1':
            self.post('/release', {'edition_id': edition_id, 'art_id': 'A1', 'window': [1, 1, 3, 3]})
        self.post('/claim', {'claim_id': 'C2', 'edition_id': edition_id, 'bench_id': 'desk-2'})
        return self.paint('first', '蓝', claim_id='C2')

    def test_mismatch(self):
        self.issue()
        foreign = self._other_claim('Q2')
        valid = self.paint('first', '蓝')
        self.assertEqual(foreign['visible'][0]['color'], valid['visible'][0]['color'])
        bad = {'claim_id': 'C1', 'receipt': foreign}
        self.response(self.service.post('/receive', bad), 409, 'receipt_mismatch')
        self.assertEqual(self.progress()['received_ordinals'], [])
        self.assertEqual(self.receive(valid)['accepted_through'], 1)

    def test_mismatch_same_edition_claim(self):
        self.issue()
        foreign = self._other_claim('Q1')
        target = self.paint('first', '蓝')
        self.response(self.service.post('/receive', {'claim_id': 'C1', 'receipt': foreign}),
                      409, 'receipt_mismatch')
        self.assertEqual(self.progress()['grid'][0]['color'], '灰')
        self.receive(target)
        self.assertEqual(self.progress()['grid'][0]['source']['claim_id'], 'C1')
        self.assertEqual(self.progress('C2')['accepted_through'], 0)

    def test_mismatch_sequence_gap(self):
        self.issue()
        foreign = self._other_claim('Q2')
        first = self.paint('one', '蓝')
        second = self.paint('two', '红')
        self.response(self.service.post('/receive', {'claim_id': 'C1', 'receipt': foreign}),
                      409, 'receipt_mismatch')
        rejected = self.response(self.service.post('/receive', {'claim_id': 'C1', 'receipt': second}),
                                 409, 'sequence_gap')
        self.assertEqual(rejected['expected_ordinal'], 1)
        progress = self.progress()
        self.assertEqual(progress['accepted_through'], 0)
        self.assertEqual(progress['grid'][0]['color'], '灰')
        self.receive(first)
        self.receive(second)
        self.assertEqual(self.progress()['received_ordinals'], [1, 2])
        self.assertEqual(self.progress()['grid'][0]['color'], '红')

    def test_retry_received_replay(self):
        self.issue()
        first = self.paint('first', '蓝')
        second = self.paint('cover', '红')
        acceptance = self.receive(first)
        self.receive(second)
        self.service.restart()
        altered = copy.deepcopy(first)
        altered['visible'][0]['color'] = '红'
        self.response(self.service.post('/receive', {'claim_id': 'C1', 'receipt': altered}),
                      409, 'receipt_mismatch')
        self.assertEqual(self.receive(first), acceptance)
        self.assertEqual(acceptance['accepted_through'], 1)
        report = self.progress()
        self.assertEqual(report['received_ordinals'], [1, 2])
        self.assertEqual(report['grid'][0]['source']['operation_id'], 'cover')
