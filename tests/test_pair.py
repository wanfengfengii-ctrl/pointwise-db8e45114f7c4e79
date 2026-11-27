import copy

from tests.http_fixture import ProofCase, sample, scenario


class PairCase(ProofCase):
    def open_pair(self, pair_id='S1', edition_id='Q1', bench_ids=None):
        if bench_ids is None:
            bench_ids = ['a', 'b']
        return self.post('/pair/open', {'pair_id': pair_id, 'edition_id': edition_id,
                                        'bench_ids': bench_ids})

    def issue_pair(self, pair_id='S1'):
        self.post('/register_art', sample('source'))
        self.post('/release', sample('requests')['release'])
        return self.open_pair(pair_id)

    def apply(self, pair_id, bench_id, operation_id, operation):
        return self.post('/pair/apply', {'pair_id': pair_id, 'bench_id': bench_id,
                                         'operation_id': operation_id, 'operation': operation})

    def paint(self, pair_id, bench_id, operation_id, color, cells):
        return self.apply(pair_id, bench_id, operation_id,
                          {'kind': 'paint', 'color': color, 'cells': cells})

    def erase(self, pair_id, bench_id, operation_id, cells):
        return self.apply(pair_id, bench_id, operation_id, {'kind': 'erase', 'cells': cells})

    def observe(self, pair_id, bench_id, receipt):
        return self.post('/pair/observe', {'pair_id': pair_id, 'bench_id': bench_id,
                                           'receipt': receipt})

    def receive(self, pair_id, receipt):
        return self.post('/pair/receive', {'pair_id': pair_id, 'receipt': receipt})

    def progress(self, pair_id):
        return self.response(self.service.get('/pair/progress', pair_id=pair_id))

    def close(self, pair_id, bench_id, close_id):
        return self.post('/pair/close', {'pair_id': pair_id, 'bench_id': bench_id,
                                         'close_id': close_id})

    def seal(self, pair_id, book_id, declarations):
        return self.post('/pair/seal', {'pair_id': pair_id, 'book_id': book_id,
                                        'declarations': declarations})

    def lookup(self, book_id):
        return self.response(self.service.get('/pair/lookup', book_id=book_id))


class PairOpeningTests(PairCase):
    def test_open_shares_frozen_proof(self):
        opened = self.issue_pair()
        self.assertEqual(opened['pair_id'], 'S1')
        self.assertEqual(opened['bench_ids'], ['a', 'b'])
        self.assertEqual(opened['proof']['edition_id'], 'Q1')
        # Re-opening with the same parameters returns the same fixed proof.
        self.assertEqual(self.open_pair(), opened)

    def test_open_validation(self):
        self.post('/register_art', sample('source'))
        self.post('/release', sample('requests')['release'])
        self.response(self.service.post('/pair/open', {'pair_id': 'S1', 'edition_id': 'Q1',
                                                       'bench_ids': ['a']}), 400, 'invalid_benches')
        self.response(self.service.post('/pair/open', {'pair_id': 'S1', 'edition_id': 'Q1',
                                                       'bench_ids': ['a', 'a']}), 400, 'invalid_benches')
        self.response(self.service.post('/pair/open', {'pair_id': 'S1', 'edition_id': 'missing',
                                                       'bench_ids': ['a', 'b']}), 404, 'unknown_edition')
        self.issue_pair()
        self.response(self.service.post('/pair/open', {'pair_id': 'S1', 'edition_id': 'Q1',
                                                       'bench_ids': ['a', 'c']}), 409, 'pair_conflict')

    def test_apply_rejects_unknown_pair_and_bench(self):
        self.issue_pair()
        request = {'pair_id': 'nope', 'bench_id': 'a', 'operation_id': 'x',
                   'operation': {'kind': 'erase', 'cells': [[0, 0]]}}
        self.response(self.service.post('/pair/apply', request), 404, 'unknown_pair')
        request['pair_id'] = 'S1'
        request['bench_id'] = 'c'
        self.response(self.service.post('/pair/apply', request), 409, 'bench_not_in_pair')

    def test_apply_validates_cells_and_color(self):
        self.issue_pair()
        bad_cell = {'pair_id': 'S1', 'bench_id': 'a', 'operation_id': 'x',
                    'operation': {'kind': 'paint', 'color': '蓝', 'cells': [[9, 9]]}}
        self.response(self.service.post('/pair/apply', bad_cell), 400, 'unknown_cell')
        bad_color = {'pair_id': 'S1', 'bench_id': 'a', 'operation_id': 'x',
                     'operation': {'kind': 'paint', 'color': '白', 'cells': [[0, 0]]}}
        self.response(self.service.post('/pair/apply', bad_color), 400, 'unknown_color')


class PairPracticeTests(PairCase):
    def test_rank_growth_and_independent_ordinals(self):
        self.issue_pair()
        a1 = self.paint('S1', 'a', 'a1', '蓝', [[0, 0]])
        b1 = self.paint('S1', 'b', 'b1', '红', [[0, 0]])
        a2 = self.paint('S1', 'a', 'a2', '蓝', [[0, 0]])
        self.assertEqual([(r['ordinal'], r['rank']) for r in (a1, b1, a2)],
                         [(1, 1), (1, 1), (2, 2)])
        self.observe('S1', 'a', b1)
        a3 = self.paint('S1', 'a', 'a3', '红', [[0, 0]])
        self.assertEqual((a3['ordinal'], a3['rank']), (3, 3))
        self.assertEqual({(item['bench_id'], item['ordinal']) for item in a3['basis']},
                         {('a', 1), ('a', 2), ('b', 1)})

    def test_layers_stack_by_rank_then_bench_id(self):
        self.issue_pair()
        a1 = self.paint('S1', 'a', 'a1', '蓝', [[0, 0]])
        self.observe('S1', 'b', a1)
        b1 = self.paint('S1', 'b', 'b1', '红', [[0, 0]])
        self.assertEqual(b1['rank'], 2)
        self.observe('S1', 'a', b1)
        # Same rank on two benches: string order ('a' before 'b') decides stacking.
        a2 = self.paint('S1', 'a', 'a2', '蓝', [[1, 0]])
        b2 = self.paint('S1', 'b', 'b2', '红', [[1, 0]])
        self.assertEqual((a2['rank'], b2['rank']), (3, 3))
        self.observe('S1', 'a', b2)
        grid = {tuple(entry['cell']): entry for entry in self.progress('S1')['grid']}
        # Nothing received yet, so the museum grid still shows the paper base.
        self.assertEqual(grid[(0, 0)]['source']['kind'], 'paper')
        self.assertEqual(grid[(0, 0)]['color'], '灰')
        self.assertIsNone(grid[(1, 0)]['source'])
        for receipt in (a1, b1, a2, b2):
            self.receive('S1', receipt)
        grid = {tuple(entry['cell']): entry for entry in self.progress('S1')['grid']}
        self.assertEqual(grid[(0, 0)]['source']['operation_id'], 'b1')
        self.assertEqual(grid[(1, 0)]['source']['operation_id'], 'b2')

    def test_observe_validation(self):
        self.issue_pair()
        a1 = self.paint('S1', 'a', 'a1', '蓝', [[0, 0]])
        # A bench cannot observe its own receipt.
        self.response(self.service.post('/pair/observe', {'pair_id': 'S1', 'bench_id': 'a',
                                                          'receipt': a1}), 409, 'receipt_mismatch')
        # A receipt from another pair cannot be observed here.
        self.open_pair('S2')
        foreign = self.paint('S2', 'a', 'a1', '蓝', [[0, 0]])
        self.response(self.service.post('/pair/observe', {'pair_id': 'S1', 'bench_id': 'b',
                                                          'receipt': foreign}), 409, 'receipt_mismatch')
        # Tampered documents are refused.
        tampered = copy.deepcopy(a1)
        tampered['rank'] = 99
        self.response(self.service.post('/pair/observe', {'pair_id': 'S1', 'bench_id': 'b',
                                                          'receipt': tampered}), 409, 'receipt_mismatch')
        # The genuine receipt still goes through and repeated observes keep the view.
        first = self.observe('S1', 'b', a1)
        second = self.observe('S1', 'b', a1)
        self.assertEqual(first, second)

    def test_retry_same_operation_returns_fixed_receipt(self):
        self.issue_pair()
        request = {'pair_id': 'S1', 'bench_id': 'a', 'operation_id': 'lost',
                   'operation': {'kind': 'paint', 'color': '蓝', 'cells': [[0, 0], [1, 0]]}}
        self.assertEqual(self.service.post('/pair/apply', request, discard=True), (200, None))
        self.service.restart()
        receipt = self.response(self.service.post('/pair/apply', request))
        self.assertEqual((receipt['ordinal'], receipt['rank']), (1, 1))
        changed = {**request, 'operation': {**request['operation'], 'color': '红'}}
        self.response(self.service.post('/pair/apply', changed), 409, 'operation_conflict')
        reordered = {**request,
                     'operation': {**request['operation'], 'cells': [[1, 0], [0, 0]]}}
        self.assertEqual(self.response(self.service.post('/pair/apply', reordered)), receipt)

    def test_closeout_freezes_bench_but_keeps_reclaims(self):
        self.issue_pair()
        receipt = self.erase('S1', 'a', 'E', [[0, 0]])
        declaration = self.close('S1', 'a', 'ZA')
        self.assertEqual(declaration['last_ordinal'], 1)
        self.response(self.service.post('/pair/apply',
                                        {'pair_id': 'S1', 'bench_id': 'a', 'operation_id': 'new',
                                         'operation': {'kind': 'erase', 'cells': [[0, 0]]}}),
                      409, 'pair_closed')
        self.assertEqual(self.erase('S1', 'a', 'E', [[0, 0]]), receipt)
        self.response(self.service.post('/pair/close',
                                        {'pair_id': 'S1', 'bench_id': 'a', 'close_id': 'other'}),
                      409, 'closeout_conflict')
        self.assertEqual(self.close('S1', 'a', 'ZA'), declaration)


class BlueLateTests(PairCase):
    def _setup(self):
        self.issue_pair()
        blue = self.paint('S1', 'a', 'B', '蓝', [[0, 0], [1, 0]])
        red = self.paint('S1', 'b', 'R', '红', [[0, 0], [1, 0]])
        erase = self.erase('S1', 'a', 'E', [[0, 0], [1, 0]])
        return blue, red, erase

    def test_erase_fixes_targets_and_keeps_base(self):
        blue, red, erase = self._setup()
        self.assertEqual(erase['targets'], [
            {'cell': [0, 0], 'target': {'bench_id': 'a', 'operation_id': 'B'}},
            {'cell': [1, 0], 'target': {'bench_id': 'a', 'operation_id': 'B'}},
        ])
        self.assertEqual([entry['color'] for entry in erase['visible']], ['灰', None])
        self.assertEqual(erase['visible'][0]['source']['kind'], 'paper')
        self.assertIsNone(erase['visible'][1]['source'])
        # Observing the red brush afterwards cannot rewrite the fixed erase.
        self.observe('S1', 'a', red)
        self.assertEqual(self.erase('S1', 'a', 'E', [[0, 0], [1, 0]]), erase)
        self.response(self.service.post('/pair/apply',
                                        {'pair_id': 'S1', 'bench_id': 'a', 'operation_id': 'E',
                                         'operation': {'kind': 'erase', 'cells': [[0, 0]]}}),
                      409, 'operation_conflict')

    def test_full_blue_late_scenario(self):
        blue, red, erase = self._setup()
        # The bench may lose the reply and reclaim it after a restart.
        self.service.restart()
        reclaimed = self.erase('S1', 'a', 'E', [[0, 0], [1, 0]])
        self.assertEqual(reclaimed, erase)
        self.observe('S1', 'a', red)
        self.assertEqual(self.erase('S1', 'a', 'E', [[0, 0], [1, 0]]), erase)
        # b observes the erase but its own red brush stays visible, then erases [1,0].
        view = self.observe('S1', 'b', erase)
        self.assertEqual(view[1]['source']['operation_id'], 'R')
        follow = self.erase('S1', 'b', 'F', [[1, 0]])
        self.assertEqual(follow['targets'],
                         [{'cell': [1, 0], 'target': {'bench_id': 'b', 'operation_id': 'R'}}])
        self.assertIsNone(follow['visible'][0]['source'])
        # Museum takes the erase and the red brush first, out of order versus the benches.
        self.assertEqual(self.receive('S1', erase)['status'], 'pending')
        self.assertEqual(self.receive('S1', red)['status'], 'verified')
        self.assertEqual(self.receive('S1', follow)['status'], 'pending')
        progress = self.progress('S1')
        self.assertEqual([(row['bench_id'], row['ordinal'], row['status']) for row in progress['receipts']],
                         [('a', 2, 'pending'), ('b', 1, 'verified'), ('b', 2, 'pending')])
        self.assertEqual([entry['source']['operation_id'] for entry in progress['grid'][:2]], ['R', 'R'])
        declarations = [self.close('S1', 'a', 'ZA'), self.close('S1', 'b', 'ZB')]
        missing = self.response(self.service.post('/pair/seal',
                                                  {'pair_id': 'S1', 'book_id': 'K1',
                                                   'declarations': declarations}), 409, 'incomplete')
        self.assertEqual(missing['missing_ordinals'], {'a': [1], 'b': []})
        # The late blue brush arrives and the pending receipts verify automatically.
        self.assertEqual(self.receive('S1', blue)['status'], 'verified')
        progress = self.progress('S1')
        self.assertTrue(all(row['status'] == 'verified' for row in progress['receipts']))
        cells = {tuple(entry['cell']): entry for entry in progress['grid']}
        self.assertEqual((cells[(0, 0)]['color'], cells[(0, 0)]['source']['operation_id']), ('红', 'R'))
        self.assertIsNone(cells[(1, 0)]['color'])
        # Re-delivery never revives the erased brush.
        self.assertEqual(self.receive('S1', blue)['status'], 'verified')
        self.assertEqual(self.progress('S1')['grid'], progress['grid'])
        book = self.seal('S1', 'K1', list(reversed(declarations)))
        self.assertEqual(book['pages']['grid'], progress['grid'])
        index = {(row['bench_id'], row['operation_id']): row for row in book['receipt_index']}
        self.assertEqual([(row['rank'], row['bench_id'], row['operation_id'])
                          for row in book['receipt_index']],
                         [(1, 'a', 'B'), (1, 'b', 'R'), (2, 'a', 'E'), (3, 'b', 'F')])
        self.assertEqual(index[('a', 'E')]['targets'], erase['targets'])
        self.assertEqual(index[('b', 'F')]['targets'], follow['targets'])
        # Reopening the service returns the same fixed book.
        self.service.restart()
        self.assertEqual(self.lookup('K1'), book)
        self.response(self.service.get('/pair/lookup', book_id='missing'), 404, 'unknown_book')
        scenario('blue_late', {'held_back': 'a/B', 'received_first': ['a/E', 'b/R', 'b/F']},
                 {'cell_0_0': '红/b/R', 'cell_1_0': None},
                 {'cell_0_0': [cells[(0, 0)]['color'], cells[(0, 0)]['source']['operation_id']],
                  'cell_1_0': cells[(1, 0)]['color']},
                 book['pages']['grid'], book['pages']['grid'],
                 ['pair/session.py', 'pair/intake.py', 'pair/model.py', 'pair/book.py'],
                 '蓝笔迟交期间两笔擦色待核；蓝笔实收后按原目标只去蓝层与红层，红笔在灰底格保留。')

    def test_conflicting_document_does_not_occupy_slot(self):
        blue, red, erase = self._setup()
        forged = copy.deepcopy(erase)
        forged['visible'][0]['color'] = '红'
        self.response(self.service.post('/pair/receive', {'pair_id': 'S1', 'receipt': forged}),
                      409, 'receipt_mismatch')
        self.assertEqual(self.progress('S1')['receipts'], [])
        # The genuine erase can still be filed, and later verifies once blue arrives.
        self.assertEqual(self.receive('S1', erase)['status'], 'pending')
        self.receive('S1', red)
        self.assertEqual(self.receive('S1', blue)['status'], 'verified')
        self.assertEqual(self.progress('S1')['grid'][0]['source']['operation_id'], 'R')


class SameColorTests(PairCase):
    def test_same_color_same_id_distinguished_by_origin(self):
        self.issue_pair('S2')
        first = self.paint('S2', 'a', 'P', '蓝', [[0, 0]])
        self.observe('S2', 'b', first)
        second = self.paint('S2', 'b', 'P', '蓝', [[0, 0]])
        self.assertEqual((second['rank'], second['ordinal']), (2, 1))
        self.observe('S2', 'a', second)
        erase = self.erase('S2', 'a', 'E', [[0, 0]])
        self.assertEqual(erase['targets'],
                         [{'cell': [0, 0], 'target': {'bench_id': 'b', 'operation_id': 'P'}}])
        self.assertEqual((erase['visible'][0]['color'],
                          erase['visible'][0]['source']['operation_id']), ('蓝', 'P'))
        self.assertEqual(erase['visible'][0]['source']['bench_id'], 'a')
        self.receive('S2', first)
        self.assertEqual(self.receive('S2', erase)['status'], 'pending')
        # A copied erase with a rewritten target is refused without touching the draft.
        forged = copy.deepcopy(erase)
        forged['targets'][0]['target'] = {'bench_id': 'a', 'operation_id': 'P'}
        before = self.progress('S2')
        self.response(self.service.post('/pair/receive', {'pair_id': 'S2', 'receipt': forged}),
                      409, 'receipt_mismatch')
        self.assertEqual(self.progress('S2'), before)
        # The second blue brush arriving verifies the erase; blue remains, sourced from a/P.
        self.assertEqual(self.receive('S2', second)['status'], 'verified')
        cell = self.progress('S2')['grid'][0]
        self.assertEqual((cell['color'], cell['source']['bench_id'], cell['source']['operation_id']),
                         ('蓝', 'a', 'P'))
        scenario('same_color', {'brushes': ['a/P', 'b/P'], 'erase_target': 'b/P'},
                 {'color': '蓝', 'source': 'a/P'},
                 {'color': cell['color'], 'source': [cell['source']['bench_id'],
                                                      cell['source']['operation_id']]},
                 cell, cell, ['pair/model.py', 'pair/session.py', 'pair/intake.py'],
                 '同色同号两笔按校样、台号和原单号分层，擦色只移除 b/P，露出的蓝仍来自 a/P。')

    def test_observed_erase_chain_verifies_in_order(self):
        self.issue_pair('S2')
        first = self.paint('S2', 'a', 'P', '蓝', [[0, 0]])
        second = self.paint('S2', 'b', 'P', '蓝', [[0, 0]])
        k_erase = self.erase('S2', 'b', 'K', [[0, 0]])
        self.assertEqual(k_erase['targets'][0]['target'], {'bench_id': 'b', 'operation_id': 'P'})
        self.observe('S2', 'a', k_erase)
        erase = self.erase('S2', 'a', 'E', [[0, 0]])
        self.assertEqual(erase['targets'][0]['target'], {'bench_id': 'a', 'operation_id': 'P'})
        self.assertEqual(erase['visible'][0]['source']['kind'], 'paper')
        # With only a/P and the a-side erase in hand, verification must wait.
        self.receive('S2', first)
        self.assertEqual(self.receive('S2', erase)['status'], 'pending')
        self.receive('S2', k_erase)
        self.assertEqual(self.progress('S2')['receipts'][-1]['status'], 'pending')
        # The missing b/P completes the whole chain automatically.
        self.assertEqual(self.receive('S2', second)['status'], 'verified')
        statuses = {(row['bench_id'], row['ordinal']): row['status']
                    for row in self.progress('S2')['receipts']}
        self.assertTrue(all(status == 'verified' for status in statuses.values()))
        cell = self.progress('S2')['grid'][0]
        self.assertEqual((cell['color'], cell['source']['kind']), ('灰', 'paper'))


class PairSealTests(PairCase):
    def test_seal_requires_both_complete_and_verified(self):
        self.issue_pair()
        first = self.paint('S1', 'a', 'a1', '蓝', [[0, 0]])
        second = self.paint('S1', 'b', 'b1', '红', [[0, 0]])
        self.observe('S1', 'a', second)
        third = self.erase('S1', 'a', 'a2', [[0, 0]])
        declarations = [self.close('S1', 'a', 'ZA'), self.close('S1', 'b', 'ZB')]
        # Bench a is missing ordinal 2; bench b has its only receipt still outstanding.
        self.receive('S1', first)
        missing = self.response(self.service.post('/pair/seal',
                                                  {'pair_id': 'S1', 'book_id': 'K1',
                                                   'declarations': declarations}), 409, 'incomplete')
        self.assertEqual(missing['missing_ordinals'], {'a': [2], 'b': [1]})
        # The book number stays available after the failed attempt.
        self.response(self.service.get('/pair/lookup', book_id='K1'), 404, 'unknown_book')
        self.receive('S1', third)
        self.receive('S1', second)
        book = self.seal('S1', 'K1', declarations)
        self.assertEqual(book['book_id'], 'K1')
        self.assertEqual([declaration['close_id'] for declaration in book['declarations']],
                         ['ZA', 'ZB'])
        # Same parameters return the same fixed book; rebinding the number is refused.
        self.assertEqual(self.seal('S1', 'K1', declarations), book)
        self.response(self.service.post('/pair/seal',
                                        {'pair_id': 'S1', 'book_id': 'K1',
                                         'declarations': [declarations[0],
                                                          {**declarations[1], 'close_id': 'ZZ'}]}),
                      409, 'closeout_conflict')

    def test_seal_rejects_wrong_declaration_shape(self):
        self.issue_pair()
        declarations = [self.close('S1', 'a', 'ZA'), self.close('S1', 'b', 'ZB')]
        self.response(self.service.post('/pair/seal',
                                        {'pair_id': 'S1', 'book_id': 'K1',
                                         'declarations': declarations[0]}), 409, 'declaration_mismatch')
        wrong_pair = [{**declaration, 'pair_id': 'other'} for declaration in declarations]
        self.response(self.service.post('/pair/seal',
                                        {'pair_id': 'S1', 'book_id': 'K1',
                                         'declarations': wrong_pair}), 409, 'declaration_mismatch')

    def test_receive_rejects_foreign_pair_documents(self):
        self.issue_pair('S1')
        self.issue_pair('S2')
        receipt = self.paint('S1', 'a', 'a1', '蓝', [[0, 0]])
        self.response(self.service.post('/pair/receive', {'pair_id': 'S2', 'receipt': receipt}),
                      409, 'receipt_mismatch')
        self.assertEqual(self.progress('S2')['receipts'], [])
        self.assertEqual(self.receive('S1', receipt)['status'], 'verified')

    def test_parallel_erases_sharing_one_target_remove_layer_once(self):
        self.issue_pair()
        paint = self.paint('S1', 'a', 'P', '蓝', [[0, 0]])
        # a erases its own brush without having observed anything.
        erase_a = self.erase('S1', 'a', 'Ea', [[0, 0]])
        self.assertEqual(erase_a['targets'][0]['target'],
                         {'bench_id': 'a', 'operation_id': 'P'})
        self.assertEqual(erase_a['visible'][0]['source']['kind'], 'paper')
        # b observes the paint and independently erases the same original brush.
        self.observe('S1', 'b', paint)
        erase_b = self.erase('S1', 'b', 'Eb', [[0, 0]])
        self.assertEqual(erase_b['targets'][0]['target'],
                         {'bench_id': 'a', 'operation_id': 'P'})
        self.assertEqual(erase_b['visible'][0]['source']['kind'], 'paper')
        for receipt in (paint, erase_a, erase_b):
            self.assertEqual(self.receive('S1', receipt)['status'], 'verified')
        cell = self.progress('S1')['grid'][0]
        self.assertEqual((cell['color'], cell['source']['kind']), ('灰', 'paper'))

    def test_observe_carries_transitive_basis_and_keeps_older_views(self):
        self.issue_pair('S2')
        first = self.paint('S2', 'a', 'P', '蓝', [[0, 0]])
        self.observe('S2', 'b', first)
        second = self.paint('S2', 'b', 'Q', '红', [[0, 0]])
        # a observes b/Q, whose basis already contains a/P transitively.
        self.observe('S2', 'a', second)
        later = self.paint('S2', 'a', 'R', '蓝', [[0, 0]])
        self.assertEqual({(item['bench_id'], item['ordinal']) for item in later['basis']},
                         {('a', 1), ('b', 1)})
        # Re-observing the older cross-bench receipt afterwards changes nothing.
        view = self.observe('S2', 'a', second)
        again = self.observe('S2', 'a', second)
        self.assertEqual(view, again)
        self.assertEqual({(item['bench_id'], item['ordinal']) for item in
                          self.paint('S2', 'a', 'S', '红', [[0, 0]])['basis']},
                         {('a', 1), ('a', 2), ('b', 1)})

    def test_book_number_cannot_rebind_another_pair(self):
        self.issue_pair('S1')
        self.issue_pair('S2')
        p1 = self.paint('S1', 'a', 'a1', '蓝', [[0, 0]])
        p2 = self.paint('S2', 'a', 'a1', '红', [[0, 0]])
        self.receive('S1', p1)
        self.receive('S2', p2)
        d1 = [self.close('S1', 'a', 'CA'), self.close('S1', 'b', 'CB')]
        d2 = [self.close('S2', 'a', 'CA'), self.close('S2', 'b', 'CB')]
        book = self.seal('S1', 'K1', d1)
        self.response(self.service.post('/pair/seal',
                                        {'pair_id': 'S2', 'book_id': 'K1',
                                         'declarations': d2}), 409, 'book_conflict')
        self.assertEqual(self.lookup('K1'), book)

    def test_unknown_pair_routes(self):
        self.response(self.service.get('/pair/progress?pair_id=missing'), 404, 'unknown_pair')
        self.response(self.service.post('/pair/close',
                                        {'pair_id': 'missing', 'bench_id': 'a',
                                         'close_id': 'Z'}), 404, 'unknown_pair')
