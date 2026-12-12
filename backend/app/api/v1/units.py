"""Programmer og projekter (04: /programs, /programs/{programId}, /projects, /projects/{projectId}).

Begge er logiske API-ressourcer over `organizational_units` (CP-01).
"""

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Path
from fastapi.responses import JSONResponse

from app.api.auth import IdentityDep
from app.api.dependencies import UnitServiceDep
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
from app.api.v1.schemas import (
    PageMetaOut,
    ProgramCreateIn,
    ProgramListOut,
    ProgramOut,
    ProgramUpdateIn,
    ProjectCreateIn,
    ProjectListOut,
    ProjectOut,
    ProjectUpdateIn,
    UnitRefOut,
)
from app.application.pagination import Page
from app.application.units import UNSET, NewUnit, UnitChanges
from app.infrastructure.db.enums import UnitType
from app.infrastructure.db.repositories.units import UnitRecord, UnitRefRecord

router = APIRouter(tags=["Units"])

ProgramIdPath = Annotated[uuid.UUID, Path(alias="programId")]
ProjectIdPath = Annotated[uuid.UUID, Path(alias="projectId")]

API_UNIT_TYPE = {UnitType.PROGRAM: "PROGRAM", UnitType.PROJECT: "PROJECT"}
DB_UNIT_TYPE = {api: db for db, api in API_UNIT_TYPE.items()}


def _ref(ref: UnitRefRecord) -> UnitRefOut:
    return UnitRefOut(
        id=ref.id,
        unit_type=API_UNIT_TYPE[ref.unit_type],  # type: ignore[arg-type]
        code=ref.code,
        name=ref.name,
    )


def to_program_out(record: UnitRecord) -> ProgramOut:
    return ProgramOut(
        id=record.id,
        unit_type=API_UNIT_TYPE[record.unit_type],  # type: ignore[arg-type]
        code=record.code,
        name=record.name,
        description=record.description,
        is_active=record.is_active,
        created_at=record.created_at,
        version=record.version,
    )


def to_project_out(record: UnitRecord) -> ProjectOut:
    return ProjectOut(
        **to_program_out(record).model_dump(),
        program=_ref(record.program) if record.program else None,
    )


def _meta(page: Page[UnitRecord]) -> PageMetaOut:
    return PageMetaOut(limit=page.limit, next_cursor=page.next_cursor, has_more=page.has_more)


def _program_body(record: UnitRecord) -> dict[str, Any]:
    return to_program_out(record).model_dump(mode="json", by_alias=True)


def _project_body(record: UnitRecord) -> dict[str, Any]:
    return to_project_out(record).model_dump(mode="json", by_alias=True)


# --------------------------------------------------------------------------- programmer


@router.get("/programs", operation_id="listPrograms", response_model=ProgramListOut)
async def list_programs(
    x_tenant_id: TenantHeader,
    identity: IdentityDep,
    service: UnitServiceDep,
    limit: LimitQuery = DEFAULT_PAGE_LIMIT,
    cursor: CursorQuery = None,
) -> ProgramListOut:
    page = await service.list_units(identity, x_tenant_id, UnitType.PROGRAM, limit, cursor)
    return ProgramListOut(items=[to_program_out(r) for r in page.items], meta=_meta(page))


@router.post(
    "/programs",
    operation_id="createProgram",
    status_code=201,
    response_model=ProgramOut,
    response_class=JSONResponse,
)
async def create_program(
    x_tenant_id: TenantHeader,
    idempotency_key: IdempotencyKeyHeader,
    body: ProgramCreateIn,
    identity: IdentityDep,
    service: UnitServiceDep,
) -> JSONResponse:
    result = await service.create_unit(
        identity,
        x_tenant_id,
        UnitType.PROGRAM,
        idempotent_request(idempotency_key, "createProgram", {}, body),
        NewUnit(
            code=body.code,
            name=body.name,
            description=body.description,
            administrator_user_id=body.administrator_user_id,
        ),
        _program_body,
    )
    return mutation_response(result)


@router.get("/programs/{programId}", operation_id="getProgram", response_model=ProgramOut)
async def get_program(
    program_id: ProgramIdPath,
    x_tenant_id: TenantHeader,
    identity: IdentityDep,
    service: UnitServiceDep,
) -> ProgramOut:
    record = await service.get_unit(identity, x_tenant_id, UnitType.PROGRAM, program_id)
    return to_program_out(record)


@router.patch("/programs/{programId}", operation_id="updateProgram", response_model=ProgramOut)
async def update_program(
    program_id: ProgramIdPath,
    x_tenant_id: TenantHeader,
    if_match: IfMatchHeader,
    body: ProgramUpdateIn,
    identity: IdentityDep,
    service: UnitServiceDep,
) -> ProgramOut:
    expected_version = parse_if_match(if_match)
    fields = require_properties(body)
    changes = UnitChanges(
        name=body.name if "name" in fields else UNSET,
        description=body.description if "description" in fields else UNSET,
        is_active=body.is_active if "is_active" in fields else UNSET,
    )
    record = await service.update_unit(
        identity, x_tenant_id, UnitType.PROGRAM, program_id, expected_version, changes
    )
    return to_program_out(record)


# --------------------------------------------------------------------------- projekter


@router.get("/projects", operation_id="listProjects", response_model=ProjectListOut)
async def list_projects(
    x_tenant_id: TenantHeader,
    identity: IdentityDep,
    service: UnitServiceDep,
    limit: LimitQuery = DEFAULT_PAGE_LIMIT,
    cursor: CursorQuery = None,
) -> ProjectListOut:
    page = await service.list_units(identity, x_tenant_id, UnitType.PROJECT, limit, cursor)
    return ProjectListOut(items=[to_project_out(r) for r in page.items], meta=_meta(page))


@router.post(
    "/projects",
    operation_id="createProject",
    status_code=201,
    response_model=ProjectOut,
    response_class=JSONResponse,
)
async def create_project(
    x_tenant_id: TenantHeader,
    idempotency_key: IdempotencyKeyHeader,
    body: ProjectCreateIn,
    identity: IdentityDep,
    service: UnitServiceDep,
) -> JSONResponse:
    result = await service.create_unit(
        identity,
        x_tenant_id,
        UnitType.PROJECT,
        idempotent_request(idempotency_key, "createProject", {}, body),
        NewUnit(
            code=body.code,
            name=body.name,
            description=body.description,
            administrator_user_id=body.administrator_user_id,
            program_id=body.program_id,
        ),
        _project_body,
    )
    return mutation_response(result)


@router.get("/projects/{projectId}", operation_id="getProject", response_model=ProjectOut)
async def get_project(
    project_id: ProjectIdPath,
    x_tenant_id: TenantHeader,
    identity: IdentityDep,
    service: UnitServiceDep,
) -> ProjectOut:
    record = await service.get_unit(identity, x_tenant_id, UnitType.PROJECT, project_id)
    return to_project_out(record)


@router.patch("/projects/{projectId}", operation_id="updateProject", response_model=ProjectOut)
async def update_project(
    project_id: ProjectIdPath,
    x_tenant_id: TenantHeader,
    if_match: IfMatchHeader,
    body: ProjectUpdateIn,
    identity: IdentityDep,
    service: UnitServiceDep,
) -> ProjectOut:
    expected_version = parse_if_match(if_match)
    fields = require_properties(body)
    changes = UnitChanges(
        name=body.name if "name" in fields else UNSET,
        description=body.description if "description" in fields else UNSET,
        is_active=body.is_active if "is_active" in fields else UNSET,
        program_id=body.program_id if "program_id" in fields else UNSET,
    )
    record = await service.update_unit(
        identity, x_tenant_id, UnitType.PROJECT, project_id, expected_version, changes
    )
    return to_project_out(record)
