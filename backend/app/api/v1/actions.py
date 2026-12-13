"""Mitigerende handlinger (04 tag Actions): `listMitigatingActions`, `createMitigatingAction`,
`updateMitigatingAction`. Tynde routere uden ORM-adgang (CLAUDE.md §3).
"""

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Path
from fastapi.responses import JSONResponse

from app.api.auth import IdentityDep
from app.api.dependencies import ActionServiceDep
from app.api.headers import parse_if_match
from app.api.v1.common import (
    DEFAULT_PAGE_LIMIT,
    CursorQuery,
    IdempotencyKeyHeader,
    IfMatchHeader,
    LimitQuery,
    TenantHeader,
    idempotent_request,
    mutation_response,
    require_properties,
)
from app.api.v1.risks import user_out
from app.api.v1.schemas import (
    MitigatingActionIn,
    MitigatingActionListOut,
    MitigatingActionOut,
    MitigatingActionUpdateIn,
    PageMetaOut,
)
from app.api.v1.units import API_UNIT_TYPE, DB_UNIT_TYPE
from app.application.actions import ActionChanges, ActionInput, api_action_status
from app.domain.actions import Scope, Status
from app.infrastructure.db.repositories.actions import ActionRecord

router = APIRouter(tags=["Actions"])

RiskIdPath = Annotated[uuid.UUID, Path(alias="riskId")]
ActionIdPath = Annotated[uuid.UUID, Path(alias="actionId")]


def to_action_out(action: ActionRecord) -> MitigatingActionOut:
    local = action.local_unit
    return MitigatingActionOut(
        id=action.id,
        risk_id=action.risk_id,
        description=action.description,
        responsible_user_id=action.responsible.id,
        responsible_user=user_out(action.responsible),
        deadline=action.deadline,
        status=api_action_status(action.status).value,
        expected_effect=action.expected_effect,
        scope=action.scope.value.upper(),  # type: ignore[arg-type]
        local_unit_type=API_UNIT_TYPE[local.unit_type] if local else None,  # type: ignore[arg-type]
        local_unit_id=local.id if local else None,
        relevant_unit_ids=list(action.relevant_unit_ids),
        created_at=action.created_at,
        updated_at=action.updated_at,
        version=action.version,
    )


def _action_body(action: ActionRecord) -> dict[str, Any]:
    return to_action_out(action).model_dump(mode="json", by_alias=True)


@router.get(
    "/risks/{riskId}/actions",
    operation_id="listMitigatingActions",
    response_model=MitigatingActionListOut,
)
async def list_mitigating_actions(
    risk_id: RiskIdPath,
    x_tenant_id: TenantHeader,
    identity: IdentityDep,
    service: ActionServiceDep,
    limit: LimitQuery = DEFAULT_PAGE_LIMIT,
    cursor: CursorQuery = None,
) -> MitigatingActionListOut:
    page = await service.list(identity, x_tenant_id, risk_id, limit, cursor)
    return MitigatingActionListOut(
        items=[to_action_out(a) for a in page.items],
        meta=PageMetaOut(limit=page.limit, next_cursor=page.next_cursor, has_more=page.has_more),
    )


@router.post(
    "/risks/{riskId}/actions",
    operation_id="createMitigatingAction",
    status_code=201,
    response_model=MitigatingActionOut,
    response_class=JSONResponse,
)
async def create_mitigating_action(
    risk_id: RiskIdPath,
    x_tenant_id: TenantHeader,
    idempotency_key: IdempotencyKeyHeader,
    body: MitigatingActionIn,
    identity: IdentityDep,
    service: ActionServiceDep,
) -> JSONResponse:
    result = await service.create(
        identity,
        x_tenant_id,
        risk_id,
        idempotent_request(
            idempotency_key, "createMitigatingAction", {"riskId": str(risk_id)}, body
        ),
        ActionInput(
            description=body.description,
            responsible_user_id=body.responsible_user_id,
            deadline=body.deadline,
            status=Status(body.status),
            expected_effect=body.expected_effect,
            scope=Scope(body.scope),
            local_unit_type=DB_UNIT_TYPE[body.local_unit_type] if body.local_unit_type else None,
            local_unit_id=body.local_unit_id,
            relevant_unit_ids=body.relevant_unit_ids,
        ),
        _action_body,
    )
    return mutation_response(result)


@router.patch(
    "/actions/{actionId}",
    operation_id="updateMitigatingAction",
    response_model=MitigatingActionOut,
)
async def update_mitigating_action(
    action_id: ActionIdPath,
    x_tenant_id: TenantHeader,
    if_match: IfMatchHeader,
    body: MitigatingActionUpdateIn,
    identity: IdentityDep,
    service: ActionServiceDep,
) -> MitigatingActionOut:
    fields = require_properties(body)
    changes: dict[str, Any] = {}
    for name in (
        "description",
        "responsible_user_id",
        "deadline",
        "expected_effect",
        "relevant_unit_ids",
    ):
        if name in fields:
            changes[name] = getattr(body, name)
    if "status" in fields:
        changes["status"] = Status(body.status)
    action = await service.update(
        identity, x_tenant_id, action_id, parse_if_match(if_match), ActionChanges(**changes)
    )
    return to_action_out(action)
