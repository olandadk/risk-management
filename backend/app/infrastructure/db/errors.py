"""Oversættelse af PostgreSQL-fejl (SQLSTATE) til stabile domænefejl.

Den oprindelige fejltekst kan indeholde SQL, constraint-navne og brugerindtastede værdier
og må derfor hverken returneres eller logges som besked; kun SQLSTATE bevares til logning.
"""

from sqlalchemy.exc import DBAPIError

from app.domain.errors import (
    BusinessRuleViolationError,
    ConcurrencyConflictError,
    ConflictError,
    ConstraintViolationError,
    DomainError,
    ImmutableRecordError,
    InvalidReferenceError,
    PersistencePermissionError,
)

# SQLSTATE → domænefejl. Klasse 23 = integrity, 55000 = object_not_in_prerequisite_state
# (bruges af prevent_row_mutation/prevent_catalog_delete), P0001 = RAISE EXCEPTION i triggere.
_SQLSTATE_MAP: dict[str, type[DomainError]] = {
    "23505": ConflictError,  # unique_violation
    "23503": InvalidReferenceError,  # foreign_key_violation
    "23514": ConstraintViolationError,  # check_violation
    "23502": ConstraintViolationError,  # not_null_violation
    "23P01": ConflictError,  # exclusion_violation
    "22P02": ConstraintViolationError,  # invalid_text_representation (fx enum)
    "55000": ImmutableRecordError,
    "P0001": BusinessRuleViolationError,
    "42501": PersistencePermissionError,  # insufficient_privilege / RLS WITH CHECK
    "40001": ConcurrencyConflictError,  # serialization_failure
    "40P01": ConcurrencyConflictError,  # deadlock_detected
}


def sqlstate_of(error: BaseException) -> str | None:
    """SQLSTATE fra en psycopg-fejl (evt. pakket i SQLAlchemy `DBAPIError`)."""
    original = error.orig if isinstance(error, DBAPIError) else error
    state = getattr(original, "sqlstate", None)
    return state if isinstance(state, str) else None


def translate_db_error(error: BaseException) -> DomainError | None:
    """Returnér en domænefejl for kendte SQLSTATEs, ellers `None` (fejlen re-raises)."""
    state = sqlstate_of(error)
    if state is None:
        return None
    error_type = _SQLSTATE_MAP.get(state)
    if error_type is None:
        return None
    translated = error_type()
    translated.__cause__ = None
    return translated
