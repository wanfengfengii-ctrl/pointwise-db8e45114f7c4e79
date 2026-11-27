from dataclasses import dataclass

from artwork.grid import SourceGrid
from artwork.windows import Window, extract_window


@dataclass(frozen=True)
class ProofCell:
    cell: tuple[int, int]
    grid: tuple[int, int]
    paper: tuple[int, int]
    base_color: str | None


@dataclass(frozen=True)
class FrozenProof:
    edition_id: str
    art_id: str
    window: Window
    pitch: int
    palette: tuple[str, ...]
    cells: tuple[ProofCell, ...]


def build_proof(edition_id, grid: SourceGrid, window: Window):
    cells = tuple(ProofCell(cell.cell, cell.grid, cell.paper, cell.color)
                  for cell in extract_window(grid, window))
    return FrozenProof(edition_id, grid.art_id, window, grid.calibration.pitch, grid.palette.colors, cells)


def encode_proof(proof: FrozenProof):
    return {
        'edition_id': proof.edition_id,
        'art_id': proof.art_id,
        'window': proof.window.bounds(),
        'size': [proof.window.width, proof.window.height],
        'pitch': proof.pitch,
        'palette': list(proof.palette),
        'cells': [
            {'cell': list(cell.cell), 'grid': list(cell.grid), 'paper': list(cell.paper),
             'base_color': cell.base_color}
            for cell in proof.cells
        ],
    }


def decode_proof(value):
    cells = tuple(ProofCell(tuple(item['cell']), tuple(item['grid']), tuple(item['paper']), item['base_color'])
                  for item in value['cells'])
    return FrozenProof(value['edition_id'], value['art_id'], Window(*value['window']),
                       value['pitch'], tuple(value['palette']), cells)
