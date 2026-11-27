"""Bench closeouts for pair runs."""
from pair.storage import bench_last_ordinal, get_closeout, get_pair, save_closeout
from proof_contract import Problem, identifier


def pair_close(conn, pair_id, bench_id, close_id):
    pair_id = identifier(pair_id, 'pair_id')
    bench_id = identifier(bench_id, 'bench_id')
    close_id = identifier(close_id, 'close_id')
    pair = get_pair(conn, pair_id)
    if pair is None:
        raise Problem(404, 'unknown_pair')
    if bench_id not in pair['bench_ids']:
        raise Problem(409, 'bench_not_in_pair')
    previous = get_closeout(conn, pair_id, bench_id)
    if previous is not None:
        if previous['close_id'] != close_id:
            raise Problem(409, 'closeout_conflict')
        return previous
    declaration = {'pair_id': pair_id, 'edition_id': pair['edition_id'], 'bench_id': bench_id,
                   'close_id': close_id, 'last_ordinal': bench_last_ordinal(conn, pair_id, bench_id)}
    save_closeout(conn, pair_id, bench_id, declaration)
    return declaration
