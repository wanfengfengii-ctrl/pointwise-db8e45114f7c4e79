import json
from dataclasses import dataclass

from edition.proof import FrozenProof, decode_proof, encode_proof


@dataclass(frozen=True)
class EditionRecord:
    request: str
    proof: FrozenProof


def initialize_catalog(conn):
    conn.execute('''
        CREATE TABLE IF NOT EXISTS editions (
            edition_id TEXT PRIMARY KEY,
            art_id TEXT NOT NULL REFERENCES source_grids(art_id),
            request TEXT NOT NULL,
            proof TEXT NOT NULL
        )
    ''')


def get_edition(conn, edition_id):
    row = conn.execute('SELECT request, proof FROM editions WHERE edition_id = ?', (edition_id,)).fetchone()
    if row is None:
        return None
    return EditionRecord(row[0], decode_proof(json.loads(row[1])))


def save_edition(conn, record: EditionRecord):
    from proof_contract import canonical

    proof = record.proof
    conn.execute('INSERT INTO editions VALUES (?, ?, ?, ?)',
                 (proof.edition_id, proof.art_id, record.request, canonical(encode_proof(proof))))
