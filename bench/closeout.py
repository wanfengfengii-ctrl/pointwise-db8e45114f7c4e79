from dataclasses import asdict, dataclass

from bench.session import get_run, mark_closed
from proof_contract import Problem, identifier


@dataclass(frozen=True)
class BenchCloseout:
    claim_id: str
    edition_id: str
    close_id: str
    last_ordinal: int

    def to_json(self):
        return asdict(self)


def initialize_bench_closeouts(conn):
    conn.execute('''
        CREATE TABLE IF NOT EXISTS bench_closeouts (
            claim_id TEXT PRIMARY KEY REFERENCES bench_runs(claim_id),
            edition_id TEXT NOT NULL REFERENCES editions(edition_id),
            close_id TEXT NOT NULL,
            last_ordinal INTEGER NOT NULL CHECK(last_ordinal >= 0)
        )
    ''')


def get_closeout(conn, claim_id):
    row = conn.execute('''
        SELECT edition_id, close_id, last_ordinal FROM bench_closeouts WHERE claim_id = ?
    ''', (claim_id,)).fetchone()
    return BenchCloseout(claim_id, *row) if row is not None else None


def close(conn, claim_id, close_id):
    run = get_run(conn, claim_id)
    close_id = identifier(close_id, 'close_id')
    previous = get_closeout(conn, run.claim_id)
    if previous is not None:
        if previous.close_id != close_id:
            raise Problem(409, 'closeout_conflict')
        return previous.to_json()
    declaration = BenchCloseout(run.claim_id, run.edition_id, close_id, run.last_ordinal)
    conn.execute('INSERT INTO bench_closeouts VALUES (?, ?, ?, ?)',
                 (declaration.claim_id, declaration.edition_id, declaration.close_id, declaration.last_ordinal))
    mark_closed(conn, run.claim_id)
    return declaration.to_json()
