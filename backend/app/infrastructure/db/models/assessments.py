"""Vurderingskladder og uforanderlig vurderingshistorik (02: »Assessment drafts …«).

`risk_assessments` og `risk_assessment_values` er append-only (triggere + manglende
UPDATE/DELETE-grant for `risk_app`). `version_no` og `zone` sættes af triggere; `score`
er en genereret kolonne (probability × impact).
"""

import uuid
from datetime import datetime

from sqlalchemy import (
    Computed,
    FetchedValue,
    ForeignKeyConstraint,
    Index,
    Integer,
    PrimaryKeyConstraint,
    SmallInteger,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.infrastructure.db.base import Base
from app.infrastructure.db.enums import AssessmentType, RiskZone, pg_enum
from app.infrastructure.db.models._common import (
    created_at,
    nn_text,
    nn_uuid,
    opt_text,
    ref,
    row_version,
    tenant_fk,
    tenant_id_plain,
    updated_at,
    uuid_pk,
)


def _opt_level() -> Mapped[int | None]:
    return mapped_column(SmallInteger, nullable=True)


class AssessmentDraft(Base):
    __tablename__ = "assessment_drafts"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_assessment_draft_tenant_id"),
        UniqueConstraint("tenant_id", "risk_id", "unit_id", name="uq_assessment_draft_scope"),
        tenant_fk("risk_id", "risks", ondelete="CASCADE"),
        tenant_fk("unit_id", "organizational_units"),
        tenant_fk("matrix_version_id", "matrix_versions"),
        tenant_fk("updated_by", "users"),
    )

    row_version: Mapped[int] = row_version()
    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = tenant_id_plain()
    risk_id: Mapped[uuid.UUID] = nn_uuid()
    unit_id: Mapped[uuid.UUID] = nn_uuid()
    matrix_version_id: Mapped[uuid.UUID] = nn_uuid()
    inherent_probability: Mapped[int | None] = _opt_level()
    inherent_impact: Mapped[int | None] = _opt_level()
    inherent_rationale: Mapped[str | None] = opt_text()
    residual_probability: Mapped[int | None] = _opt_level()
    residual_impact: Mapped[int | None] = _opt_level()
    residual_rationale: Mapped[str | None] = opt_text()
    target_probability: Mapped[int | None] = _opt_level()
    target_impact: Mapped[int | None] = _opt_level()
    target_rationale: Mapped[str | None] = opt_text()
    updated_at: Mapped[datetime] = updated_at()
    updated_by: Mapped[uuid.UUID] = nn_uuid()


class RiskAssessment(Base):
    __tablename__ = "risk_assessments"
    __table_args__ = (
        UniqueConstraint("tenant_id", "id", name="uq_assessment_tenant_id"),
        UniqueConstraint(
            "tenant_id", "risk_id", "unit_id", "version_no", name="uq_assessment_version"
        ),
        tenant_fk("risk_id", "risks"),
        tenant_fk("unit_id", "organizational_units"),
        tenant_fk("matrix_version_id", "matrix_versions"),
        tenant_fk("assessed_by", "users"),
        {
            "comment": "Immutable saved assessment versions. Current version is the "
            "greatest version_no per risk and unit."
        },
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    tenant_id: Mapped[uuid.UUID] = tenant_id_plain()
    risk_id: Mapped[uuid.UUID] = nn_uuid()
    unit_id: Mapped[uuid.UUID] = nn_uuid()
    # Tildeles af triggeren assign_assessment_version() under advisory lock.
    version_no: Mapped[int] = mapped_column(Integer, nullable=False, server_default=FetchedValue())
    matrix_version_id: Mapped[uuid.UUID] = nn_uuid()
    assessed_at: Mapped[datetime] = created_at()
    assessed_by: Mapped[uuid.UUID] = nn_uuid()


Index(
    "ix_assessments_latest",
    RiskAssessment.tenant_id,
    RiskAssessment.risk_id,
    RiskAssessment.unit_id,
    RiskAssessment.version_no.desc(),
)
Index(
    "ix_assessments_unit_date",
    RiskAssessment.tenant_id,
    RiskAssessment.unit_id,
    RiskAssessment.assessed_at.desc(),
)


class RiskAssessmentValue(Base):
    __tablename__ = "risk_assessment_values"
    __table_args__ = (
        PrimaryKeyConstraint("tenant_id", "assessment_id", "assessment_type"),
        ForeignKeyConstraint(
            ["tenant_id", "assessment_id"],
            [ref("risk_assessments", "tenant_id"), ref("risk_assessments", "id")],
            ondelete="RESTRICT",
        ),
        {
            "comment": "Snapshots probability, impact, calculated score and historical zone "
            "at save time."
        },
    )

    tenant_id: Mapped[uuid.UUID] = tenant_id_plain()
    assessment_id: Mapped[uuid.UUID] = nn_uuid()
    assessment_type: Mapped[AssessmentType] = mapped_column(
        pg_enum("assessment_type"), nullable=False
    )
    probability: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    impact: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    score: Mapped[int] = mapped_column(
        SmallInteger, Computed("probability * impact", persisted=True)
    )
    # Slås op i den gældende matrixcelle af triggeren set_assessment_zone() – aldrig i kode.
    zone: Mapped[RiskZone] = mapped_column(
        pg_enum("risk_zone"), nullable=False, server_default=FetchedValue()
    )
    rationale: Mapped[str] = nn_text()
