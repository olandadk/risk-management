"""Parsing af kontraktheaders (04 components.parameters)."""

import re

from app.domain.errors import RequestValidationFailedError

_IF_MATCH = re.compile(r'^"?([1-9][0-9]{0,17})"?$')


def parse_if_match(value: str) -> int:
    """ADR-0001 pkt. 3: heltal ≥ 1, evt. i anførselstegn. `*`, `W/`, lister m.m. afvises (422)."""
    match = _IF_MATCH.fullmatch(value.strip())
    if match is None or (value.strip().startswith('"') != value.strip().endswith('"')):
        raise RequestValidationFailedError(
            "header.If-Match", "If-Match must be a positive integer version, optionally quoted"
        )
    return int(match.group(1))


def parse_if_match_or_star(value: str) -> int | None:
    """`upsertAssessmentDraft` (04 beskrivelse): `*` ved første oprettelse, ellers version.

    Returnerer `None` for `*`. Kun denne operation accepterer `*` (F6-12).
    """
    if value.strip() == "*":
        return None
    return parse_if_match(value)
