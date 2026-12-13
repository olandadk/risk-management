"""Dashboard (04 tag Dashboard; UX-004).

`getDashboardSummary`, `getDashboardMatrix`, `listDashboardActionsDue`,
`listDashboardReviewsDue`. Kun læsning; tynde routere (CLAUDE.md §3).
"""

import uuid
from collections.abc import Mapping
from datetime import date
from enum import StrEnum
from typing import Annotated, Literal

from fastapi import APIRouter, Path, Query

from app.api.auth import IdentityDep
from app.api.dependencies import DashboardServiceDep
from app.api.v1.common import TenantHeader
from app.api.v1.risks import unit_ref_out, user_out
from app.api.v1.schemas import (
    AssessmentTypeIO,
    ColorCountOut,
    DashboardActionItemOut,
    DashboardActionListOut,
    DashboardMatrixOut,
    DashboardReviewItemOut,
    DashboardReviewListOut,
    DashboardSummaryOut,
    MatrixRiskMarkerOut,
    StatusCountOut,
)
from app.api.v1.units import DB_UNIT_TYPE
from app.application.dashboard import dashboard_today
from app.domain.dashboard import (
    ACTION_STATUS_ORDER,
    COLOR_ORDER,
    RISK_STATUS_ORDER,
    fill_counts,
    is_overdue,
)
from app.infrastructure.db.enums import AssessmentType
from app.infrastructure.db.repositories.units import UnitRefRecord

router = APIRouter(tags=["Dashboard"])

UnitTypePath = Annotated[Literal["PROGRAM", "PROJECT"], Path(alias="unitType")]
UnitIdPath = Annotated[uuid.UUID, Path(alias="unitId")]
RiskTypeQuery = Annotated[AssessmentTypeIO, Query(alias="riskType")]


def _upper[E: StrEnum](values: Mapping[E, int]) -> dict[str, int]:
    """DB-enumværdier (fx `in_progress`) → 04-værdier (`IN_PROGRESS`)."""
    return {key.value.upper(): count for key, count in values.items()}


@router.get(
    "/units/{unitType}/{unitId}/dashboard/summary",
    operation_id="getDashboardSummary",
    response_model=DashboardSummaryOut,
)
async def get_dashboard_summary(
    unit_type: UnitTypePath,
    unit_id: UnitIdPath,
    x_tenant_id: TenantHeader,
    identity: IdentityDep,
    service: DashboardServiceDep,
    risk_type: RiskTypeQuery = "RESIDUAL",
) -> DashboardSummaryOut:
    record = await service.summary(
        identity,
        x_tenant_id,
        DB_UNIT_TYPE[unit_type],
        unit_id,
        AssessmentType(risk_type.lower()),
    )
    unit = record.unit
    return DashboardSummaryOut(
        unit=unit_ref_out(UnitRefRecord(unit.id, unit.unit_type, unit.code, unit.name)),
        risk_type=risk_type,
        color_distribution=[
            ColorCountOut(color=color, count=count)  # type: ignore[arg-type]
            for color, count in fill_counts(COLOR_ORDER, _upper(record.color_counts))
        ],
        risk_status_distribution=[
            StatusCountOut(status=status, count=count)
            for status, count in fill_counts(RISK_STATUS_ORDER, _upper(record.risk_status_counts))
        ],
        action_status_distribution=[
            StatusCountOut(status=status, count=count)
            for status, count in fill_counts(
                ACTION_STATUS_ORDER, _upper(record.action_status_counts)
            )
        ],
        overdue_actions=record.overdue_actions,
        upcoming_actions=record.upcoming_actions,
        overdue_reviews=record.overdue_reviews,
        upcoming_reviews=record.upcoming_reviews,
    )


@router.get(
    "/units/{unitType}/{unitId}/dashboard/matrix",
    operation_id="getDashboardMatrix",
    response_model=DashboardMatrixOut,
)
async def get_dashboard_matrix(
    unit_type: UnitTypePath,
    unit_id: UnitIdPath,
    risk_type: RiskTypeQuery,
    x_tenant_id: TenantHeader,
    identity: IdentityDep,
    service: DashboardServiceDep,
) -> DashboardMatrixOut:
    record = await service.matrix(
        identity, x_tenant_id, DB_UNIT_TYPE[unit_type], unit_id, AssessmentType(risk_type.lower())
    )
    return DashboardMatrixOut(
        risk_type=risk_type,
        matrix_version_id=record.matrix_version_id,
        risks=[
            MatrixRiskMarkerOut(
                risk_id=m.risk_id,
                risk_code=m.business_id,
                title=m.title,
                probability=m.probability,
                impact=m.impact,
                color=m.current_zone.value.upper(),  # type: ignore[arg-type]
            )
            for m in record.markers
        ],
    )


@router.get(
    "/units/{unitType}/{unitId}/dashboard/actions-due",
    operation_id="listDashboardActionsDue",
    response_model=DashboardActionListOut,
)
async def list_dashboard_actions_due(
    unit_type: UnitTypePath,
    unit_id: UnitIdPath,
    x_tenant_id: TenantHeader,
    identity: IdentityDep,
    service: DashboardServiceDep,
) -> DashboardActionListOut:
    items = await service.actions_due(identity, x_tenant_id, DB_UNIT_TYPE[unit_type], unit_id)
    today: date = dashboard_today().date()
    return DashboardActionListOut(
        items=[
            DashboardActionItemOut(
                id=a.id,
                risk_id=a.risk_id,
                risk_code=a.business_id,
                description=a.description,
                status=a.status.value.upper(),  # type: ignore[arg-type]
                deadline=a.deadline,
                is_overdue=is_overdue(a.deadline, today),
                responsible=user_out(a.responsible) if a.responsible else None,
            )
            for a in items
        ]
    )


@router.get(
    "/units/{unitType}/{unitId}/dashboard/reviews-due",
    operation_id="listDashboardReviewsDue",
    response_model=DashboardReviewListOut,
)
async def list_dashboard_reviews_due(
    unit_type: UnitTypePath,
    unit_id: UnitIdPath,
    x_tenant_id: TenantHeader,
    identity: IdentityDep,
    service: DashboardServiceDep,
) -> DashboardReviewListOut:
    items = await service.reviews_due(identity, x_tenant_id, DB_UNIT_TYPE[unit_type], unit_id)
    today: date = dashboard_today().date()
    return DashboardReviewListOut(
        items=[
            DashboardReviewItemOut(
                risk_id=r.risk_id,
                risk_code=r.business_id,
                title=r.title,
                next_review_date=r.next_review_date,
                is_overdue=is_overdue(r.next_review_date, today),
                last_assessed_at=r.last_assessed_at,
            )
            for r in items
        ]
    )
