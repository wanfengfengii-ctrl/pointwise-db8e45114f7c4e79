from dataclasses import dataclass

from book.eligibility import check_eligibility
from book.layout import build_pages, build_receipt_index
from book.lookup import find_book
from proof_contract import Problem, canonical, identifier


@dataclass(frozen=True)
class IncompleteSeal:
    missing_ordinals: list[int]


def initialize_books(conn):
    conn.execute('''
        CREATE TABLE IF NOT EXISTS books (
            book_id TEXT PRIMARY KEY,
            claim_id TEXT NOT NULL REFERENCES claims(claim_id),
            request TEXT NOT NULL,
            contents TEXT NOT NULL
        )
    ''')


def seal(conn, book_id, claim_id, declaration):
    book_id = identifier(book_id, 'book_id')
    claim_id = identifier(claim_id, 'claim_id')
    request = canonical({'claim_id': claim_id, 'declaration': declaration})
    previous = find_book(conn, book_id)
    if previous is not None:
        if previous.request != request:
            raise Problem(409, 'book_conflict')
        return previous.contents
    inputs = check_eligibility(conn, claim_id, declaration)
    if inputs.report.missing_ordinals:
        # This outcome commits the verified declaration and leaves the book number available.
        return IncompleteSeal(inputs.report.missing_ordinals)
    book = {
        'book_id': book_id,
        'claim_id': claim_id,
        'edition_id': inputs.claim.proof.edition_id,
        'declaration': inputs.declaration.to_json(),
        'pages': build_pages(inputs).to_json(),
        'receipt_index': build_receipt_index(inputs),
    }
    conn.execute('INSERT INTO books VALUES (?, ?, ?, ?)', (book_id, claim_id, request, canonical(book)))
    return book
