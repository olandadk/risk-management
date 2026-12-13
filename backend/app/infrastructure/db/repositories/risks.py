"""Risici (02 `risks`, `risk_unit_links`, `unit_risk_counters`) og aktuelle vurderingsværdier.

Risk ID (`business_id`) tildeles altid af triggeren `assign_risk_business_id()` (RSK-021).
Aktuel farve slås op i cellen for enhedens aktuelt gældende matrix via den rettede funktion
`effective_matrix_version_id()` – ikke via viewet `v_effective_matrix_versions` (F6-10).
`version` = `row_version` (ADR-0001).
"""

import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    ColumnElement,
    Select,
    and_,
    case,
    delete,
    exists,
    func,
    insert,
    literal,
    or_,
    select,
    text,
    tuple_,
)
from sqlalchemy.orm import aliased

from app.domain.risks import NULL_REVIEW_SENTINEL, NULL_SCORE_SENTINEL, RegisterSort
from app.infrastructure.db.enums import AssessmentType, RiskStatus, RiskZone, UnitType, UserStatus
from app.infrastructure.db.models import (
    ActionUnitLink,
    MatrixCell,
    MitigatingAction,
    OrganizationalUnit,
    Risk,
    RiskAssessment,
    RiskAssessmentValue,
    RiskCategory,
    RiskObjective,
    RiskUnitLink,
    UnitMembership,
    User,
)
from app.infrastructure.db.models._common import UUID_TYPE
from app.infrastructure.db.repositories.catalogs import CatalogItemRecord
from app.infrastructure.db.repositories.units import UnitRefRecord
from app.infrastructure.db.repository import CasResult, TenantRepository
from app.infrastructure.db.tenant_session import TenantSession

_UPDATABLE = frozenset(
    {
        "title",
        "risk_event",
        "cause",
        "consequence",
        "risk_objective_id",
        "risk_category_id",
        "owner_user_id",
        "owner_unit_id",
        "next_review_date",
        "status",
        "closed_at",
        "closure_reason",
        "deleted_at",
        "deleted_by",
        "updated_by",
    }
)

_STATUS_RANK = {
    RiskStatus.DRAFT: 0,
    RiskStatus.OPEN: 1,
    RiskStatus.MITIGATING: 2,
    RiskStatus.ACCEPTED: 3,
    RiskStatus.CLOSED: 4,
}


def reportable_risk_criteria() -> list[ColumnElement[bool]]:
    """F6-15 (RSK-005, DEL-003): kladder og soft-deletede risici indgår aldrig i dashboard,
    matrix, fordelinger eller standardrapport. Fase 8/10 skal genbruge dette kriterium."""
    return [Risk.deleted_at.is_(None), Risk.status != RiskStatus.DRAFT]


def effective_matrix_version(tenant_col: Any, unit_col: Any) -> ColumnElement[uuid.UUID]:
    return func.effective_matrix_version_id(tenant_col, unit_col, type_=UUID_TYPE)


@dataclass(frozen=True, slots=True)
class UserRecord:
    id: uuid.UUID
    display_name: str
    email: str | None
    is_active: bool


@dataclass(frozen=True, slots=True)
class RatingRecord:
    probability: int
    impact: int
    score: int
    rationale: str
    saved_zone: RiskZone
    # None, hvis enheden ikke har en gældende matrix (kan ikke ske efter F5-01-instantiering).
    current_zone: RiskZone | None


@dataclass(frozen=True, slots=True)
class CurrentAssessmentRecord:
    assessment_id: uuid.UUID
    unit_id: uuid.UUID
    version_no: int
    assessed_at: datetime
    values: Mapping[AssessmentType, RatingRecord]


@dataclass(frozen=True, slots=True)
class LinkRecord:
    id: uuid.UUID
    unit: UnitRefRecord
    linked_at: datetime


@dataclass(frozen=True, slots=True)
class RiskRecord:
    id: uuid.UUID
    business_id: str
    title: str
    status: RiskStatus
    origin_unit_id: uuid.UUID
    owner_unit: UnitRefRecord
    owner_unit_is_active: bool
    objective: CatalogItemRecord | None
    category: CatalogItemRecord | None
    owner: UserRecord | None
    risk_event: str | None
    cause: str | None
    consequence: str | None
    next_review_date: date | None
    closed_at: datetime | None
    closure_reason: str | None
    deleted_at: datetime | None
    created_at: datetime
    updated_at: datetime
    version: int
    # F6-11 (UX-016): hvem flyttede risikoen til papirkurven (risks.deleted_by).
    deleted_by: UserRecord | None = None
    current: CurrentAssessmentRecord | None = None
    linked_units: Sequence[LinkRecord] = field(default_factory=tuple)

    @property
    def is_deleted(self) -> bool:
        return self.deleted_at is not None


@dataclass(frozen=True, slots=True)
class NewRisk:
    owner_unit_id: uuid.UUID
    title: str
    risk_event: str
    cause: str | None
    consequence: str | None
    risk_objective_id: uuid.UUID | None
    risk_category_id: uuid.UUID | None
    owner_user_id: uuid.UUID | None
    next_review_date: date | None


_Obj = aliased(RiskObjective, name="obj")
_Cat = aliased(RiskCategory, name="cat")
_ObjUnit = aliased(OrganizationalUnit, name="obj_unit")
_CatUnit = aliased(OrganizationalUnit, name="cat_unit")
_Owner = aliased(User, name="owner_user")
_DeletedBy = aliased(User, name="deleted_by_user")
_OwnerUnit = aliased(OrganizationalUnit, name="owner_unit")


def _catalog(row: Any, prefix: str, unit_type: Any, *, category: bool) -> CatalogItemRecord | None:
    item_id = getattr(row, f"{prefix}_id")
    if item_id is None:
        return None
    return CatalogItemRecord(
        id=item_id,
        unit_id=getattr(row, f"{prefix}_unit_id"),
        unit_type=UnitType(unit_type) if unit_type is not None else None,
        name=getattr(row, f"{prefix}_name"),
        normalized_name=getattr(row, f"{prefix}_normalized_name"),
        description=getattr(row, f"{prefix}_description"),
        is_active=getattr(row, f"{prefix}_is_active"),
        version=int(getattr(row, f"{prefix}_row_version")),
        parent_category_id=row.cat_parent_category_id if category else None,
        code=row.cat_code if category else None,
    )


def residual_score_expr() -> ColumnElement[int]:
    """Ejerenhedens aktuelle Residual-score (F6-08/F6-09) som korreleret subquery."""
    a = aliased(RiskAssessment, name="ra_sort")
    v = aliased(RiskAssessmentValue, name="rv_sort")
    return (
        select(v.score)
        .join(a, (a.tenant_id == v.tenant_id) & (a.id == v.assessment_id))
        .where(
            a.tenant_id == Risk.tenant_id,
            a.risk_id == Risk.id,
            a.unit_id == Risk.owner_unit_id,
            v.assessment_type == AssessmentType.RESIDUAL,
        )
        .order_by(a.version_no.desc())
        .limit(1)
        .correlate(Risk)
        .scalar_subquery()
    )


def register_sort_expr(sort: RegisterSort) -> Any:
    """Ikke-NULL sorteringsnøgle pr. 04 `sort` (F6-08)."""
    match sort:
        case RegisterSort.RISK_CODE:
            return Risk.business_id
        case RegisterSort.TITLE:
            return func.lower(Risk.title)
        case RegisterSort.STATUS:
            return case(
                *((Risk.status == status, rank) for status, rank in _STATUS_RANK.items()),
                else_=99,
            )
        case RegisterSort.RESIDUAL_SCORE:
            return func.coalesce(residual_score_expr(), NULL_SCORE_SENTINEL)
        case RegisterSort.NEXT_REVIEW_DATE:
            return func.coalesce(Risk.next_review_date, literal(NULL_REVIEW_SENTINEL))
        case RegisterSort.UPDATED_AT:
            return Risk.updated_at


def _escape_like(term: str) -> str:
    return term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class RiskRepository:
    def __init__(self, tx: TenantSession) -> None:
        self._tx = tx
        self._base = TenantRepository(tx, Risk)

    @property
    def _tenant_id(self) -> uuid.UUID:
        return self._tx.scope.tenant_id

    # ------------------------------------------------------------------ læsning

    def _select(self) -> Select[Any]:
        r = Risk
        return (
            select(
                r.id,
                r.business_id,
                r.title,
                r.status,
                r.origin_unit_id,
                r.risk_event,
                r.cause,
                r.consequence,
                r.next_review_date,
                r.closed_at,
                r.closure_reason,
                r.deleted_at,
                r.created_at,
                r.updated_at,
                r.row_version,
                _OwnerUnit.id.label("unit_id"),
                _OwnerUnit.unit_type.label("unit_type"),
                _OwnerUnit.code.label("unit_code"),
                _OwnerUnit.name.label("unit_name"),
                _OwnerUnit.is_active.label("unit_is_active"),
                _Obj.id.label("obj_id"),
                _Obj.unit_id.label("obj_unit_id"),
                _ObjUnit.unit_type.label("obj_unit_type"),
                _Obj.name.label("obj_name"),
                _Obj.normalized_name.label("obj_normalized_name"),
                _Obj.description.label("obj_description"),
                _Obj.is_active.label("obj_is_active"),
                _Obj.row_version.label("obj_row_version"),
                _Cat.id.label("cat_id"),
                _Cat.unit_id.label("cat_unit_id"),
                _CatUnit.unit_type.label("cat_unit_type"),
                _Cat.name.label("cat_name"),
                _Cat.normalized_name.label("cat_normalized_name"),
                _Cat.description.label("cat_description"),
                _Cat.is_active.label("cat_is_active"),
                _Cat.row_version.label("cat_row_version"),
                _Cat.parent_category_id.label("cat_parent_category_id"),
                _Cat.code.label("cat_code"),
                _Owner.id.label("owner_id"),
                _Owner.display_name.label("owner_display_name"),
                _Owner.email.label("owner_email"),
                _Owner.status.label("owner_status"),
                _DeletedBy.id.label("deleted_by_id"),
                _DeletedBy.display_name.label("deleted_by_display_name"),
                _DeletedBy.email.label("deleted_by_email"),
                _DeletedBy.status.label("deleted_by_status"),
            )
            .join(
                _OwnerUnit,
                (_OwnerUnit.tenant_id == r.tenant_id) & (_OwnerUnit.id == r.owner_unit_id),
            )
            .outerjoin(_Obj, (_Obj.tenant_id == r.tenant_id) & (_Obj.id == r.risk_objective_id))
            .outerjoin(
                _ObjUnit, (_ObjUnit.tenant_id == _Obj.tenant_id) & (_ObjUnit.id == _Obj.unit_id)
            )
            .outerjoin(_Cat, (_Cat.tenant_id == r.tenant_id) & (_Cat.id == r.risk_category_id))
            .outerjoin(
                _CatUnit, (_CatUnit.tenant_id == _Cat.tenant_id) & (_CatUnit.id == _Cat.unit_id)
            )
            .outerjoin(_Owner, (_Owner.tenant_id == r.tenant_id) & (_Owner.id == r.owner_user_id))
            .outerjoin(
                _DeletedBy, (_DeletedBy.tenant_id == r.tenant_id) & (_DeletedBy.id == r.deleted_by)
            )
            .where(r.tenant_id == self._tenant_id)
        )

    @staticmethod
    def _user(row: Any, prefix: str) -> UserRecord | None:
        user_id = getattr(row, f"{prefix}_id")
        if user_id is None:
            return None
        return UserRecord(
            id=user_id,
            display_name=getattr(row, f"{prefix}_display_name"),
            email=getattr(row, f"{prefix}_email"),
            is_active=UserStatus(getattr(row, f"{prefix}_status")) == UserStatus.ACTIVE,
        )

    @classmethod
    def _record(cls, row: Any) -> RiskRecord:
        owner = cls._user(row, "owner")
        return RiskRecord(
            id=row.id,
            business_id=row.business_id,
            title=row.title,
            status=RiskStatus(row.status),
            origin_unit_id=row.origin_unit_id,
            owner_unit=UnitRefRecord(
                id=row.unit_id,
                unit_type=UnitType(row.unit_type),
                code=row.unit_code,
                name=row.unit_name,
            ),
            owner_unit_is_active=row.unit_is_active,
            objective=_catalog(row, "obj", row.obj_unit_type, category=False),
            category=_catalog(row, "cat", row.cat_unit_type, category=True),
            owner=owner,
            risk_event=row.risk_event,
            cause=row.cause,
            consequence=row.consequence,
            next_review_date=row.next_review_date,
            closed_at=row.closed_at,
            closure_reason=row.closure_reason,
            deleted_at=row.deleted_at,
            deleted_by=cls._user(row, "deleted_by"),
            created_at=row.created_at,
            updated_at=row.updated_at,
            version=int(row.row_version),
        )

    async def _with_current(self, records: list[RiskRecord]) -> list[RiskRecord]:
        if not records:
            return records
        current = await self.current_assessments([(r.id, r.owner_unit.id) for r in records])
        return [_replace(r, current=current.get((r.id, r.owner_unit.id))) for r in records]

    async def get(self, risk_id: uuid.UUID, *, with_links: bool = False) -> RiskRecord | None:
        """Risikoen inkl. soft-deletede (F6-05) med ejerens aktuelle vurdering (F6-09)."""
        row = (await self._tx.session.execute(self._select().where(Risk.id == risk_id))).first()
        if row is None:
            return None
        (record,) = await self._with_current([self._record(row)])
        if with_links:
            record = _replace(record, linked_units=await self.links(risk_id))
        return record

    async def lock(self, risk_id: uuid.UUID) -> None:
        """Serialisér livscyklusændringer for én risiko i transaktionen (FOR UPDATE)."""
        await self._tx.session.execute(
            select(Risk.id)
            .where(Risk.tenant_id == self._tenant_id, Risk.id == risk_id)
            .with_for_update()
        )

    async def links(self, risk_id: uuid.UUID) -> list[LinkRecord]:
        u = OrganizationalUnit
        rows = (
            await self._tx.session.execute(
                select(
                    RiskUnitLink.id,
                    RiskUnitLink.linked_at,
                    u.id.label("uid"),
                    u.unit_type,
                    u.code,
                    u.name,
                )
                .join(u, (u.tenant_id == RiskUnitLink.tenant_id) & (u.id == RiskUnitLink.unit_id))
                .where(RiskUnitLink.tenant_id == self._tenant_id, RiskUnitLink.risk_id == risk_id)
                .order_by(u.code, u.id)
            )
        ).all()
        return [
            LinkRecord(
                id=row.id,
                unit=UnitRefRecord(
                    id=row.uid, unit_type=UnitType(row.unit_type), code=row.code, name=row.name
                ),
                linked_at=row.linked_at,
            )
            for row in rows
        ]

    async def linked_unit_ids(self, risk_id: uuid.UUID) -> set[uuid.UUID]:
        rows = await self._tx.session.scalars(
            select(RiskUnitLink.unit_id).where(
                RiskUnitLink.tenant_id == self._tenant_id, RiskUnitLink.risk_id == risk_id
            )
        )
        return set(rows)

    async def list_owned(
        self,
        unit_id: uuid.UUID,
        *,
        search: str | None,
        status: RiskStatus | None,
        sort: RegisterSort,
        descending: bool,
        limit: int,
        after: tuple[Any, str, uuid.UUID] | None,
    ) -> list[tuple[RiskRecord, Any]]:
        """REG-001–REG-007, REG-009: ejede, ikke-slettede risici inkl. kladder og lukkede."""
        return await self._register(
            Risk.owner_unit_id == unit_id,
            search=search,
            status=status,
            sort=sort,
            descending=descending,
            limit=limit,
            after=after,
        )

    async def list_linked(
        self,
        unit_id: uuid.UUID,
        *,
        search: str | None,
        status: RiskStatus | None,
        sort: RegisterSort,
        descending: bool,
        limit: int,
        after: tuple[Any, str, uuid.UUID] | None,
    ) -> list[tuple[RiskRecord, Any]]:
        """LNK-011/UX-006 (F7-10): ikke-slettede risici, som enheden er tilknyttet, men ikke ejer.

        Vurderingsfelterne er ejerens (F6-09); risikoen tælles kun hos ejeren (LNK-006).
        """
        linked = exists().where(
            RiskUnitLink.tenant_id == Risk.tenant_id,
            RiskUnitLink.risk_id == Risk.id,
            RiskUnitLink.unit_id == unit_id,
        )
        return await self._register(
            linked,
            search=search,
            status=status,
            sort=sort,
            descending=descending,
            limit=limit,
            after=after,
        )

    async def _register(
        self,
        scope: ColumnElement[bool],
        *,
        search: str | None,
        status: RiskStatus | None,
        sort: RegisterSort,
        descending: bool,
        limit: int,
        after: tuple[Any, str, uuid.UUID] | None,
    ) -> list[tuple[RiskRecord, Any]]:
        key = register_sort_expr(sort)
        stmt = self._select().add_columns(key.label("sort_key"))
        stmt = stmt.where(scope, Risk.deleted_at.is_(None))
        if status is not None:
            stmt = stmt.where(Risk.status == status)
        if search:
            pattern = f"%{_escape_like(search.strip())}%"
            stmt = stmt.where(
                or_(
                    *(
                        col.ilike(pattern, escape="\\")
                        for col in (
                            Risk.business_id,
                            Risk.title,
                            Risk.risk_event,
                            Risk.cause,
                            Risk.consequence,
                        )
                    )
                )
            )
        order = (key, Risk.business_id, Risk.id)
        if after is not None:
            cursor = tuple_(literal(after[0]), literal(after[1]), literal(after[2]))
            stmt = stmt.where(tuple_(*order) < cursor if descending else tuple_(*order) > cursor)
        stmt = stmt.order_by(*(c.desc() if descending else c.asc() for c in order))
        rows = (await self._tx.session.execute(stmt.limit(limit + 1))).all()
        records = await self._with_current([self._record(r) for r in rows])
        return list(zip(records, [r.sort_key for r in rows], strict=True))

    async def list_deleted(
        self, unit_id: uuid.UUID, limit: int, after: tuple[datetime, uuid.UUID] | None
    ) -> list[RiskRecord]:
        """REG-007/UX-016: soft-deletede risici ejet af enheden, nyeste sletning først."""
        stmt = self._select().where(Risk.owner_unit_id == unit_id, Risk.deleted_at.is_not(None))
        if after is not None:
            stmt = stmt.where(
                tuple_(Risk.deleted_at, Risk.id) < tuple_(literal(after[0]), literal(after[1]))
            )
        stmt = stmt.order_by(Risk.deleted_at.desc(), Risk.id.desc()).limit(limit + 1)
        rows = (await self._tx.session.execute(stmt)).all()
        return await self._with_current([self._record(r) for r in rows])

    async def current_assessments(
        self, pairs: Sequence[tuple[uuid.UUID, uuid.UUID]]
    ) -> dict[tuple[uuid.UUID, uuid.UUID], CurrentAssessmentRecord]:
        """Seneste gemte vurdering pr. (risiko, enhed) med gemt og aktuel zone (MAT-021/023)."""
        if not pairs:
            return {}
        a = RiskAssessment
        latest = (
            select(a.id, a.tenant_id, a.risk_id, a.unit_id, a.version_no, a.assessed_at)
            .where(
                a.tenant_id == self._tenant_id,
                tuple_(a.risk_id, a.unit_id).in_(
                    [tuple_(literal(r), literal(u)) for r, u in pairs]
                ),
            )
            .distinct(a.risk_id, a.unit_id)
            .order_by(a.risk_id, a.unit_id, a.version_no.desc())
            .subquery("latest")
        )
        rows = (await self._tx.session.execute(_values_select(latest))).all()
        grouped: dict[tuple[uuid.UUID, uuid.UUID], CurrentAssessmentRecord] = {}
        for row in rows:
            key = (row.risk_id, row.unit_id)
            existing = grouped.get(key)
            values = dict(existing.values) if existing else {}
            values[AssessmentType(row.assessment_type)] = _rating(row)
            grouped[key] = CurrentAssessmentRecord(
                assessment_id=row.id,
                unit_id=row.unit_id,
                version_no=row.version_no,
                assessed_at=row.assessed_at,
                values=values,
            )
        return grouped

    # ------------------------------------------------------------------ tilknytninger (Fase 7)

    async def get_link(self, risk_id: uuid.UUID, link_id: uuid.UUID) -> LinkRecord | None:
        return next((link for link in await self.links(risk_id) if link.id == link_id), None)

    async def create_link(
        self, risk_id: uuid.UUID, unit_id: uuid.UUID, actor_user_id: uuid.UUID
    ) -> uuid.UUID:
        """LNK-002: ny tilknytning. `validate_risk_unit_link` afviser ejeren (sidste værn)."""
        stmt = (
            insert(RiskUnitLink)
            .values(
                tenant_id=self._tenant_id,
                risk_id=risk_id,
                unit_id=unit_id,
                linked_by=actor_user_id,
            )
            .returning(RiskUnitLink.id)
        )
        return (await self._tx.session.execute(stmt)).scalar_one()

    async def delete_link(self, risk_id: uuid.UUID, unit_id: uuid.UUID) -> None:
        """F7-03: fjern tilknytningen og fælles handlingers relevans for enheden.

        Gemte vurderinger, lokale handlinger og historik bevares uændret.
        """
        common_actions = select(MitigatingAction.id).where(
            MitigatingAction.tenant_id == self._tenant_id,
            MitigatingAction.risk_id == risk_id,
        )
        await self._tx.session.execute(
            delete(ActionUnitLink).where(
                ActionUnitLink.tenant_id == self._tenant_id,
                ActionUnitLink.unit_id == unit_id,
                ActionUnitLink.action_id.in_(common_actions),
            )
        )
        await self._tx.session.execute(
            delete(RiskUnitLink).where(
                RiskUnitLink.tenant_id == self._tenant_id,
                RiskUnitLink.risk_id == risk_id,
                RiskUnitLink.unit_id == unit_id,
            )
        )

    # ------------------------------------------------------------------ validering

    async def active_member(self, unit_id: uuid.UUID, user_id: uuid.UUID) -> bool:
        """F6-07: aktiv bruger med aktivt medlemskab af enheden."""
        stmt = (
            select(UnitMembership.user_id)
            .join(
                User,
                (User.tenant_id == UnitMembership.tenant_id) & (User.id == UnitMembership.user_id),
            )
            .where(
                UnitMembership.tenant_id == self._tenant_id,
                UnitMembership.unit_id == unit_id,
                UnitMembership.user_id == user_id,
                UnitMembership.is_active.is_(True),
                User.status == UserStatus.ACTIVE,
            )
        )
        return (await self._tx.session.scalar(stmt)) is not None

    # ------------------------------------------------------------------ skrivning

    async def create(self, risk: NewRisk, actor_user_id: uuid.UUID) -> uuid.UUID:
        """Ny kladde. Risk ID tildeles af triggeren under rækkelås på tælleren (RSK-021)."""
        stmt = (
            insert(Risk)
            .values(
                tenant_id=self._tenant_id,
                origin_unit_id=risk.owner_unit_id,
                owner_unit_id=risk.owner_unit_id,
                title=risk.title,
                risk_event=risk.risk_event,
                cause=risk.cause,
                consequence=risk.consequence,
                risk_objective_id=risk.risk_objective_id,
                risk_category_id=risk.risk_category_id,
                owner_user_id=risk.owner_user_id,
                next_review_date=risk.next_review_date,
                created_by=actor_user_id,
                updated_by=actor_user_id,
            )
            .returning(Risk.id)
        )
        return (await self._tx.session.execute(stmt)).scalar_one()

    async def set_status_reason(self, reason: str | None) -> None:
        """04 RiskStatusChange.reason → transaktionslokal `app.status_reason`.

        Læses af `record_risk_history()` ved statusskift i samme transaktion.
        """
        await self._tx.session.execute(
            text("SELECT set_config('app.status_reason', :reason, true)"),
            {"reason": reason or ""},
        )

    async def update_if_version(
        self, risk_id: uuid.UUID, expected_version: int, values: Mapping[str, Any]
    ) -> CasResult:
        forbidden = set(values) - _UPDATABLE
        if forbidden:
            raise ValueError(f"Kolonner kan ikke opdateres: {sorted(forbidden)}")
        return await self._base.update_if_version(risk_id, expected_version, values)


def _rating(row: Any) -> RatingRecord:
    return RatingRecord(
        probability=row.probability,
        impact=row.impact,
        score=row.score,
        rationale=row.rationale,
        saved_zone=RiskZone(row.zone),
        current_zone=RiskZone(row.current_zone) if row.current_zone is not None else None,
    )


def _values_select(assessments: Any) -> Select[Any]:
    """Værdier for en (sub)query af vurderinger + aktuel zone i enhedens gældende matrix."""
    v = RiskAssessmentValue
    cell = aliased(MatrixCell, name="current_cell")
    return (
        select(
            assessments.c.id,
            assessments.c.risk_id,
            assessments.c.unit_id,
            assessments.c.version_no,
            assessments.c.assessed_at,
            v.assessment_type,
            v.probability,
            v.impact,
            v.score,
            v.zone,
            v.rationale,
            cell.zone.label("current_zone"),
        )
        .join(v, (v.tenant_id == assessments.c.tenant_id) & (v.assessment_id == assessments.c.id))
        .outerjoin(
            cell,
            and_(
                cell.tenant_id == assessments.c.tenant_id,
                cell.matrix_version_id
                == effective_matrix_version(assessments.c.tenant_id, assessments.c.unit_id),
                cell.probability == v.probability,
                cell.impact == v.impact,
            ),
        )
    )


def values_select(assessments: Any) -> Select[Any]:
    return _values_select(assessments)


def rating_from_row(row: Any) -> RatingRecord:
    return _rating(row)


def _replace(record: RiskRecord, **changes: Any) -> RiskRecord:
    return replace(record, **changes)
