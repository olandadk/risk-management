"""Rapporter (04 tag Reports; UX-015). Tynd router (CLAUDE.md §3).

`createRiskReport` returnerer PDF eller redigerbar PPTX direkte i HTTP-svaret med korrekt
`Content-Type` og `Content-Disposition` (03 »Synchronous export«, SYNC-001).
"""

import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Path
from fastapi.responses import Response

from app.api.auth import IdentityDep
from app.api.dependencies import ReportServiceDep
from app.api.rate_limit import limit_reports
from app.api.v1.common import IdempotencyKeyHeader, TenantHeader, idempotent_request
from app.api.v1.schemas import ReportRequestIn
from app.api.v1.units import DB_UNIT_TYPE
from app.domain.reports import MEDIA_TYPES, ReportFormat

router = APIRouter(tags=["Reports"])

UnitTypePath = Annotated[Literal["PROGRAM", "PROJECT"], Path(alias="unitType")]
UnitIdPath = Annotated[uuid.UUID, Path(alias="unitId")]


@router.post(
    "/units/{unitType}/{unitId}/reports",
    operation_id="createRiskReport",
    dependencies=[Depends(limit_reports)],
    response_class=Response,
    responses={200: {"content": {media: {} for media in MEDIA_TYPES.values()}}},
)
async def create_risk_report(
    identity: IdentityDep,
    service: ReportServiceDep,
    tenant_id: TenantHeader,
    unit_type: UnitTypePath,
    unit_id: UnitIdPath,
    idempotency_key: IdempotencyKeyHeader,
    body: ReportRequestIn,
) -> Response:
    report = await service.generate(
        identity,
        tenant_id,
        DB_UNIT_TYPE[unit_type],
        unit_id,
        idempotent_request(
            idempotency_key,
            "createRiskReport",
            {"unitType": unit_type, "unitId": str(unit_id)},
            body,
        ),
        ReportFormat(body.format),
        body.language,
    )
    return Response(
        content=report.content,
        media_type=report.media_type,
        headers={"Content-Disposition": report.content_disposition, "Cache-Control": "no-store"},
    )
