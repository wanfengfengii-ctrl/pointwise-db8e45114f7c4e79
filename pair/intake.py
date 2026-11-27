"""Museum intake: out-of-order receipt, deferred verification and merging."""
from edition.proof import decode_proof
from pair import model
from pair.storage import (get_pair, intake_rows, intake_status, load_receipt, load_receipt_at,
                          pending_rows, upsert_intake, verified_receipts)
from proof_contract import Problem, canonical, identifier


def _fixed_receipt(conn, pair, pair_id, receipt):
    if not isinstance(receipt, dict) or receipt.get('pair_id') != pair_id:
        raise Problem(409, 'receipt_mismatch')
    bench_id = receipt.get('bench_id')
    operation_id = receipt.get('operation_id')
    if bench_id not in pair['bench_ids'] or not isinstance(operation_id, str):
        raise Problem(409, 'receipt_mismatch')
    try:
        operation_id.encode('utf-8')
    except UnicodeEncodeError as error:
        raise Problem(409, 'receipt_mismatch') from error
    fixed = load_receipt(conn, pair_id, bench_id, operation_id)
    if fixed is None or canonical(fixed) != canonical(receipt):
        # A conflicting document never occupies the slot of the true fixed receipt.
        raise Problem(409, 'receipt_mismatch')
    return fixed


def _ready(conn, pair_id, receipt, verified_keys):
    for item in receipt['basis']:
        if (item['bench_id'], item['ordinal']) not in verified_keys:
            return False
    for entry in receipt.get('targets', []):
        if entry['target'] is None:
            continue
        target = load_receipt(conn, pair_id, entry['target']['bench_id'],
                              entry['target']['operation_id'])
        if target is None or (target['bench_id'], target['ordinal']) not in verified_keys:
            return False
    return True


def _check_practice(conn, pair, receipt):
    # Reconstruct the exact bench picture this receipt claims, from its own basis.
    proof = decode_proof(pair['proof'])
    basis_receipts = []
    for item in receipt['basis']:
        fixed = load_receipt(conn, receipt['pair_id'], item['bench_id'], item['operation_id'])
        if fixed is None:
            return False
        basis_receipts.append(fixed)
    stacks = model.reconstruct(proof, basis_receipts)
    cells = [tuple(cell) for cell in receipt['operation']['cells']]
    if receipt['operation']['kind'] == 'paint':
        source = model.paint_source(receipt)
        visible = model.simulate_paint(stacks, cells, receipt['operation']['color'], source)
        return canonical(visible) == canonical(receipt['visible'])
    visible, targets = model.simulate_erase(stacks, cells)
    return (canonical(visible) == canonical(receipt['visible'])
            and canonical(targets) == canonical(receipt['targets']))


def _cascade(conn, pair_id, pair):
    pending_count = len(pending_rows(conn, pair_id))
    for _ in range(pending_count + 1):
        progressed = False
        verified_keys = {(row['bench_id'], row['ordinal'])
                         for row in intake_rows(conn, pair_id) if row['status'] == 'verified'}
        for row in pending_rows(conn, pair_id):
            receipt = load_receipt_at(conn, pair_id, row['bench_id'], row['ordinal'])
            if not _ready(conn, pair_id, receipt, verified_keys):
                continue
            if not _check_practice(conn, pair, receipt):
                raise Problem(409, 'projection_mismatch')
            upsert_intake(conn, pair_id, receipt['bench_id'], receipt['ordinal'], 'verified', receipt)
            progressed = True
        if not progressed:
            return
    raise Problem(409, 'projection_mismatch')


def pair_receive(conn, pair_id, receipt):
    pair_id = identifier(pair_id, 'pair_id')
    pair = get_pair(conn, pair_id)
    if pair is None:
        raise Problem(404, 'unknown_pair')
    fixed = _fixed_receipt(conn, pair, pair_id, receipt)
    bench_id, ordinal = fixed['bench_id'], fixed['ordinal']
    previous = intake_status(conn, pair_id, bench_id, ordinal)
    if previous is not None:
        # Re-delivery never repeats a stroke and never revives an erased brush.
        return {'status': previous[0]}
    upsert_intake(conn, pair_id, bench_id, ordinal, 'pending', fixed)
    _cascade(conn, pair_id, pair)
    return {'status': intake_status(conn, pair_id, bench_id, ordinal)[0]}


def pair_progress(conn, pair_id):
    pair_id = identifier(pair_id, 'pair_id')
    pair = get_pair(conn, pair_id)
    if pair is None:
        raise Problem(404, 'unknown_pair')
    proof = decode_proof(pair['proof'])
    stacks = model.reconstruct(proof, verified_receipts(conn, pair_id))
    receipts = [{'bench_id': row['bench_id'], 'operation_id': row['acceptance']['operation_id'],
                 'ordinal': row['ordinal'], 'status': row['status']}
                for row in intake_rows(conn, pair_id)]
    return {'pair_id': pair_id, 'grid': model.visible_grid(proof, stacks), 'receipts': receipts}
