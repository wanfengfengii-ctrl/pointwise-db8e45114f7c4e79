"""Opening a dual-bench pair on one frozen proof."""
from edition.catalog import get_edition
from edition.proof import encode_proof
from pair.storage import get_pair, save_pair
from proof_contract import Problem, canonical, identifier


def open_pair(conn, pair_id, edition_id, bench_ids):
    pair_id = identifier(pair_id, 'pair_id')
    edition_id = identifier(edition_id, 'edition_id')
    if not isinstance(bench_ids, list) or len(bench_ids) != 2:
        raise Problem(400, 'invalid_benches')
    benches = [identifier(bench_id, 'bench_id') for bench_id in bench_ids]
    if benches[0] == benches[1]:
        raise Problem(400, 'invalid_benches')
    benches.sort()
    request = canonical({'edition_id': edition_id, 'bench_ids': benches})
    existing = get_pair(conn, pair_id)
    if existing is not None:
        if existing['edition_id'] != edition_id or list(existing['bench_ids']) != benches:
            raise Problem(409, 'pair_conflict')
        return {'pair_id': pair_id, 'edition_id': edition_id,
                'bench_ids': list(existing['bench_ids']), 'proof': existing['proof']}
    edition = get_edition(conn, edition_id)
    if edition is None:
        raise Problem(404, 'unknown_edition')
    proof = encode_proof(edition.proof)
    save_pair(conn, pair_id, edition_id, benches, proof)
    return {'pair_id': pair_id, 'edition_id': edition_id, 'bench_ids': benches, 'proof': proof}
