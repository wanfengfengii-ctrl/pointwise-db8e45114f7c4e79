from dataclasses import dataclass

from edition.proof import FrozenProof
from proof_contract import Problem


@dataclass(frozen=True)
class Layer:
    color: str
    source: dict

    @property
    def erasable(self):
        return self.source['kind'] == 'paint'


class CellLayers:
    def __init__(self, stacks):
        self._stacks = stacks

    def stack_at(self, cell):
        try:
            return self._stacks[cell]
        except KeyError as error:
            raise Problem(400, 'unknown_cell', cell=list(cell)) from error

    def visible_at(self, cell):
        stack = self.stack_at(cell)
        layer = stack[-1] if stack else None
        return {'cell': list(cell), 'color': layer.color if layer else None,
                'source': layer.source if layer else None}

    def replace_stack(self, cell, stack):
        self.stack_at(cell)
        self._stacks[cell] = tuple(stack)

    def to_json(self):
        return [
            {'cell': list(cell), 'layers': [{'color': layer.color, 'source': layer.source} for layer in stack]}
            for cell, stack in self._stacks.items()
        ]

    @classmethod
    def from_json(cls, entries):
        return cls({tuple(entry['cell']): tuple(Layer(**layer) for layer in entry['layers'])
                    for entry in entries})


def layers_from_proof(proof: FrozenProof):
    stacks = {}
    for cell in proof.cells:
        if cell.base_color is None:
            stacks[cell.cell] = ()
        else:
            source = {'kind': 'paper', 'art_id': proof.art_id,
                      'grid': list(cell.grid), 'paper': list(cell.paper)}
            stacks[cell.cell] = (Layer(cell.base_color, source),)
    return CellLayers(stacks)
