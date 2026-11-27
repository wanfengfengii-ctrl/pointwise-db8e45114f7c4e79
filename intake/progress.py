from dataclasses import asdict, dataclass

from edition.claims import get_claim
from intake.closeout import get_received_closeout, missing_ordinals
from intake.projection import seed_projection, visible_grid
from intake.receive import accepted_receipts, get_projection


@dataclass(frozen=True)
class ProgressReport:
    claim_id: str
    edition_id: str
    accepted_through: int
    received_ordinals: list[int]
    declared_last_ordinal: int | None
    missing_ordinals: list[int] | None
    grid: list[dict]

    def to_json(self):
        return asdict(self)


def progress(conn, claim_id):
    claim = get_claim(conn, claim_id)
    existing = get_projection(conn, claim_id)
    ordinal, layers = existing if existing is not None else (0, seed_projection(claim.proof))
    ordinals = [record.receipt.ordinal for record in accepted_receipts(conn, claim_id)]
    declaration = get_received_closeout(conn, claim_id)
    last = declaration.last_ordinal if declaration is not None else None
    return ProgressReport(claim_id, claim.proof.edition_id, ordinal, ordinals, last,
                          missing_ordinals(declaration, ordinals), visible_grid(claim.proof, layers))
