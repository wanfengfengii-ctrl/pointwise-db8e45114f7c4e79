"""Shared view model for dual-bench proofs.

A bench view is rebuilt from the fixed receipts it has seen: paint layers are
stacked by (rank, bench_id) above the paper base, and each erase removes only
the concrete original brush stroke it recorded as its target. The same
reconstruction runs on a bench (from its seen set) and at the museum (from
verified receipts), so both sides derive identical pictures from identical
facts.
"""
from edition.proof import FrozenProof


def seed_stacks(proof: FrozenProof):
    stacks = {}
    for cell in proof.cells:
        if cell.base_color is None:
            stacks[cell.cell] = []
        else:
            source = {'kind': 'paper', 'art_id': proof.art_id,
                      'grid': list(cell.grid), 'paper': list(cell.paper)}
            stacks[cell.cell] = [{'color': cell.base_color, 'source': source}]
    return stacks


def paint_source(receipt):
    return {'kind': 'paint', 'pair_id': receipt['pair_id'],
            'bench_id': receipt['bench_id'], 'operation_id': receipt['operation_id'],
            'ordinal': receipt['ordinal']}


def reconstruct(proof: FrozenProof, receipts):
    """Rebuild per-cell live stacks from an iterable of fixed pair receipts."""
    stacks = seed_stacks(proof)
    erased = {cell: set() for cell in stacks}
    for receipt in receipts:
        if receipt['operation']['kind'] == 'erase':
            for entry in receipt.get('targets', []):
                if entry['target'] is not None:
                    erased[tuple(entry['cell'])].add(
                        (entry['target']['bench_id'], entry['target']['operation_id']))
    paints = sorted((receipt for receipt in receipts
                     if receipt['operation']['kind'] == 'paint'),
                    key=lambda receipt: (receipt['rank'], receipt['bench_id'],
                                         receipt['ordinal'], receipt['operation_id']))
    for receipt in paints:
        key = (receipt['bench_id'], receipt['operation_id'])
        layer = {'color': receipt['operation']['color'], 'source': paint_source(receipt)}
        for cell in receipt['operation']['cells']:
            cell = tuple(cell)
            if key not in erased[cell]:
                stacks[cell].append(layer)
    return stacks


def _visible_entry(cell, stacks):
    stack = stacks[cell]
    layer = stack[-1] if stack else None
    return {'cell': list(cell), 'color': layer['color'] if layer else None,
            'source': layer['source'] if layer else None}


def visible_grid(proof: FrozenProof, stacks):
    return [_visible_entry(cell.cell, stacks) for cell in proof.cells]


def next_rank(seen_receipts):
    return 1 + max((receipt['rank'] for receipt in seen_receipts), default=0)


def simulate_paint(stacks, cells, color, source):
    visible = []
    for cell in cells:
        stacks[cell].append({'color': color, 'source': source})
        visible.append(_visible_entry(cell, stacks))
    return visible


def simulate_erase(stacks, cells):
    visible = []
    targets = []
    for cell in cells:
        target = None
        stack = stacks[cell]
        for layer in reversed(stack):
            if layer['source']['kind'] == 'paint':
                target = {'bench_id': layer['source']['bench_id'],
                          'operation_id': layer['source']['operation_id']}
                stack.remove(layer)
                break
        targets.append({'cell': list(cell), 'target': target})
        visible.append(_visible_entry(cell, stacks))
    return visible, targets
