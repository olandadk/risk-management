"""Request-/response-DTO'er for Fase 3 (04 components.schemas). Eksterne felter er camelCase."""

import uuid
from datetime import date, datetime
from typing import Annotated, Any, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    StringConstraints,
    field_validator,
    model_validator,
)
from pydantic.alias_generators import to_camel

Language = Literal["da", "en"]
TenantRoleOut = Literal["TENANT_ADMIN", "MEMBER"]


class _Out(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class UserSummaryOut(_Out):
    id: uuid.UUID
    display_name: str
    email: str | None = None
    is_active: bool


class TenantSummaryOut(_Out):
    id: uuid.UUID
    name: str
    tenant_role: TenantRoleOut
    preferred_language: Language


class MeContextOut(_Out):
    user: UserSummaryOut
    tenants: list[TenantSummaryOut]
    preferred_language: Language


class UserPreferencesUpdateIn(BaseModel):
    model_config = ConfigDict(extra="ignore")

    preferred_language: Language = Field(alias="preferredLanguage")


class BrandingOut(_Out):
    logo_url: str | None
    primary_color: str | None


class TenantOut(_Out):
    id: uuid.UUID
    name: str
    entra_tenant_id: str | None
    is_active: bool
    branding: BrandingOut
    created_at: datetime
    # F11-01: readOnly; null indtil guiden er afsluttet eller sprunget over (ONB-002).
    onboarding_completed_at: datetime | None
    version: int


class BrandingIn(BaseModel):
    # Fravær og eksplicit null skelnes via `model_fields_set` (PATCH-semantik).
    model_config = ConfigDict(extra="ignore")

    logo_url: Annotated[str, StringConstraints(min_length=1, max_length=2048)] | None = Field(
        default=None, alias="logoUrl"
    )
    primary_color: Annotated[str, StringConstraints(pattern=r"^#[0-9A-Fa-f]{6}$")] | None = Field(
        default=None, alias="primaryColor"
    )


class TenantUpdateIn(BaseModel):
    model_config = ConfigDict(extra="ignore")

    # `name` er ikke nullable i 04: eksplicit null afvises af typen (422).
    name: Annotated[str, StringConstraints(min_length=1, max_length=200)] = Field(
        default=None, alias="name"  # type: ignore[assignment]
    )
    branding: BrandingIn | None = Field(default=None, alias="branding")


# --------------------------------------------------------------------------- Fase 4
# 04 TenantMember*, UnitRef, Program*, Project*, UnitMember*, PageMeta.

UnitTypeOut = Literal["PROGRAM", "PROJECT"]
UnitRoleOut = Literal["UNIT_ADMIN", "USER"]
UnitCode = Annotated[str, StringConstraints(pattern=r"^[A-Z0-9][A-Z0-9_-]{1,19}$")]
UnitName = Annotated[str, StringConstraints(min_length=1, max_length=200)]
# 04 `format: email`: enkel strukturkontrol uden ekstern afhængighed; længde efter RFC 5321.
Email = Annotated[str, StringConstraints(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=320)]


class PageMetaOut(_Out):
    limit: int
    next_cursor: str | None
    has_more: bool


class TenantMemberOut(_Out):
    id: uuid.UUID
    user: UserSummaryOut
    role: TenantRoleOut
    is_active: bool
    created_at: datetime
    version: int


class TenantMemberListOut(_Out):
    items: list[TenantMemberOut]
    meta: PageMetaOut


class OnboardingCompletionIn(BaseModel):
    """04 `OnboardingCompletion` (completeTenantOnboarding, UX-022); kun JSON-boolean."""

    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    skipped: StrictBool = Field(alias="skipped")


class AnonymizationRequestIn(BaseModel):
    """04 `AnonymizationRequest` (anonymizeTenantUser): `reason` påkrævet, minLength 1."""

    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    reason: Annotated[str, StringConstraints(min_length=1)] = Field(alias="reason")


class TenantMemberCreateIn(BaseModel):
    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    entra_object_id: uuid.UUID = Field(alias="entraObjectId")
    display_name: Annotated[str, StringConstraints(min_length=1)] = Field(alias="displayName")
    email: Email | None = Field(default=None, alias="email")
    role: TenantRoleOut = Field(alias="role")


class TenantMemberUpdateIn(BaseModel):
    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    # Ikke nullable i 04: eksplicit null afvises af typen (422).
    role: TenantRoleOut = Field(default=None, alias="role")  # type: ignore[arg-type]
    is_active: bool = Field(default=None, alias="isActive")  # type: ignore[assignment]


class UnitRefOut(_Out):
    id: uuid.UUID
    unit_type: UnitTypeOut
    code: str
    name: str


class ProgramOut(UnitRefOut):
    description: str | None
    is_active: bool
    created_at: datetime
    version: int


class ProjectOut(ProgramOut):
    program: UnitRefOut | None


class ProgramListOut(_Out):
    items: list[ProgramOut]
    meta: PageMetaOut


class ProjectListOut(_Out):
    items: list[ProjectOut]
    meta: PageMetaOut


class ProgramCreateIn(BaseModel):
    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    code: UnitCode = Field(alias="code")
    name: UnitName = Field(alias="name")
    description: str | None = Field(default=None, alias="description")
    administrator_user_id: uuid.UUID = Field(alias="administratorUserId")


class ProjectCreateIn(ProgramCreateIn):
    program_id: uuid.UUID | None = Field(default=None, alias="programId")


class ProgramUpdateIn(BaseModel):
    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    name: UnitName = Field(default=None, alias="name")  # type: ignore[assignment]
    description: str | None = Field(default=None, alias="description")
    is_active: bool = Field(default=None, alias="isActive")  # type: ignore[assignment]


class ProjectUpdateIn(BaseModel):
    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    # 04 ProjectUpdate.name har ingen længdegrænser; blank afvises i domænet (02 CHECK).
    name: str = Field(default=None, alias="name")  # type: ignore[assignment]
    description: str | None = Field(default=None, alias="description")
    program_id: uuid.UUID | None = Field(default=None, alias="programId")
    is_active: bool = Field(default=None, alias="isActive")  # type: ignore[assignment]


class UnitMemberOut(_Out):
    id: uuid.UUID
    user: UserSummaryOut
    role: UnitRoleOut
    is_active: bool
    version: int


class UnitMemberListOut(_Out):
    items: list[UnitMemberOut]
    meta: PageMetaOut


class UnitMemberCreateIn(BaseModel):
    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    user_id: uuid.UUID = Field(alias="userId")
    role: UnitRoleOut = Field(alias="role")


class UnitMemberUpdateIn(BaseModel):
    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    role: UnitRoleOut = Field(default=None, alias="role")  # type: ignore[arg-type]
    is_active: bool = Field(default=None, alias="isActive")  # type: ignore[assignment]


# --------------------------------------------------------------------------- Fase 5
# 04 RiskObjective*, RiskCategory*, CatalogUpdate, MatrixLevel, MatrixCell, MatrixVersion*,
# UnitMatrixCommand.

CatalogScopeOut = Literal["TENANT", "PROGRAM", "PROJECT"]
CatalogName = Annotated[str, StringConstraints(min_length=1, max_length=200)]
RiskColorIO = Literal["GREEN", "YELLOW", "ORANGE", "RED"]
Level = Annotated[int, Field(ge=1, le=5)]


class RiskObjectiveOut(_Out):
    id: uuid.UUID
    name: str
    description: str | None
    scope_type: CatalogScopeOut
    scope_id: uuid.UUID | None
    is_active: bool
    version: int


class RiskCategoryOut(RiskObjectiveOut):
    parent_tenant_category_id: uuid.UUID | None


class RiskObjectiveListOut(_Out):
    items: list[RiskObjectiveOut]
    meta: PageMetaOut


class RiskCategoryListOut(_Out):
    items: list[RiskCategoryOut]
    meta: PageMetaOut


class RiskObjectiveIn(BaseModel):
    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    name: CatalogName = Field(alias="name")
    description: str | None = Field(default=None, alias="description")


class RiskCategoryIn(RiskObjectiveIn):
    parent_tenant_category_id: uuid.UUID | None = Field(
        default=None, alias="parentTenantCategoryId"
    )


class CatalogUpdateIn(BaseModel):
    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    # Ikke nullable i 04: eksplicit null afvises af typen (422).
    name: CatalogName = Field(default=None, alias="name")  # type: ignore[assignment]
    description: str | None = Field(default=None, alias="description")
    is_active: bool = Field(default=None, alias="isActive")  # type: ignore[assignment]


class RiskCategoryUpdateIn(CatalogUpdateIn):
    parent_tenant_category_id: uuid.UUID | None = Field(
        default=None, alias="parentTenantCategoryId"
    )


class MatrixLevelIO(_Out):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="ignore")

    value: Level
    label_da: str
    label_en: str
    description_da: str | None = None
    description_en: str | None = None


class MatrixCellIn(BaseModel):
    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    probability: Level = Field(alias="probability")
    impact: Level = Field(alias="impact")
    # `score` er readOnly i 04 og ignoreres i requests (F5-09).
    color: RiskColorIO = Field(alias="color")


class MatrixCellOut(_Out):
    probability: int
    impact: int
    score: int
    color: RiskColorIO


class MatrixVersionCreateIn(BaseModel):
    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    probability_levels: list[MatrixLevelIO] = Field(
        alias="probabilityLevels", min_length=5, max_length=5
    )
    impact_levels: list[MatrixLevelIO] = Field(alias="impactLevels", min_length=5, max_length=5)
    cells: list[MatrixCellIn] = Field(alias="cells", min_length=25, max_length=25)


class MatrixVersionOut(_Out):
    id: uuid.UUID
    version_number: int
    scope: Literal["TENANT", "LOCAL"]
    # Kun på enhedsmatrix (F5-09); udelades på tenantmatrix.
    inherits_tenant_default: bool | None = None
    probability_levels: list[MatrixLevelIO]
    impact_levels: list[MatrixLevelIO]
    cells: list[MatrixCellOut]
    effective_from: datetime
    created_at: datetime
    created_by: UserSummaryOut


class UnitMatrixCommandIn(BaseModel):
    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    mode: Literal["CREATE_LOCAL_COPY", "RETURN_TO_TENANT_DEFAULT"] = Field(alias="mode")
    matrix: MatrixVersionCreateIn | None = Field(default=None, alias="matrix")


# --------------------------------------------------------------------------- Fase 6
# 04 RatingInput, Rating, RiskCreate, RiskUpdate, RiskSummary, RiskDetail, RiskUnitLink,
# RiskStatusChange, RiskClose, DeleteConfirmation, AssessmentCreate, Assessment,
# AssessmentDraft, AssessmentDraftUpsert, PartialRatingInput, OperationResult.

RiskStatusOut = Literal["DRAFT", "OPEN", "MITIGATING", "ACCEPTED", "CLOSED"]
ActiveRiskStatusIn = Literal["OPEN", "MITIGATING", "ACCEPTED"]
RiskTitle = Annotated[str, StringConstraints(min_length=1, max_length=300)]
NonEmptyText = Annotated[str, StringConstraints(min_length=1)]


class RatingIn(BaseModel):
    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    probability: Level = Field(alias="probability")
    impact: Level = Field(alias="impact")
    rationale: NonEmptyText = Field(alias="rationale")


class RatingOut(_Out):
    probability: int
    impact: int
    rationale: str
    score: int
    saved_color: RiskColorIO
    current_color: RiskColorIO


class RiskUnitLinkOut(_Out):
    id: uuid.UUID
    unit: UnitRefOut
    created_at: datetime


class RiskSummaryOut(_Out):
    id: uuid.UUID
    risk_code: str
    title: str
    status: RiskStatusOut
    owner_unit: UnitRefOut
    objective: RiskObjectiveOut | None
    category: RiskCategoryOut | None
    owner: UserSummaryOut | None
    residual: RatingOut | None
    next_review_date: date | None
    is_review_overdue: bool
    is_draft: bool
    created_at: datetime
    updated_at: datetime
    version: int
    last_assessed_at: datetime | None
    # F6-11 (UX-016): null, medmindre risikoen er soft-deletet.
    deleted_at: datetime | None
    deleted_by: UserSummaryOut | None


class RiskDetailOut(RiskSummaryOut):
    risk_event: str
    cause: str | None
    consequence: str | None
    inherent: RatingOut | None
    target: RatingOut | None
    linked_units: list[RiskUnitLinkOut]
    closed_at: datetime | None
    closure_reason: str | None
    is_deleted: bool


class RiskSummaryListOut(_Out):
    items: list[RiskSummaryOut]
    meta: PageMetaOut


class RiskCreateIn(BaseModel):
    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    title: RiskTitle = Field(alias="title")
    risk_event: NonEmptyText = Field(alias="riskEvent")
    cause: str | None = Field(default=None, alias="cause")
    consequence: str | None = Field(default=None, alias="consequence")
    objective_id: uuid.UUID | None = Field(default=None, alias="objectiveId")
    category_id: uuid.UUID | None = Field(default=None, alias="categoryId")
    owner_user_id: uuid.UUID | None = Field(default=None, alias="ownerUserId")
    next_review_date: date | None = Field(default=None, alias="nextReviewDate")


class RiskUpdateIn(BaseModel):
    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    # `title`/`riskEvent` er ikke nullable i 04: eksplicit null afvises af typen (422).
    title: RiskTitle = Field(default=None, alias="title")  # type: ignore[assignment]
    risk_event: NonEmptyText = Field(default=None, alias="riskEvent")  # type: ignore[assignment]
    cause: str | None = Field(default=None, alias="cause")
    consequence: str | None = Field(default=None, alias="consequence")
    objective_id: uuid.UUID | None = Field(default=None, alias="objectiveId")
    category_id: uuid.UUID | None = Field(default=None, alias="categoryId")
    owner_user_id: uuid.UUID | None = Field(default=None, alias="ownerUserId")
    next_review_date: date | None = Field(default=None, alias="nextReviewDate")


class RiskStatusChangeIn(BaseModel):
    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    status: ActiveRiskStatusIn = Field(alias="status")
    reason: str | None = Field(default=None, alias="reason")


class RiskCloseIn(BaseModel):
    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    reason: NonEmptyText = Field(alias="reason")
    closed_on: date | None = Field(default=None, alias="closedOn")


class DeleteConfirmationIn(BaseModel):
    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    reason: NonEmptyText = Field(alias="reason")


class AssessmentCreateIn(BaseModel):
    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    assessment_unit_type: UnitTypeOut = Field(alias="assessmentUnitType")
    assessment_unit_id: uuid.UUID = Field(alias="assessmentUnitId")
    inherent: RatingIn = Field(alias="inherent")
    residual: RatingIn = Field(alias="residual")
    target: RatingIn | None = Field(default=None, alias="target")
    target_action_ids: list[uuid.UUID] = Field(default_factory=list, alias="targetActionIds")

    @field_validator("target_action_ids")
    @classmethod
    def _unique(cls, value: list[uuid.UUID]) -> list[uuid.UUID]:
        # 04 `uniqueItems: true`.
        if len(set(value)) != len(value):
            raise ValueError("targetActionIds must be unique")
        return value


class AssessmentOut(_Out):
    id: uuid.UUID
    risk_id: uuid.UUID
    assessment_unit: UnitRefOut
    version_number: int
    inherent: RatingOut
    residual: RatingOut
    target: RatingOut | None
    target_action_ids: list[uuid.UUID]
    matrix_version_id: uuid.UUID
    saved_at: datetime
    saved_by: UserSummaryOut


class AssessmentListOut(_Out):
    items: list[AssessmentOut]
    meta: PageMetaOut


class PartialRatingIO(BaseModel):
    """04 PartialRatingInput: `additionalProperties: false`, `minProperties: 1`, ikke nullable."""

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    probability: Level = Field(default=None, alias="probability")  # type: ignore[assignment]
    impact: Level = Field(default=None, alias="impact")  # type: ignore[assignment]
    rationale: str = Field(default=None, alias="rationale")  # type: ignore[assignment]

    @model_validator(mode="after")
    def _min_properties(self) -> "PartialRatingIO":
        if not self.model_fields_set:
            raise ValueError("At least one property is required")
        return self


class AssessmentDraftUpsertIn(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    unit_id: uuid.UUID = Field(alias="unitId")
    matrix_version_id: uuid.UUID = Field(alias="matrixVersionId")
    inherent: PartialRatingIO | None = Field(default=None, alias="inherent")
    residual: PartialRatingIO | None = Field(default=None, alias="residual")
    target: PartialRatingIO | None = Field(default=None, alias="target")


class AssessmentDraftOut(_Out):
    id: uuid.UUID
    risk_id: uuid.UUID
    unit_id: uuid.UUID
    matrix_version_id: uuid.UUID
    version: int
    inherent: PartialRatingIO | None = None
    residual: PartialRatingIO | None = None
    target: PartialRatingIO | None = None
    updated_at: datetime
    updated_by: UserSummaryOut


class OperationResultOut(_Out):
    success: bool


# --------------------------------------------------------------------------- Fase 7

ActionStatusIO = Literal["NOT_STARTED", "IN_PROGRESS", "COMPLETED", "CANCELLED"]
ActionScopeIO = Literal["COMMON", "LOCAL"]
FollowUpTypeIO = Literal["OBSERVATION", "DECISION", "STATUS_UPDATE", "FOLLOW_UP", "COMMENT"]


def _unique_ids(value: list[uuid.UUID], name: str) -> list[uuid.UUID]:
    if len(set(value)) != len(value):
        raise ValueError(f"{name} must be unique")
    return value


class RiskUnitLinkListOut(_Out):
    items: list[RiskUnitLinkOut]
    meta: PageMetaOut


class RiskUnitLinkCreateIn(BaseModel):
    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    unit_type: UnitTypeOut = Field(alias="unitType")
    unit_id: uuid.UUID = Field(alias="unitId")


class RiskTransferIn(BaseModel):
    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    new_owner_unit_type: UnitTypeOut = Field(alias="newOwnerUnitType")
    new_owner_unit_id: uuid.UUID = Field(alias="newOwnerUnitId")
    objective_id: uuid.UUID = Field(alias="objectiveId")
    category_id: uuid.UUID = Field(alias="categoryId")
    reason: str | None = Field(default=None, alias="reason")


class MitigatingActionIn(BaseModel):
    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    description: NonEmptyText = Field(alias="description")
    responsible_user_id: uuid.UUID = Field(alias="responsibleUserId")
    deadline: date = Field(alias="deadline")
    status: ActionStatusIO = Field(alias="status")
    expected_effect: NonEmptyText = Field(alias="expectedEffect")
    scope: ActionScopeIO = Field(alias="scope")
    local_unit_type: UnitTypeOut | None = Field(default=None, alias="localUnitType")
    local_unit_id: uuid.UUID | None = Field(default=None, alias="localUnitId")
    relevant_unit_ids: list[uuid.UUID] = Field(default_factory=list, alias="relevantUnitIds")

    @field_validator("relevant_unit_ids")
    @classmethod
    def _unique(cls, value: list[uuid.UUID]) -> list[uuid.UUID]:
        # 04 `uniqueItems: true`.
        return _unique_ids(value, "relevantUnitIds")


# PATCH-felter uden default i 04: fravær registreres via `model_fields_set`.
_ABSENT: Any = None


class MitigatingActionUpdateIn(BaseModel):
    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    # Felterne er ikke nullable i 04: eksplicit null afvises af typen (422).
    description: NonEmptyText = Field(default=None, alias="description")  # type: ignore[assignment]
    responsible_user_id: uuid.UUID = Field(  # type: ignore[assignment]
        default=None, alias="responsibleUserId"
    )
    deadline: date = Field(default=None, alias="deadline")  # type: ignore[assignment]
    status: ActionStatusIO = Field(default=_ABSENT, alias="status")
    expected_effect: NonEmptyText = Field(  # type: ignore[assignment]
        default=None, alias="expectedEffect"
    )
    relevant_unit_ids: list[uuid.UUID] = Field(default=_ABSENT, alias="relevantUnitIds")


class MitigatingActionOut(_Out):
    id: uuid.UUID
    risk_id: uuid.UUID
    description: str
    responsible_user_id: uuid.UUID
    responsible_user: UserSummaryOut
    deadline: date
    status: ActionStatusIO
    expected_effect: str
    scope: ActionScopeIO
    local_unit_type: UnitTypeOut | None
    local_unit_id: uuid.UUID | None
    relevant_unit_ids: list[uuid.UUID]
    created_at: datetime
    updated_at: datetime
    version: int


class MitigatingActionListOut(_Out):
    items: list[MitigatingActionOut]
    meta: PageMetaOut


class FollowUpEntryIn(BaseModel):
    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    entry_type: FollowUpTypeIO = Field(alias="entryType")
    text: NonEmptyText = Field(alias="text")


class FollowUpEntryOut(_Out):
    id: uuid.UUID
    risk_id: uuid.UUID
    entry_type: FollowUpTypeIO
    text: str
    created_at: datetime
    created_by: UserSummaryOut


class FollowUpEntryListOut(_Out):
    items: list[FollowUpEntryOut]
    meta: PageMetaOut


class DocumentLinkIn(BaseModel):
    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    title: RiskTitle = Field(alias="title")
    # 04 `format: uri`; den egentlige HTTPS-validering sker i domænet (F7-07).
    url: NonEmptyText = Field(alias="url")
    document_type: Annotated[str, StringConstraints(max_length=100)] | None = Field(
        default=None, alias="documentType"
    )


class DocumentLinkOut(_Out):
    id: uuid.UUID
    risk_id: uuid.UUID
    title: str
    url: str
    document_type: str | None
    created_at: datetime
    created_by: UserSummaryOut


class DocumentLinkListOut(_Out):
    items: list[DocumentLinkOut]
    meta: PageMetaOut


class LinkedUnitAssessmentOut(_Out):
    """04 LinkedUnitAssessment (`additionalProperties: false`)."""

    status: Literal["NOT_ASSESSED", "ASSESSED"]
    unit: UnitRefOut
    assessment: AssessmentOut | None


# --------------------------------------------------------------------------- Fase 8: dashboard

AssessmentTypeIO = Literal["INHERENT", "RESIDUAL", "TARGET"]


class ColorCountOut(_Out):
    color: RiskColorIO
    count: int


class StatusCountOut(_Out):
    status: str
    count: int


class DashboardSummaryOut(_Out):
    unit: UnitRefOut
    risk_type: AssessmentTypeIO
    color_distribution: list[ColorCountOut]
    risk_status_distribution: list[StatusCountOut]
    action_status_distribution: list[StatusCountOut]
    overdue_actions: int
    upcoming_actions: int
    overdue_reviews: int
    upcoming_reviews: int


class MatrixRiskMarkerOut(_Out):
    risk_id: uuid.UUID
    risk_code: str
    title: str
    probability: int
    impact: int
    color: RiskColorIO


class DashboardMatrixOut(_Out):
    risk_type: AssessmentTypeIO
    matrix_version_id: uuid.UUID
    risks: list[MatrixRiskMarkerOut]


class DashboardActionItemOut(_Out):
    id: uuid.UUID
    risk_id: uuid.UUID
    risk_code: str
    description: str
    status: ActionStatusIO
    deadline: date
    is_overdue: bool
    responsible: UserSummaryOut | None = None


class DashboardActionListOut(_Out):
    items: list[DashboardActionItemOut]


class DashboardReviewItemOut(_Out):
    risk_id: uuid.UUID
    risk_code: str
    title: str
    next_review_date: date
    is_overdue: bool
    last_assessed_at: datetime | None = None


class DashboardReviewListOut(_Out):
    items: list[DashboardReviewItemOut]


# --------------------------------------------------------------------------- Fase 8: audit


class AuditEventOut(_Out):
    id: str
    actor: UserSummaryOut | None = None
    action: str
    object_type: str
    object_id: uuid.UUID
    before: dict[str, Any] | None = None
    after: dict[str, Any] | None = None
    occurred_at: datetime
    correlation_id: str
    unit_id: uuid.UUID | None = None


class AuditEventListOut(_Out):
    items: list[AuditEventOut]
    meta: PageMetaOut


# ---------------------------------------------------------------------------- Fase 9: import

RiskStatusIO = Literal["DRAFT", "OPEN", "MITIGATING", "ACCEPTED", "CLOSED"]


class ImportIssueOut(_Out):
    severity: Literal["WARNING", "ERROR"]
    sheet: str | None = None
    row: int | None = None
    column: str | None = None
    code: str
    message: str


class ImportPreviewRowOut(_Out):
    row_number: int
    import_reference: str | None = None
    title: str
    will_be_draft: bool
    status: RiskStatusIO | None = None
    objective_name: str | None = None
    category_name: str | None = None
    inherent_score: int | None = None
    residual_score: int | None = None
    target_score: int | None = None


class ImportPreviewOut(_Out):
    batch_id: uuid.UUID
    file_name: str
    content_hash: str
    risk_count: int
    action_count: int
    draft_count: int
    is_duplicate: bool
    can_confirm: bool
    issues: list[ImportIssueOut]
    unknown_objectives: list[str]
    unknown_categories: list[str]
    rows: list[ImportPreviewRowOut]
    expires_at: datetime


class CatalogResolutionIn(BaseModel):
    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    source_value: str = Field(alias="sourceValue")
    resolution: Literal["MAP_EXISTING", "CREATE_LOCAL"] = Field(alias="resolution")
    target_id: uuid.UUID | None = Field(default=None, alias="targetId")


class ImportConfirmIn(BaseModel):
    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    accept_duplicate: bool = Field(alias="acceptDuplicate")
    objective_resolutions: list[CatalogResolutionIn] = Field(alias="objectiveResolutions")
    category_resolutions: list[CatalogResolutionIn] = Field(alias="categoryResolutions")


class ImportResultOut(_Out):
    batch_id: uuid.UUID
    created_risk_count: int
    created_action_count: int
    draft_count: int


# ---------------------------------------------------------------------------- Fase 10: rapport


class ReportRequestIn(BaseModel):
    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    format: Literal["PDF", "PPTX"] = Field(alias="format")
    language: Language = Field(alias="language")
