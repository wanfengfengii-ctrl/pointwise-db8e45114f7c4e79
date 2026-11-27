from bench.layers import CellLayers, Layer


def apply_paint(layers: CellLayers, cells, color, claim_id, operation_id, ordinal):
    source = {'kind': 'paint', 'claim_id': claim_id, 'operation_id': operation_id, 'ordinal': ordinal}
    layer = Layer(color, source)
    visible = []
    for cell in cells:
        stack = layers.stack_at(cell)
        layers.replace_stack(cell, (*stack, layer))
        visible.append(layers.visible_at(cell))
    return visible
