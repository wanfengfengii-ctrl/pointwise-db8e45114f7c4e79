from bench.erasing import apply_erase
from bench.layers import layers_from_proof
from bench.painting import apply_paint
from bench.receipts import BenchReceipt
from edition.proof import FrozenProof


def seed_projection(proof: FrozenProof):
    return layers_from_proof(proof)


def replay_receipt(layers, receipt: BenchReceipt):
    operation = receipt.operation
    cells = [tuple(cell) for cell in operation['cells']]
    if operation['kind'] == 'paint':
        return apply_paint(layers, cells, operation['color'], receipt.claim_id,
                           receipt.operation_id, receipt.ordinal)
    return apply_erase(layers, cells)


def visible_grid(proof: FrozenProof, layers):
    return [layers.visible_at(cell.cell) for cell in proof.cells]
