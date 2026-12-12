"""SQLAlchemy-modeller for alle 38 tabeller i `docs/02-database-schema.sql`.

Import af denne pakke registrerer samtlige tabeller i `Base.metadata`.
"""

from app.infrastructure.db.base import SCHEMA, Base
from app.infrastructure.db.models.actions import (
    ActionUnitLink,
    AssessmentTargetAction,
    MitigatingAction,
    MitigatingActionHistory,
)
from app.infrastructure.db.models.assessments import (
    AssessmentDraft,
    RiskAssessment,
    RiskAssessmentValue,
)
from app.infrastructure.db.models.audit import (
    AuditEvent,
    IdempotencyKey,
    RetentionPolicy,
    UserAnonymizationEvent,
)
from app.infrastructure.db.models.catalogs import RiskCategory, RiskObjective
from app.infrastructure.db.models.imports import (
    ImportBatch,
    ImportCatalogResolution,
    ImportIssue,
    ImportStagingRow,
)
from app.infrastructure.db.models.matrix import (
    MatrixCell,
    MatrixConfiguration,
    MatrixLevelLabel,
    MatrixVersion,
)
from app.infrastructure.db.models.records import DocumentLink, FollowUpEntry
from app.infrastructure.db.models.risks import (
    Risk,
    RiskOwnershipHistory,
    RiskStatusHistory,
    RiskUnitLink,
    UnitRiskCounter,
)
from app.infrastructure.db.models.templates import (
    ProductTemplateCatalogItem,
    ProductTemplateLevelLabel,
    ProductTemplateMatrixCell,
    ProductTemplateVersion,
)
from app.infrastructure.db.models.tenancy import (
    OrganizationalUnit,
    Tenant,
    TenantBranding,
    TenantUserRole,
    UnitMembership,
    User,
)

__all__ = [
    "SCHEMA",
    "ActionUnitLink",
    "AssessmentDraft",
    "AssessmentTargetAction",
    "AuditEvent",
    "Base",
    "DocumentLink",
    "FollowUpEntry",
    "IdempotencyKey",
    "ImportBatch",
    "ImportCatalogResolution",
    "ImportIssue",
    "ImportStagingRow",
    "MatrixCell",
    "MatrixConfiguration",
    "MatrixLevelLabel",
    "MatrixVersion",
    "MitigatingAction",
    "MitigatingActionHistory",
    "OrganizationalUnit",
    "ProductTemplateCatalogItem",
    "ProductTemplateLevelLabel",
    "ProductTemplateMatrixCell",
    "ProductTemplateVersion",
    "RetentionPolicy",
    "Risk",
    "RiskAssessment",
    "RiskAssessmentValue",
    "RiskCategory",
    "RiskObjective",
    "RiskOwnershipHistory",
    "RiskStatusHistory",
    "RiskUnitLink",
    "Tenant",
    "TenantBranding",
    "TenantUserRole",
    "UnitMembership",
    "UnitRiskCounter",
    "User",
    "UserAnonymizationEvent",
]
