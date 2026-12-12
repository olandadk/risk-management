import pytest
from sqlalchemy.exc import DBAPIError

from app.domain.errors import (
    BusinessRuleViolationError,
    ConcurrencyConflictError,
    ConflictError,
    ConstraintViolationError,
    ImmutableRecordError,
    InvalidReferenceError,
    PersistencePermissionError,
)
from app.infrastructure.db.errors import sqlstate_of, translate_db_error

SECRET = 'duplicate key value violates unique constraint "uq_unit_code" Key (code)=(SECRET-X)'


class FakePgError(Exception):
    def __init__(self, sqlstate: str | None) -> None:
        super().__init__(SECRET)
        self.sqlstate = sqlstate


@pytest.mark.parametrize(
    ("sqlstate", "expected"),
    [
        ("23505", ConflictError),
        ("23503", InvalidReferenceError),
        ("23514", ConstraintViolationError),
        ("23502", ConstraintViolationError),
        ("55000", ImmutableRecordError),
        ("P0001", BusinessRuleViolationError),
        ("42501", PersistencePermissionError),
        ("40001", ConcurrencyConflictError),
        ("40P01", ConcurrencyConflictError),
    ],
)
def test_known_sqlstates_map_to_domain_errors(sqlstate: str, expected: type) -> None:
    wrapped = DBAPIError(
        "INSERT INTO secret_table ...", {"code": "SECRET-X"}, FakePgError(sqlstate)
    )
    translated = translate_db_error(wrapped)
    assert isinstance(translated, expected)
    rendered = f"{translated} {translated.message!r}"
    assert "SECRET" not in rendered
    assert "uq_unit_code" not in rendered
    assert "secret_table" not in rendered


@pytest.mark.parametrize("sqlstate", [None, "42702", "XX000"])
def test_unknown_sqlstate_is_not_translated(sqlstate: str | None) -> None:
    assert translate_db_error(FakePgError(sqlstate)) is None


def test_sqlstate_of_plain_and_wrapped() -> None:
    assert sqlstate_of(FakePgError("23505")) == "23505"
    assert sqlstate_of(DBAPIError("x", None, FakePgError("55000"))) == "55000"
    assert sqlstate_of(ValueError("x")) is None
