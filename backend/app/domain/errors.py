"""Stabile domænefejl.

Persistence-laget oversætter databasefejl hertil uden SQL-tekst, constraint-navne eller
værdier i beskeden (06 §7.3). HTTP-mapping til `Problem` sker i API-laget fra Fase 3.
"""

from collections.abc import Sequence
from dataclasses import dataclass


class DomainError(Exception):
    """Basisklasse. `message` er en neutral, ikke-lækkende tekst."""

    default_message = "Domain error"

    def __init__(self, message: str | None = None) -> None:
        self.message = message or self.default_message
        super().__init__(self.message)


class NotFoundError(DomainError):
    default_message = "Resource not found"


class PreconditionFailedError(DomainError):
    """Forventet `row_version` matcher ikke (ADR-0001)."""

    default_message = "Resource version does not match"


class ConflictError(DomainError):
    """Entydighedsbrud (fx enhedskode eller Risk ID findes allerede)."""

    default_message = "Resource conflicts with existing data"


class InvalidReferenceError(DomainError):
    """Fremmednøgle peger på en ikke-eksisterende eller fremmed (anden tenant) række."""

    default_message = "Referenced resource does not exist"


class ConstraintViolationError(DomainError):
    """CHECK/NOT NULL-brud – input opfylder ikke datamodellens invarianter."""

    default_message = "Data violates a model constraint"


class ImmutableRecordError(DomainError):
    """Forsøg på at ændre/slette append-only data (vurderinger, historik, audit)."""

    default_message = "Record is immutable"


class BusinessRuleViolationError(DomainError):
    """En databasetrigger afviste ændringen (fx matrixpublicering, aktivering)."""

    default_message = "Business rule violated"


class PersistencePermissionError(DomainError):
    """Runtime-rollen mangler privilegium eller RLS afviste skrivningen."""

    default_message = "Operation not permitted"


class ConcurrencyConflictError(DomainError):
    """Serialiserings- eller deadlock-fejl; kan forsøges igen."""

    default_message = "Concurrent modification; retry"


class AccessDeniedError(DomainError):
    """Valideret medlem uden den krævede tilladelse (policy) → 403."""

    default_message = "Permission denied"


class NoActiveProfileError(DomainError):
    """Gyldigt token, men ingen aktiv profil i en aktiv tenant (F3-03) → 403 NO_ACTIVE_PROFILE."""

    default_message = "No active profile"


@dataclass(frozen=True, slots=True)
class FieldIssue:
    """Én feltfejl (04 FieldError `path`/`message`)."""

    path: str
    message: str


class RequestValidationFailedError(DomainError):
    """Domænevalidering af input fejlede → 422 med én eller flere feltfejl."""

    default_message = "Request validation failed"

    def __init__(self, path: str, message: str) -> None:
        super().__init__(message)
        self.path = path
        self.issues: tuple[FieldIssue, ...] = (FieldIssue(path, message),)

    @classmethod
    def many(cls, issues: Sequence[FieldIssue]) -> "RequestValidationFailedError":
        """Flere feltfejl i ét svar (F6-06 aktiveringstjekliste)."""
        if not issues:
            raise ValueError("issues må ikke være tom")
        error = cls(issues[0].path, cls.default_message if len(issues) > 1 else issues[0].message)
        error.issues = tuple(issues)
        return error


class IdempotencyKeyReusedError(ConflictError):
    """Samme `Idempotency-Key` er brugt til en anden request (F4-08) → 409."""

    default_message = "Idempotency-Key was already used for a different request"


class PayloadTooLargeError(DomainError):
    """Upload over den konfigurerede grænse (04 `PayloadTooLarge`, F9-06)."""

    default_message = "Uploaded file exceeds the configured limit"


class UnsupportedMediaTypeError(DomainError):
    """Filtypen understøttes ikke, fx ikke-XLSX eller makroer (04 `UnsupportedMediaType`)."""

    default_message = "Unsupported media type"
