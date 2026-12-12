"""PostgreSQL-enums fra `docs/02-database-schema.sql` (afsnittet »Enumerations«).

Værdierne er præcis SQL-værdierne (snake_case). API-værdierne (fx `TENANT_ADMIN`) mappes
i API-laget fra Fase 3. Der må ikke tilføjes værdier her uden en godkendt kontraktændring;
`tests/integration/test_orm_matches_schema.py` sammenligner med `pg_enum`.
"""

from enum import StrEnum

from sqlalchemy.dialects.postgresql import ENUM

from app.infrastructure.db.base import SCHEMA


class TenantStatus(StrEnum):
    ACTIVE = "active"
    SUSPENDED = "suspended"
    CLOSED = "closed"


class UserStatus(StrEnum):
    ACTIVE = "active"
    DEACTIVATED = "deactivated"
    ANONYMIZED = "anonymized"


class PreferredLanguage(StrEnum):
    DA = "da"
    EN = "en"


class TenantRole(StrEnum):
    TENANT_ADMIN = "tenant_admin"
    MEMBER = "member"


class UnitType(StrEnum):
    PROGRAM = "program"
    PROJECT = "project"


class UnitRole(StrEnum):
    UNIT_ADMIN = "unit_admin"
    USER = "user"


class RiskStatus(StrEnum):
    DRAFT = "draft"
    OPEN = "open"
    MITIGATING = "mitigating"
    ACCEPTED = "accepted"
    CLOSED = "closed"


class AssessmentType(StrEnum):
    INHERENT = "inherent"
    RESIDUAL = "residual"
    TARGET = "target"


class MatrixDimension(StrEnum):
    PROBABILITY = "probability"
    IMPACT = "impact"


class MatrixVersionStatus(StrEnum):
    DRAFT = "draft"
    PUBLISHED = "published"


class RiskZone(StrEnum):
    GREEN = "green"
    YELLOW = "yellow"
    ORANGE = "orange"
    RED = "red"


class ActionScope(StrEnum):
    COMMON = "common"
    LOCAL = "local"


class ActionStatus(StrEnum):
    NOT_STARTED = "not_started"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class FollowUpType(StrEnum):
    OBSERVATION = "observation"
    DECISION = "decision"
    STATUS_UPDATE = "status_update"
    FOLLOW_UP = "follow_up"
    COMMENT = "comment"


class ImportStatus(StrEnum):
    UPLOADED = "uploaded"
    VALIDATED = "validated"
    CONFIRMED = "confirmed"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class ImportIssueSeverity(StrEnum):
    WARNING = "warning"
    ERROR = "error"


class ImportCatalogType(StrEnum):
    RISK_OBJECTIVE = "risk_objective"
    RISK_CATEGORY = "risk_category"


class ImportCatalogDecision(StrEnum):
    MATCHED = "matched"
    CREATE_LOCAL = "create_local"
    REJECTED = "rejected"


class TemplateStatus(StrEnum):
    DRAFT = "draft"
    PUBLISHED = "published"
    RETIRED = "retired"


class TemplateCatalogType(StrEnum):
    RISK_CATEGORY = "risk_category"
    RISK_OBJECTIVE = "risk_objective"


def _pg_enum(enum_cls: type[StrEnum], name: str) -> ENUM:
    return ENUM(
        enum_cls,
        name=name,
        schema=SCHEMA,
        create_type=False,
        values_callable=lambda members: [m.value for m in members],
        validate_strings=True,
    )


# Navn i PostgreSQL → (Python-enum, SQLAlchemy-type). Rækkefølge som i SQL-kontrakten.
PG_ENUMS: dict[str, tuple[type[StrEnum], ENUM]] = {
    name: (cls, _pg_enum(cls, name))
    for name, cls in (
        ("tenant_status", TenantStatus),
        ("user_status", UserStatus),
        ("preferred_language", PreferredLanguage),
        ("tenant_role", TenantRole),
        ("unit_type", UnitType),
        ("unit_role", UnitRole),
        ("risk_status", RiskStatus),
        ("assessment_type", AssessmentType),
        ("matrix_dimension", MatrixDimension),
        ("matrix_version_status", MatrixVersionStatus),
        ("risk_zone", RiskZone),
        ("action_scope", ActionScope),
        ("action_status", ActionStatus),
        ("follow_up_type", FollowUpType),
        ("import_status", ImportStatus),
        ("import_issue_severity", ImportIssueSeverity),
        ("import_catalog_type", ImportCatalogType),
        ("import_catalog_decision", ImportCatalogDecision),
        ("template_status", TemplateStatus),
        ("template_catalog_type", TemplateCatalogType),
    )
}


def pg_enum(name: str) -> ENUM:
    return PG_ENUMS[name][1]
