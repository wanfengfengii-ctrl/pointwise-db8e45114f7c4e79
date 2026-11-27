from dataclasses import dataclass

from artwork.calibration import Calibration
from artwork.palette import EMPTY_COLOR, Palette
from proof_contract import Problem


@dataclass(frozen=True)
class SourceGrid:
    art_id: str
    palette: Palette
    calibration: Calibration
    rows: tuple[tuple[str | None, ...], ...]

    @property
    def width(self):
        return len(self.rows[0])

    @property
    def height(self):
        return len(self.rows)

    def contains(self, x, y):
        return 0 <= x < self.width and 0 <= y < self.height

    def color_at(self, x, y):
        if not self.contains(x, y):
            raise Problem(400, 'unknown_source_cell', cell=[x, y])
        return self.rows[y][x]

    def paper_point(self, x, y):
        if not self.contains(x, y):
            raise Problem(400, 'unknown_source_cell', cell=[x, y])
        return self.calibration.paper_point(x, y)


def build_source_grid(art_id, palette, calibration, rows):
    if not isinstance(rows, list) or not rows or not isinstance(rows[0], list) or not rows[0]:
        raise Problem(400, 'invalid_grid')
    width = len(rows[0])
    normalized = []
    for y, row in enumerate(rows):
        if not isinstance(row, list) or len(row) != width:
            raise Problem(400, 'invalid_grid')
        for x, color in enumerate(row):
            if color is not EMPTY_COLOR and not palette.contains(color):
                raise Problem(400, 'unknown_color', cell=[x, y])
        normalized.append(tuple(row))
    return SourceGrid(art_id, palette, calibration, tuple(normalized))
