import json

from bench.closeout import BenchCloseout, get_closeout
from proof_contract import Problem, canonical


def initialize_intake_closeouts(conn):
    conn.execute('''
        CREATE TABLE IF NOT EXISTS intake_closeouts (
            claim_id TEXT PRIMARY KEY REFERENCES claims(claim_id),
            declaration TEXT NOT NULL
        )
    ''')


def record_closeout(conn, claim, offered):
    fixed = get_closeout(conn, claim.claim_id)
    if (fixed is None or fixed.edition_id != claim.proof.edition_id
            or canonical(offered) != canonical(fixed.to_json())):
        raise Problem(409, 'declaration_mismatch')
    previous = get_received_closeout(conn, claim.claim_id)
    if previous is None:
        conn.execute('INSERT INTO intake_closeouts VALUES (?, ?)',
                     (claim.claim_id, canonical(fixed.to_json())))
    elif fixed != previous:
        raise Problem(409, 'declaration_mismatch')
    return fixed


def get_received_closeout(conn, claim_id):
    row = conn.execute('SELECT declaration FROM intake_closeouts WHERE claim_id = ?', (claim_id,)).fetchone()
    return BenchCloseout(**json.loads(row[0])) if row is not None else None


def missing_ordinals(declaration, received_ordinals):
    if declaration is None:
        return None
    present = set(received_ordinals)
    return [ordinal for ordinal in range(1, declaration.last_ordinal + 1) if ordinal not in present]
