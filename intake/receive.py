import json
from dataclasses import dataclass

from bench.layers import CellLayers
from bench.receipts import BenchReceipt, get_receipt
from edition.claims import get_claim
from intake.closeout import get_received_closeout
from intake.projection import replay_receipt, seed_projection
from proof_contract import Problem, canonical


@dataclass(frozen=True)
class ReceivedReceipt:
    receipt: BenchReceipt
    accepted_through: int

    def to_json(self):
        return {'receipt': self.receipt.to_json(), 'accepted_through': self.accepted_through}

    @classmethod
    def from_json(cls, value):
        return cls(BenchReceipt(**value['receipt']), value['accepted_through'])


def initialize_intake(conn):
    conn.execute('''
        CREATE TABLE IF NOT EXISTS intake_receipts (
            claim_id TEXT NOT NULL REFERENCES claims(claim_id),
            ordinal INTEGER NOT NULL CHECK(ordinal > 0),
            operation_id TEXT NOT NULL,
            acceptance TEXT NOT NULL,
            PRIMARY KEY (claim_id, ordinal),
            UNIQUE (claim_id, operation_id)
        )
    ''')
    conn.execute('''
        CREATE TABLE IF NOT EXISTS intake_projections (
            claim_id TEXT PRIMARY KEY REFERENCES claims(claim_id),
            last_ordinal INTEGER NOT NULL CHECK(last_ordinal > 0),
            stacks TEXT NOT NULL
        )
    ''')


def accepted_receipts(conn, claim_id):
    rows = conn.execute('SELECT acceptance FROM intake_receipts WHERE claim_id = ? ORDER BY ordinal',
                        (claim_id,))
    return [ReceivedReceipt.from_json(json.loads(row[0])) for row in rows]


def get_projection(conn, claim_id):
    row = conn.execute('SELECT last_ordinal, stacks FROM intake_projections WHERE claim_id = ?',
                       (claim_id,)).fetchone()
    if row is None:
        return None
    return row[0], CellLayers.from_json(json.loads(row[1]))


def _match_fixed_receipt(conn, claim, receipt):
    if (not isinstance(receipt, dict) or receipt.get('claim_id') != claim.claim_id
            or receipt.get('edition_id') != claim.proof.edition_id):
        raise Problem(409, 'receipt_mismatch')
    operation_id = receipt.get('operation_id')
    if not isinstance(operation_id, str):
        raise Problem(409, 'receipt_mismatch')
    try:
        operation_id.encode('utf-8')
    except UnicodeEncodeError as error:
        raise Problem(409, 'receipt_mismatch') from error
    fixed = get_receipt(conn, claim.claim_id, operation_id)
    if fixed is None or canonical(fixed.to_json()) != canonical(receipt):
        raise Problem(409, 'receipt_mismatch')
    return fixed


def receive(conn, claim_id, receipt):
    claim = get_claim(conn, claim_id)
    fixed = _match_fixed_receipt(conn, claim, receipt)
    previous = conn.execute('SELECT acceptance FROM intake_receipts WHERE claim_id = ? AND operation_id = ?',
                            (claim_id, fixed.operation_id)).fetchone()
    if previous is not None:
        return json.loads(previous[0])
    declaration = get_received_closeout(conn, claim_id)
    if declaration is not None and fixed.ordinal > declaration.last_ordinal:
        raise Problem(409, 'beyond_closeout', last_ordinal=declaration.last_ordinal)
    existing = get_projection(conn, claim_id)
    prefix, layers = existing if existing is not None else (0, seed_projection(claim.proof))
    if fixed.ordinal != prefix + 1:
        raise Problem(409, 'sequence_gap', expected_ordinal=prefix + 1)
    visible = replay_receipt(layers, fixed)
    if visible != fixed.visible:
        raise Problem(409, 'projection_mismatch')
    acceptance = ReceivedReceipt(fixed, fixed.ordinal).to_json()
    conn.execute('INSERT INTO intake_receipts VALUES (?, ?, ?, ?)',
                 (claim_id, fixed.ordinal, fixed.operation_id, canonical(acceptance)))
    conn.execute('''
        INSERT INTO intake_projections VALUES (?, ?, ?)
        ON CONFLICT(claim_id) DO UPDATE SET last_ordinal = excluded.last_ordinal, stacks = excluded.stacks
    ''', (claim_id, fixed.ordinal, canonical(layers.to_json())))
    return acceptance
