import json
from dataclasses import dataclass

from bench.session import open_run
from edition.catalog import get_edition
from edition.proof import FrozenProof, decode_proof, encode_proof
from proof_contract import Problem, canonical, identifier


@dataclass(frozen=True)
class Claim:
    claim_id: str
    bench_id: str
    proof: FrozenProof

    def to_json(self):
        return {'claim_id': self.claim_id, 'edition_id': self.proof.edition_id,
                'bench_id': self.bench_id, 'proof': encode_proof(self.proof)}


def initialize_claims(conn):
    conn.execute('''
        CREATE TABLE IF NOT EXISTS claims (
            claim_id TEXT PRIMARY KEY,
            edition_id TEXT NOT NULL REFERENCES editions(edition_id),
            bench_id TEXT NOT NULL,
            proof TEXT NOT NULL
        )
    ''')


def _find_claim(conn, claim_id):
    row = conn.execute('SELECT bench_id, proof FROM claims WHERE claim_id = ?', (claim_id,)).fetchone()
    if row is None:
        return None
    return Claim(claim_id, row[0], decode_proof(json.loads(row[1])))


def get_claim(conn, claim_id):
    record = _find_claim(conn, identifier(claim_id, 'claim_id'))
    if record is None:
        raise Problem(404, 'unknown_claim')
    return record


def claim(conn, claim_id, edition_id, bench_id):
    claim_id = identifier(claim_id, 'claim_id')
    edition_id = identifier(edition_id, 'edition_id')
    bench_id = identifier(bench_id, 'bench_id')
    existing = _find_claim(conn, claim_id)
    if existing is not None:
        if (existing.proof.edition_id, existing.bench_id) != (edition_id, bench_id):
            raise Problem(409, 'claim_conflict')
        return existing.to_json()
    edition = get_edition(conn, edition_id)
    if edition is None:
        raise Problem(404, 'unknown_edition')
    record = Claim(claim_id, bench_id, edition.proof)
    conn.execute('INSERT INTO claims VALUES (?, ?, ?, ?)',
                 (claim_id, edition_id, bench_id, canonical(encode_proof(record.proof))))
    open_run(conn, claim_id, record.proof)
    return record.to_json()
