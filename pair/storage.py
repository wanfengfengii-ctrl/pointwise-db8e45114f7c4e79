"""SQLite persistence for dual-bench pair runs."""
import json

from proof_contract import canonical


def initialize_pair(conn):
    conn.execute('''
        CREATE TABLE IF NOT EXISTS pair_runs (
            pair_id TEXT PRIMARY KEY,
            edition_id TEXT NOT NULL REFERENCES editions(edition_id),
            bench_ids TEXT NOT NULL,
            proof TEXT NOT NULL,
            seen TEXT NOT NULL
        )
    ''')
    conn.execute('''
        CREATE TABLE IF NOT EXISTS pair_receipts (
            pair_id TEXT NOT NULL REFERENCES pair_runs(pair_id),
            bench_id TEXT NOT NULL,
            operation_id TEXT NOT NULL,
            ordinal INTEGER NOT NULL CHECK(ordinal > 0),
            rank INTEGER NOT NULL CHECK(rank > 0),
            receipt TEXT NOT NULL,
            PRIMARY KEY (pair_id, bench_id, operation_id),
            UNIQUE (pair_id, bench_id, ordinal)
        )
    ''')
    conn.execute('''
        CREATE TABLE IF NOT EXISTS pair_intake (
            pair_id TEXT NOT NULL,
            bench_id TEXT NOT NULL,
            ordinal INTEGER NOT NULL CHECK(ordinal > 0),
            status TEXT NOT NULL CHECK(status IN ('pending', 'verified')),
            acceptance TEXT NOT NULL,
            PRIMARY KEY (pair_id, bench_id, ordinal),
            UNIQUE (pair_id, bench_id, ordinal)
        )
    ''')
    conn.execute('''
        CREATE TABLE IF NOT EXISTS pair_closeouts (
            pair_id TEXT NOT NULL,
            bench_id TEXT NOT NULL,
            declaration TEXT NOT NULL,
            PRIMARY KEY (pair_id, bench_id)
        )
    ''')
    conn.execute('''
        CREATE TABLE IF NOT EXISTS pair_books (
            book_id TEXT PRIMARY KEY,
            pair_id TEXT NOT NULL,
            request TEXT NOT NULL,
            contents TEXT NOT NULL
        )
    ''')


def get_pair_row(conn, pair_id):
    return conn.execute(
        'SELECT edition_id, bench_ids, proof, seen FROM pair_runs WHERE pair_id = ?',
        (pair_id,)).fetchone()


def get_pair(conn, pair_id):
    row = get_pair_row(conn, pair_id)
    if row is None:
        return None
    return {'edition_id': row[0], 'bench_ids': tuple(json.loads(row[1])),
            'proof': json.loads(row[2]),
            'seen': {bench: {tuple(key) for key in keys}
                     for bench, keys in json.loads(row[3]).items()}}


def save_pair(conn, pair_id, edition_id, bench_ids, proof):
    conn.execute('INSERT INTO pair_runs VALUES (?, ?, ?, ?, ?)',
                 (pair_id, edition_id, canonical(list(bench_ids)), canonical(proof),
                  canonical({bench: [] for bench in bench_ids})))


def save_seen(conn, pair_id, seen):
    conn.execute('UPDATE pair_runs SET seen = ? WHERE pair_id = ?',
                 (canonical({bench: sorted(keys) for bench, keys in seen.items()}), pair_id))


def load_receipt(conn, pair_id, bench_id, operation_id):
    row = conn.execute('SELECT receipt FROM pair_receipts WHERE pair_id = ? AND bench_id = ? AND operation_id = ?',
                       (pair_id, bench_id, operation_id)).fetchone()
    return json.loads(row[0]) if row is not None else None


def load_receipt_at(conn, pair_id, bench_id, ordinal):
    row = conn.execute('SELECT receipt FROM pair_receipts WHERE pair_id = ? AND bench_id = ? AND ordinal = ?',
                       (pair_id, bench_id, ordinal)).fetchone()
    return json.loads(row[0]) if row is not None else None


def bench_last_ordinal(conn, pair_id, bench_id):
    row = conn.execute('SELECT MAX(ordinal) FROM pair_receipts WHERE pair_id = ? AND bench_id = ?',
                       (pair_id, bench_id)).fetchone()
    return row[0] if row is not None and row[0] is not None else 0


def store_receipt(conn, receipt):
    conn.execute('INSERT INTO pair_receipts VALUES (?, ?, ?, ?, ?, ?)',
                 (receipt['pair_id'], receipt['bench_id'], receipt['operation_id'],
                  receipt['ordinal'], receipt['rank'], canonical(receipt)))


def all_fixed_receipts(conn, pair_id):
    rows = conn.execute(
        'SELECT receipt FROM pair_receipts WHERE pair_id = ? ORDER BY bench_id, ordinal',
        (pair_id,)).fetchall()
    return [json.loads(row[0]) for row in rows]


def intake_status(conn, pair_id, bench_id, ordinal):
    row = conn.execute('SELECT status, acceptance FROM pair_intake WHERE pair_id = ? AND bench_id = ? AND ordinal = ?',
                       (pair_id, bench_id, ordinal)).fetchone()
    return row if row is not None else None


def intake_rows(conn, pair_id):
    rows = conn.execute(
        'SELECT bench_id, ordinal, status, acceptance FROM pair_intake WHERE pair_id = ? '
        'ORDER BY bench_id, ordinal', (pair_id,)).fetchall()
    return [{'bench_id': row[0], 'ordinal': row[1], 'status': row[2],
             'acceptance': json.loads(row[3])} for row in rows]


def upsert_intake(conn, pair_id, bench_id, ordinal, status, receipt):
    acceptance = {'bench_id': bench_id, 'operation_id': receipt['operation_id'],
                  'ordinal': ordinal, 'status': status}
    conn.execute('''
        INSERT INTO pair_intake VALUES (?, ?, ?, ?, ?)
        ON CONFLICT(pair_id, bench_id, ordinal) DO UPDATE SET status = excluded.status,
            acceptance = excluded.acceptance
    ''', (pair_id, bench_id, ordinal, status, canonical(acceptance)))
    return acceptance


def verified_receipts(conn, pair_id):
    rows = conn.execute('''
        SELECT r.receipt FROM pair_receipts r
        JOIN pair_intake i ON r.pair_id = i.pair_id AND r.bench_id = i.bench_id
            AND r.ordinal = i.ordinal
        WHERE r.pair_id = ? AND i.status = 'verified'
    ''', (pair_id,)).fetchall()
    return [json.loads(row[0]) for row in rows]


def pending_rows(conn, pair_id):
    return [row for row in intake_rows(conn, pair_id) if row['status'] == 'pending']


def get_closeout(conn, pair_id, bench_id):
    row = conn.execute('SELECT declaration FROM pair_closeouts WHERE pair_id = ? AND bench_id = ?',
                       (pair_id, bench_id)).fetchone()
    return json.loads(row[0]) if row is not None else None


def all_closeouts(conn, pair_id):
    rows = conn.execute('SELECT bench_id, declaration FROM pair_closeouts WHERE pair_id = ? ORDER BY bench_id',
                        (pair_id,)).fetchall()
    return {row[0]: json.loads(row[1]) for row in rows}


def save_closeout(conn, pair_id, bench_id, declaration):
    conn.execute('''
        INSERT INTO pair_closeouts VALUES (?, ?, ?)
        ON CONFLICT(pair_id, bench_id) DO UPDATE SET declaration = excluded.declaration
    ''', (pair_id, bench_id, canonical(declaration)))


def find_book(conn, book_id):
    row = conn.execute('SELECT request, contents FROM pair_books WHERE book_id = ?', (book_id,)).fetchone()
    return None if row is None else {'request': row[0], 'contents': json.loads(row[1])}


def save_book(conn, book_id, pair_id, request, contents):
    conn.execute('INSERT INTO pair_books VALUES (?, ?, ?, ?)',
                 (book_id, pair_id, request, contents))
