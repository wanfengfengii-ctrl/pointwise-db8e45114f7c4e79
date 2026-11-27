from dataclasses import dataclass

from book.eligibility import SealInputs
from edition.proof import encode_proof


@dataclass(frozen=True)
class BookPages:
    proof: dict
    grid: list[dict]

    def to_json(self):
        return {'proof': self.proof, 'grid': self.grid}


def build_pages(inputs: SealInputs):
    return BookPages(encode_proof(inputs.claim.proof), inputs.report.grid)


def build_receipt_index(inputs: SealInputs):
    return [record.receipt.to_json() for record in inputs.receipts]
