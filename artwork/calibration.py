from dataclasses import dataclass

from proof_contract import Problem, fields, point


@dataclass(frozen=True)
class Calibration:
    origin: tuple[int, int]
    pitch: int

    def paper_point(self, x, y):
        return self.origin[0] + self.pitch * x, self.origin[1] + self.pitch * y


def calibrate(anchors):
    if not isinstance(anchors, list) or len(anchors) != 2:
        raise Problem(400, 'invalid_calibration')
    parsed = []
    for anchor in anchors:
        fields(anchor, ('grid', 'paper'))
        parsed.append((point(anchor['grid'], 'invalid_calibration'),
                       point(anchor['paper'], 'invalid_calibration')))
    (grid_a, paper_a), (grid_b, paper_b) = parsed
    pitches = set()
    for start_grid, end_grid, start_paper, end_paper in zip(grid_a, grid_b, paper_a, paper_b):
        grid_delta = end_grid - start_grid
        paper_delta = end_paper - start_paper
        if grid_delta == 0:
            if paper_delta != 0:
                raise Problem(400, 'invalid_calibration')
            continue
        pitch, remainder = divmod(paper_delta, grid_delta)
        if pitch <= 0 or remainder != 0:
            raise Problem(400, 'invalid_calibration')
        pitches.add(pitch)
    if len(pitches) != 1:
        raise Problem(400, 'invalid_calibration')
    pitch = pitches.pop()
    origin = (paper_a[0] - pitch * grid_a[0], paper_a[1] - pitch * grid_a[1])
    return Calibration(origin, pitch)
