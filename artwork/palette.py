from dataclasses import dataclass

from proof_contract import Problem, identifier

EMPTY_COLOR = None


@dataclass(frozen=True)
class Palette:
    colors: tuple[str, ...]

    def contains(self, value):
        return isinstance(value, str) and value in self.colors


def validate_palette(colors):
    if not isinstance(colors, list) or not colors:
        raise Problem(400, 'invalid_palette')
    names = [identifier(color, 'palette color') for color in colors]
    if len(set(names)) != len(names):
        raise Problem(400, 'invalid_palette')
    return Palette(tuple(sorted(names)))
