"""Opaque keyset-cursor for 04 `Cursor`/`PageMeta` (limit 1–200, standard 50).

Cursoren er base64url-kodet JSON med sorteringsnøglen for sidste element. Den er ikke en
sikkerhedsgrænse: alle forespørgsler er fortsat tenant- og adgangsafgrænsede.
"""

import base64
import binascii
import json
import uuid
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

from app.domain.errors import RequestValidationFailedError

DEFAULT_LIMIT = 50
MAX_LIMIT = 200


@dataclass(frozen=True, slots=True)
class Page[T]:
    items: Sequence[T]
    limit: int
    next_cursor: str | None

    @property
    def has_more(self) -> bool:
        return self.next_cursor is not None


def encode_cursor(values: Sequence[Any]) -> str:
    raw = json.dumps([str(v) for v in values], separators=(",", ":")).encode()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def decode_cursor(cursor: str | None, arity: int) -> list[str] | None:
    if cursor is None:
        return None
    try:
        padded = cursor + "=" * (-len(cursor) % 4)
        values = json.loads(base64.urlsafe_b64decode(padded.encode()))
    except (ValueError, binascii.Error):
        values = None
    if not isinstance(values, list) or len(values) != arity:
        raise RequestValidationFailedError("query.cursor", "Invalid cursor")
    if not all(isinstance(v, str) for v in values):
        raise RequestValidationFailedError("query.cursor", "Invalid cursor")
    return values


def decode_name_cursor(cursor: str | None) -> tuple[str, uuid.UUID] | None:
    """Cursor for lister sorteret på (display_name, id)."""
    values = decode_cursor(cursor, 2)
    if values is None:
        return None
    try:
        return values[0], uuid.UUID(values[1])
    except ValueError:
        raise RequestValidationFailedError("query.cursor", "Invalid cursor") from None


def decode_code_cursor(cursor: str | None) -> str | None:
    values = decode_cursor(cursor, 1)
    return None if values is None else values[0]


def make_page[T](rows: Sequence[T], limit: int, key: Callable[[T], Sequence[Any]]) -> Page[T]:
    """`rows` er hentet med `limit + 1`; den ekstra række afgør `hasMore`."""
    items = list(rows[:limit])
    more = len(rows) > limit and bool(items)
    next_cursor = encode_cursor(key(items[-1])) if more else None
    return Page(items=items, limit=limit, next_cursor=next_cursor)
