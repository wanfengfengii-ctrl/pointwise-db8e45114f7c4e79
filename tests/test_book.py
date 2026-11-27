from intake.http import initialize_database
from samples.demo import run_day
from tests.http_fixture import ProofCase, sample


class BookTests(ProofCase):
    def test_incomplete(self):
        self.issue()
        first = self.paint('one', '蓝')
        second = self.paint('two', '红')
        self.receive(first)
        declaration = self.close()
        request = {'book_id': 'book', 'claim_id': 'C1', 'declaration': declaration}
        missing = self.response(self.service.post('/seal', request), 409, 'incomplete')
        self.assertEqual(missing['missing_ordinals'], [2])
        self.response(self.service.get('/lookup', book_id='book'), 404, 'unknown_book')
        self.receive(second)
        book = self.post('/seal', request)
        self.assertEqual([receipt['ordinal'] for receipt in book['receipt_index']], [1, 2])
        self.assertEqual(book['pages']['grid'][0]['source']['operation_id'], 'two')

    def test_incomplete_declaration_progress(self):
        self.issue()
        self.receive(self.paint('one', '蓝'))
        self.paint('two', '红')
        third = self.erase('three')
        declaration = self.close()
        before = self.progress()
        self.assertIsNone(before['missing_ordinals'])
        self.assertIsNone(before['declared_last_ordinal'])
        request = {'book_id': 'book', 'claim_id': 'C1', 'declaration': declaration}
        self.response(self.service.post('/seal', request), 409, 'incomplete')
        self.service.restart()
        after = self.progress()
        self.assertEqual(after['declared_last_ordinal'], 3)
        self.assertEqual(after['missing_ordinals'], [2, 3])
        self.response(self.service.post('/receive', {'claim_id': 'C1', 'receipt': third}), 409, 'sequence_gap')
        self.receive(self.paint('two', '红'))
        self.assertEqual(self.progress()['missing_ordinals'], [3])
        self.receive(third)
        self.assertEqual(self.progress()['missing_ordinals'], [])
        self.assertEqual(self.post('/seal', request)['pages']['grid'][0]['color'], '蓝')

    def test_incomplete_foreign_declaration(self):
        self.issue()
        self.post('/claim', {'edition_id': 'Q1', 'claim_id': 'C2', 'bench_id': 'desk-2'})
        self.receive(self.paint('one', '蓝'))
        self.paint('one', '蓝', claim_id='C2')
        foreign = self.close('C2')
        correct = self.close()
        self.assertEqual(foreign['last_ordinal'], correct['last_ordinal'])
        request = {'book_id': 'book', 'claim_id': 'C1', 'declaration': foreign}
        self.response(self.service.post('/seal', request), 409, 'declaration_mismatch')
        self.response(self.service.post('/seal', {**request, 'declaration': {**correct, 'last_ordinal': True}}),
                      409, 'declaration_mismatch')
        self.assertIsNone(self.progress()['declared_last_ordinal'])
        self.response(self.service.get('/lookup', book_id='book'), 404, 'unknown_book')
        self.assertEqual(self.seal(correct)['declaration'], correct)

    def test_incomplete_no_operations(self):
        proof = self.issue()['proof']
        declaration = self.close()
        self.assertEqual(declaration['last_ordinal'], 0)
        book = self.seal(declaration)
        self.assertEqual(book['receipt_index'], [])
        self.assertEqual(book['pages']['proof'], proof)
        self.assertEqual([cell['color'] for cell in book['pages']['grid']], ['灰', None, '红', '蓝'])
        self.assertEqual(self.progress()['missing_ordinals'], [])

    def test_reopen(self):
        self.issue()
        self.receive(self.paint('trace', '蓝'))
        book = self.seal(self.close())
        self.service.restart()
        self.assertEqual(self.lookup(), book)
        self.assertEqual(book['pages']['grid'][0]['source']['operation_id'], 'trace')
        self.assertEqual(book['pages']['proof']['cells'][0]['paper'], [13, 23])
        request = {'claim_id': 'C1', 'operation_id': 'new',
                   'operation': {'kind': 'paint', 'cells': [[0, 0]], 'color': '红'}}
        self.response(self.service.post('/apply', request), 409, 'bench_closed')

    def test_reopen_close_retry(self):
        self.issue()
        receipt = self.paint('old', '蓝')
        declaration = self.close()
        self.service.restart()
        self.assertEqual(self.close(), declaration)
        self.response(self.service.post('/close', {'claim_id': 'C1', 'close_id': 'changed'}), 409, 'closeout_conflict')
        self.assertEqual(self.paint('old', '蓝'), receipt)
        self.assertEqual(self.post('/claim', sample('requests')['claim'])['claim_id'], 'C1')
        request = {'claim_id': 'C1', 'operation_id': 'new', 'operation': {'kind': 'erase', 'cells': [[0, 0]]}}
        self.response(self.service.post('/apply', request), 409, 'bench_closed')
        self.receive(receipt)
        self.assertEqual(self.seal(declaration)['receipt_index'], [receipt])

    def test_reopen_full_index(self):
        self.issue()
        receipts = [self.paint('blue', '蓝'), self.paint('covered', '红'),
                    self.erase('reveal'), self.erase('blank', [[1, 0]])]
        for receipt in receipts:
            self.receive(receipt)
        self.seal(self.close())
        self.service.restart()
        book = self.lookup()
        self.assertEqual(book['pages']['grid'][0]['source']['operation_id'], 'blue')
        self.assertEqual(book['pages']['grid'][1]['source'], None)
        self.assertEqual([(item['ordinal'], item['operation_id'], item['operation']['kind'])
                          for item in book['receipt_index']],
                         [(1, 'blue', 'paint'), (2, 'covered', 'paint'), (3, 'reveal', 'erase'), (4, 'blank', 'erase')])
        self.assertEqual(book['receipt_index'], receipts)

    def test_reopen_book_number(self):
        self.issue()
        declaration = self.close()
        book = self.seal(declaration)
        self.service.restart()
        self.assertEqual(self.seal(declaration), book)
        self.response(self.service.post('/seal', {'book_id': 'book', 'claim_id': 'different',
                                                  'declaration': declaration}), 409, 'book_conflict')
        self.assertEqual(self.lookup(), book)
        self.response(self.service.get('/lookup', book_id='missing'), 404, 'unknown_book')
        self.response(self.service.get('/progress', claim_id='missing'), 404, 'unknown_claim')

    def test_reopen_initialize_again(self):
        source = {**sample('source'), 'art_id': 'user-art'}
        source['rows'][0][0] = '蓝'
        registered = self.post('/register_art', source)
        release = {'edition_id': 'user-edition', 'art_id': 'user-art', 'window': [0, 0, 1, 1]}
        original = self.post('/release', release)
        self.post('/claim', {'claim_id': 'user-claim', 'edition_id': 'user-edition', 'bench_id': 'user-desk'})
        receipt = self.paint('user-ink', '红', claim_id='user-claim')
        accepted = self.receive(receipt, 'user-claim')
        sealed = self.seal(self.close('user-claim'), 'user-book', 'user-claim')
        initialize_database(self.service.database)
        initialize_database(self.service.database)
        first = run_day(self.service)
        self.service.restart()
        self.assertEqual(run_day(self.service), first)
        self.assertEqual(self.post('/register_art', source), registered)
        self.assertEqual(self.post('/release', release), original)
        self.assertEqual(original['cells'][0]['base_color'], '蓝')
        self.assertEqual(self.paint('user-ink', '红', claim_id='user-claim'), receipt)
        self.assertEqual(self.receive(receipt, 'user-claim'), accepted)
        self.assertEqual(self.lookup('user-book'), sealed)
