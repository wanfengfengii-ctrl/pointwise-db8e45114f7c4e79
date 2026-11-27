"""Sealing and reopening the fixed dual-bench book."""
from dataclasses import dataclass

from edition.proof import decode_proof
from pair import model
from pair.closeout import pair_close
from pair.storage import (all_fixed_receipts, find_book, get_pair,
                          intake_rows, save_book, verified_receipts)
from proof_contract import Problem, canonical, identifier


@dataclass(frozen=True)
class IncompletePairSeal:
    missing_ordinals: dict


def _declaration(conn, pair_id, pair, bench_id, offered):
    if not isinstance(offered, dict):
        raise Problem(409, 'declaration_mismatch')
    close_id = offered.get('close_id')
    if not isinstance(close_id, str):
        raise Problem(409, 'declaration_mismatch')
    declaration = pair_close(conn, pair_id, bench_id, close_id)
    if canonical(offered) != canonical(declaration):
        raise Problem(409, 'declaration_mismatch')
    return declaration


def pair_seal(conn, pair_id, book_id, declarations):
    pair_id = identifier(pair_id, 'pair_id')
    book_id = identifier(book_id, 'book_id')
    pair = get_pair(conn, pair_id)
    if pair is None:
        raise Problem(404, 'unknown_pair')
    if not isinstance(declarations, list) or len(declarations) != 2:
        raise Problem(409, 'declaration_mismatch')
    benches = set()
    fixed_declarations = {}
    for offered in declarations:
        if not isinstance(offered, dict) or offered.get('pair_id') != pair_id:
            raise Problem(409, 'declaration_mismatch')
        bench_id = offered.get('bench_id')
        if bench_id not in pair['bench_ids'] or bench_id in benches:
            raise Problem(409, 'declaration_mismatch')
        benches.add(bench_id)
        fixed_declarations[bench_id] = _declaration(conn, pair_id, pair, bench_id, offered)
    request = canonical({'pair_id': pair_id, 'declarations': declarations})
    previous = find_book(conn, book_id)
    if previous is not None:
        if previous['request'] != request:
            raise Problem(409, 'book_conflict')
        return previous['contents']
    rows = intake_rows(conn, pair_id)
    received = {(row['bench_id'], row['ordinal']): row['status'] for row in rows}
    missing = {}
    for bench_id in pair['bench_ids']:
        last = fixed_declarations[bench_id]['last_ordinal']
        missing[bench_id] = [ordinal for ordinal in range(1, last + 1)
                             if (bench_id, ordinal) not in received]
    if any(missing.values()):
        return IncompletePairSeal(missing)
    if any(status == 'pending' for status in received.values()):
        # All ordinals are in hand, but some still await their evidence.
        return IncompletePairSeal({bench_id: [] for bench_id in pair['bench_ids']})
    proof = decode_proof(pair['proof'])
    stacks = model.reconstruct(proof, verified_receipts(conn, pair_id))
    receipts = sorted(all_fixed_receipts(conn, pair_id),
                      key=lambda receipt: (receipt['rank'], receipt['bench_id'],
                                           receipt['ordinal'], receipt['operation_id']))
    book = {
        'pair_id': pair_id,
        'book_id': book_id,
        'edition_id': pair['edition_id'],
        'declarations': [fixed_declarations[bench_id] for bench_id in pair['bench_ids']],
        'pages': {'proof': pair['proof'], 'grid': model.visible_grid(proof, stacks)},
        'receipt_index': receipts,
    }
    save_book(conn, book_id, pair_id, request, canonical(book))
    return book


def pair_lookup(conn, book_id):
    book_id = identifier(book_id, 'book_id')
    book = find_book(conn, book_id)
    if book is None:
        raise Problem(404, 'unknown_book')
    return book['contents']
