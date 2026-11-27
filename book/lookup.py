import json
from dataclasses import dataclass

from proof_contract import Problem, identifier


@dataclass(frozen=True)
class StoredBook:
    request: str
    contents: dict


def find_book(conn, book_id):
    row = conn.execute('SELECT request, contents FROM books WHERE book_id = ?', (book_id,)).fetchone()
    return StoredBook(row[0], json.loads(row[1])) if row is not None else None


def lookup(conn, book_id):
    book = find_book(conn, identifier(book_id, 'book_id'))
    if book is None:
        raise Problem(404, 'unknown_book')
    return book.contents
