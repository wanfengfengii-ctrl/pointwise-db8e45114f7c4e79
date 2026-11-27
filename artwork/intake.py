import json

from artwork.calibration import Calibration, calibrate
from artwork.grid import build_source_grid
from artwork.palette import Palette, validate_palette
from proof_contract import Problem, canonical, identifier


def initialize_artwork(conn):
    conn.execute('''
        CREATE TABLE IF NOT EXISTS source_grids (
            art_id TEXT PRIMARY KEY,
            registration TEXT NOT NULL,
            calibration TEXT NOT NULL
        )
    ''')


def _summary(grid):
    return {
        'art_id': grid.art_id,
        'size': [grid.width, grid.height],
        'palette': list(grid.palette.colors),
        'calibration': {'origin': list(grid.calibration.origin), 'pitch': grid.calibration.pitch},
    }


def register_art(conn, art_id, palette, rows, anchors):
    art_id = identifier(art_id, 'art_id')
    table = validate_palette(palette)
    calibration = calibrate(anchors)
    grid = build_source_grid(art_id, table, calibration, rows)
    registration = canonical({'palette': table.colors, 'rows': grid.rows, 'anchors': anchors})
    prior = conn.execute('SELECT registration FROM source_grids WHERE art_id = ?', (art_id,)).fetchone()
    if prior is not None:
        if prior[0] != registration:
            raise Problem(409, 'art_conflict')
        return _summary(get_source_grid(conn, art_id))
    summary = _summary(grid)
    conn.execute('INSERT INTO source_grids VALUES (?, ?, ?)',
                 (art_id, registration, canonical(summary['calibration'])))
    return summary


def get_source_grid(conn, art_id):
    row = conn.execute('SELECT registration, calibration FROM source_grids WHERE art_id = ?',
                       (art_id,)).fetchone()
    if row is None:
        raise Problem(404, 'unknown_art')
    registration = json.loads(row[0])
    calibrated = json.loads(row[1])
    calibration = Calibration(tuple(calibrated['origin']), calibrated['pitch'])
    return build_source_grid(art_id, Palette(tuple(registration['palette'])), calibration,
                             registration['rows'])
