import json
from dataclasses import asdict, dataclass

from proof_contract import Problem, canonical, fields, identifier, point


@dataclass(frozen=True)
class BenchReceipt:
    claim_id: str
    edition_id: str
    operation_id: str
    ordinal: int
    operation: dict
    visible: list[dict]

    def to_json(self):
        return asdict(self)


def initialize_receipts(conn):
    conn.execute('''
        CREATE TABLE IF NOT EXISTS bench_receipts (
            claim_id TEXT NOT NULL REFERENCES bench_runs(claim_id),
            operation_id TEXT NOT NULL,
            ordinal INTEGER NOT NULL CHECK(ordinal > 0),
            receipt TEXT NOT NULL,
            PRIMARY KEY (claim_id, operation_id),
            UNIQUE (claim_id, ordinal)
        )
    ''')


def normalize_operation(operation):
    if not isinstance(operation, dict) or operation.get('kind') not in ('paint', 'erase'):
        raise Problem(400, 'invalid_operation')
    kind = operation['kind']
    names = ('kind', 'cells', 'color') if kind == 'paint' else ('kind', 'cells')
    fields(operation, names)
    if not isinstance(operation['cells'], list) or not operation['cells']:
        raise Problem(400, 'empty_cells')
    cells = {point(cell, 'invalid_cell') for cell in operation['cells']}
    result = {'kind': kind, 'cells': [list(cell) for cell in sorted(cells, key=lambda cell: (cell[1], cell[0]))]}
    if kind == 'paint':
        result['color'] = identifier(operation['color'], 'color')
    return result


def get_receipt(conn, claim_id, operation_id):
    row = conn.execute('SELECT receipt FROM bench_receipts WHERE claim_id = ? AND operation_id = ?',
                       (claim_id, operation_id)).fetchone()
    return BenchReceipt(**json.loads(row[0])) if row is not None else None


def store_receipt(conn, receipt: BenchReceipt):
    conn.execute('INSERT INTO bench_receipts VALUES (?, ?, ?, ?)',
                 (receipt.claim_id, receipt.operation_id, receipt.ordinal, canonical(receipt.to_json())))
