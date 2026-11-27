from dataclasses import dataclass

from bench.closeout import BenchCloseout
from edition.claims import Claim, get_claim
from intake.closeout import record_closeout
from intake.progress import ProgressReport, progress
from intake.receive import ReceivedReceipt, accepted_receipts


@dataclass(frozen=True)
class SealInputs:
    claim: Claim
    declaration: BenchCloseout
    report: ProgressReport
    receipts: tuple[ReceivedReceipt, ...]


def check_eligibility(conn, claim_id, declaration):
    claim = get_claim(conn, claim_id)
    fixed = record_closeout(conn, claim, declaration)
    return SealInputs(claim, fixed, progress(conn, claim_id), tuple(accepted_receipts(conn, claim_id)))
