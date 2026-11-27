import json
from dataclasses import dataclass

from bench.erasing import apply_erase
from bench.layers import CellLayers, layers_from_proof
from bench.painting import apply_paint
from bench.receipts import BenchReceipt, get_receipt, normalize_operation, store_receipt
from edition.proof import FrozenProof
from proof_contract import Problem, canonical, identifier


@dataclass(frozen=True)
class BenchRun:
    claim_id: str
    edition_id: str
    palette: tuple[str, ...]
    last_ordinal: int
    closed: bool
    layers: CellLayers


def initialize_bench(conn):
    conn.execute('''
        CREATE TABLE IF NOT EXISTS bench_runs (
            claim_id TEXT PRIMARY KEY REFERENCES claims(claim_id),
            edition_id TEXT NOT NULL REFERENCES editions(edition_id),
            palette TEXT NOT NULL,
            last_ordinal INTEGER NOT NULL CHECK(last_ordinal >= 0),
            closed INTEGER NOT NULL CHECK(closed IN (0, 1)),
            stacks TEXT NOT NULL
        )
    ''')


def open_run(conn, claim_id, proof: FrozenProof):
    layers = layers_from_proof(proof)
    conn.execute('INSERT INTO bench_runs VALUES (?, ?, ?, 0, 0, ?)',
                 (claim_id, proof.edition_id, canonical(proof.palette), canonical(layers.to_json())))


def get_run(conn, claim_id):
    claim_id = identifier(claim_id, 'claim_id')
    row = conn.execute('''
        SELECT edition_id, palette, last_ordinal, closed, stacks FROM bench_runs WHERE claim_id = ?
    ''', (claim_id,)).fetchone()
    if row is None:
        raise Problem(404, 'unknown_claim')
    edition_id, palette, last_ordinal, closed, stacks = row
    return BenchRun(claim_id, edition_id, tuple(json.loads(palette)), last_ordinal,
                    bool(closed), CellLayers.from_json(json.loads(stacks)))


def apply(conn, claim_id, operation_id, operation):
    run = get_run(conn, claim_id)
    operation_id = identifier(operation_id, 'operation_id')
    prior = get_receipt(conn, run.claim_id, operation_id)
    try:
        normalized = normalize_operation(operation)
    except Problem as error:
        if prior is not None:
            raise Problem(409, 'operation_conflict') from error
        raise
    if prior is not None:
        if normalized != prior.operation:
            raise Problem(409, 'operation_conflict')
        return prior.to_json()
    if run.closed:
        raise Problem(409, 'bench_closed')
    cells = [tuple(cell) for cell in normalized['cells']]
    for cell in cells:
        run.layers.stack_at(cell)
    ordinal = run.last_ordinal + 1
    if normalized['kind'] == 'paint':
        color = normalized['color']
        if color not in run.palette:
            raise Problem(400, 'unknown_color', color=color)
        visible = apply_paint(run.layers, cells, color, run.claim_id, operation_id, ordinal)
    else:
        visible = apply_erase(run.layers, cells)
    receipt = BenchReceipt(run.claim_id, run.edition_id, operation_id, ordinal, normalized, visible)
    store_receipt(conn, receipt)
    conn.execute('UPDATE bench_runs SET last_ordinal = ?, stacks = ? WHERE claim_id = ?',
                 (ordinal, canonical(run.layers.to_json()), run.claim_id))
    return receipt.to_json()


def mark_closed(conn, claim_id):
    conn.execute('UPDATE bench_runs SET closed = 1 WHERE claim_id = ?', (claim_id,))
