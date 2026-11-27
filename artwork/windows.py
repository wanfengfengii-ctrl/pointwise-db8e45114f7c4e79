from dataclasses import dataclass

from artwork.grid import SourceGrid
from proof_contract import Problem


@dataclass(frozen=True)
class Window:
    x0: int
    y0: int
    x1: int
    y1: int

    @property
    def width(self):
        return self.x1 - self.x0

    @property
    def height(self):
        return self.y1 - self.y0

    def bounds(self):
        return [self.x0, self.y0, self.x1, self.y1]


@dataclass(frozen=True)
class WindowCell:
    cell: tuple[int, int]
    grid: tuple[int, int]
    paper: tuple[int, int]
    color: str | None


def validate_window(grid: SourceGrid, bounds):
    if (not isinstance(bounds, list) or len(bounds) != 4
            or any(type(coordinate) is not int for coordinate in bounds)):
        raise Problem(400, 'invalid_window')
    window = Window(*bounds)
    if not (0 <= window.x0 < window.x1 <= grid.width and 0 <= window.y0 < window.y1 <= grid.height):
        raise Problem(400, 'invalid_window', size=[grid.width, grid.height])
    return window


def extract_window(grid: SourceGrid, window: Window):
    for y in range(window.y0, window.y1):
        for x in range(window.x0, window.x1):
            yield WindowCell((x - window.x0, y - window.y0), (x, y),
                             grid.paper_point(x, y), grid.color_at(x, y))
