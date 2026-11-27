from artwork.intake import get_source_grid
from artwork.windows import validate_window
from edition.catalog import EditionRecord, get_edition, save_edition
from edition.proof import build_proof, encode_proof
from proof_contract import Problem, canonical, identifier


def release(conn, edition_id, art_id, window):
    edition_id = identifier(edition_id, 'edition_id')
    art_id = identifier(art_id, 'art_id')
    request = canonical({'art_id': art_id, 'window': window})
    prior = get_edition(conn, edition_id)
    if prior is not None:
        if prior.request != request:
            raise Problem(409, 'edition_conflict')
        return encode_proof(prior.proof)
    grid = get_source_grid(conn, art_id)
    proof = build_proof(edition_id, grid, validate_window(grid, window))
    save_edition(conn, EditionRecord(request, proof))
    return encode_proof(proof)
