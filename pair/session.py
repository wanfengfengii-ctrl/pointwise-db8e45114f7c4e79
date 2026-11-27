"""Bench-side practice and cross-bench observation for pair proofs."""
from bench.receipts import normalize_operation
from edition.proof import decode_proof
from pair import model
from pair.storage import (bench_last_ordinal, get_pair, load_receipt, load_receipt_at,
                          save_seen, store_receipt)
from proof_contract import Problem, canonical, identifier


def _require_pair(conn, pair_id):
    pair_id = identifier(pair_id, 'pair_id')
    pair = get_pair(conn, pair_id)
    if pair is None:
        raise Problem(404, 'unknown_pair')
    return pair_id, pair


def _load_seen(conn, pair_id, pair, bench_id):
    receipts = []
    for seen_bench, ordinal in pair['seen'][bench_id]:
        receipts.append(load_receipt_at(conn, pair_id, seen_bench, ordinal))
    return receipts


def pair_apply(conn, pair_id, bench_id, operation_id, operation):
    pair_id = identifier(pair_id, 'pair_id')
    bench_id = identifier(bench_id, 'bench_id')
    operation_id = identifier(operation_id, 'operation_id')
    pair = get_pair(conn, pair_id)
    if pair is None:
        raise Problem(404, 'unknown_pair')
    if bench_id not in pair['bench_ids']:
        raise Problem(409, 'bench_not_in_pair')
    prior = load_receipt(conn, pair_id, bench_id, operation_id)
    try:
        normalized = normalize_operation(operation)
    except Problem as error:
        if prior is not None:
            raise Problem(409, 'operation_conflict') from error
        raise
    if prior is not None:
        if canonical(prior['operation']) != canonical(normalized):
            raise Problem(409, 'operation_conflict')
        return prior
    from pair.closeout import get_closeout
    if get_closeout(conn, pair_id, bench_id) is not None:
        raise Problem(409, 'pair_closed')
    proof = decode_proof(pair['proof'])
    cells = [tuple(cell) for cell in normalized['cells']]
    valid_cells = {cell.cell for cell in proof.cells}
    for cell in cells:
        if cell not in valid_cells:
            raise Problem(400, 'unknown_cell', cell=list(cell))
    if normalized['kind'] == 'paint' and normalized['color'] not in proof.palette:
        raise Problem(400, 'unknown_color', color=normalized['color'])
    seen_receipts = _load_seen(conn, pair_id, pair, bench_id)
    ordinal = bench_last_ordinal(conn, pair_id, bench_id) + 1
    rank = model.next_rank(seen_receipts)
    stacks = model.reconstruct(proof, seen_receipts)
    source = {'kind': 'paint', 'pair_id': pair_id, 'bench_id': bench_id,
              'operation_id': operation_id, 'ordinal': ordinal}
    if normalized['kind'] == 'paint':
        visible = model.simulate_paint(stacks, cells, normalized['color'], source)
        receipt = {'pair_id': pair_id, 'edition_id': pair['edition_id'], 'bench_id': bench_id,
                   'operation_id': operation_id, 'ordinal': ordinal, 'rank': rank,
                   'operation': normalized, 'visible': visible,
                   'basis': model_visible_basis(seen_receipts)}
    else:
        visible, targets = model.simulate_erase(stacks, cells)
        receipt = {'pair_id': pair_id, 'edition_id': pair['edition_id'], 'bench_id': bench_id,
                   'operation_id': operation_id, 'ordinal': ordinal, 'rank': rank,
                   'operation': normalized, 'visible': visible, 'targets': targets,
                   'basis': model_visible_basis(seen_receipts)}
    store_receipt(conn, receipt)
    pair['seen'][bench_id].add((bench_id, ordinal))
    save_seen(conn, pair_id, pair['seen'])
    return receipt


def model_visible_basis(seen_receipts):
    return sorted(
        ({'pair_id': receipt['pair_id'], 'bench_id': receipt['bench_id'],
          'operation_id': receipt['operation_id'], 'ordinal': receipt['ordinal']}
         for receipt in seen_receipts),
        key=lambda item: (item['bench_id'], item['ordinal']))


def pair_observe(conn, pair_id, bench_id, receipt):
    pair_id, pair = _require_pair(conn, pair_id)
    bench_id = identifier(bench_id, 'bench_id')
    if bench_id not in pair['bench_ids']:
        raise Problem(409, 'bench_not_in_pair')
    if not isinstance(receipt, dict) or receipt.get('pair_id') != pair_id:
        raise Problem(409, 'receipt_mismatch')
    other = receipt.get('bench_id')
    operation_id = receipt.get('operation_id')
    if other not in pair['bench_ids'] or other == bench_id:
        raise Problem(409, 'receipt_mismatch')
    fixed = load_receipt(conn, pair_id, other, operation_id) if isinstance(operation_id, str) else None
    if fixed is None or canonical(fixed) != canonical(receipt):
        raise Problem(409, 'receipt_mismatch')
    proof = decode_proof(pair['proof'])
    # Merge the observed receipt together with everything it itself was based on.
    merged = set(pair['seen'][bench_id])
    merged.add((other, fixed['ordinal']))
    for item in fixed['basis']:
        merged.add((item['bench_id'], item['ordinal']))
    pair['seen'][bench_id] = merged
    save_seen(conn, pair_id, pair['seen'])
    view = model.reconstruct(proof, _load_seen(conn, pair_id, pair, bench_id))
    return model.visible_grid(proof, view)
