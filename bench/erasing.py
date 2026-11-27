from bench.layers import CellLayers


def apply_erase(layers: CellLayers, cells):
    visible = []
    for cell in cells:
        stack = layers.stack_at(cell)
        if stack and stack[-1].erasable:
            layers.replace_stack(cell, stack[:-1])
        visible.append(layers.visible_at(cell))
    return visible
