"""Excel-import (04 tag Imports; UX-014). Tynde routere (CLAUDE.md §3).

`downloadImportTemplate`, `previewRiskImport`, `getImportPreview`, `confirmRiskImport`.
Preview og bekræftelse kører synkront (SYNC-001).
"""

import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Path, Query, UploadFile
from fastapi.responses import JSONResponse, Response

from app.api.auth import IdentityDep
from app.api.dependencies import ImportServiceDep
from app.api.rate_limit import limit_imports
from app.api.v1.common import (
    IdempotencyKeyHeader,
    TenantHeader,
    idempotent_request,
    mutation_response,
)
from app.api.v1.schemas import (
    CatalogResolutionIn,
    ImportConfirmIn,
    ImportIssueOut,
    ImportPreviewOut,
    ImportPreviewRowOut,
    ImportResultOut,
    Language,
)
from app.api.v1.units import DB_UNIT_TYPE
from app.application.idempotency import JsonBody
from app.application.imports import (
    CatalogResolutionInput,
    ConfirmInput,
    ImportResultRecord,
    PreviewRecord,
)
from app.domain.errors import PayloadTooLargeError, RequestValidationFailedError
from app.infrastructure.excel.safety import XLSX_MEDIA_TYPE

router = APIRouter(tags=["Imports"])

UnitTypePath = Annotated[Literal["PROGRAM", "PROJECT"], Path(alias="unitType")]
UnitIdPath = Annotated[uuid.UUID, Path(alias="unitId")]
BatchIdPath = Annotated[uuid.UUID, Path(alias="batchId")]

_TEMPLATE_NAMES = {"da": "risikoimport-skabelon.xlsx", "en": "risk-import-template.xlsx"}


def preview_body(record: PreviewRecord) -> JsonBody:
    def score(rating: object) -> int | None:
        return getattr(rating, "score", None)

    out = ImportPreviewOut(
        batch_id=record.batch.id,
        file_name=record.batch.filename,
        content_hash=record.batch.content_sha256,
        risk_count=record.batch.risk_count,
        action_count=record.batch.action_count,
        draft_count=record.batch.draft_count,
        is_duplicate=record.is_duplicate,
        can_confirm=record.can_confirm,
        issues=[
            ImportIssueOut(
                severity="ERROR" if i.severity.value == "error" else "WARNING",
                sheet=i.sheet,
                row=i.row,
                column=i.column,
                code=i.code,
                message=i.message,
            )
            for i in record.issues
        ],
        unknown_objectives=list(record.unknown_objectives),
        unknown_categories=list(record.unknown_categories),
        rows=[
            ImportPreviewRowOut(
                row_number=r.row,
                import_reference=r.reference,
                title=r.title,
                will_be_draft=r.will_be_draft,
                status=r.final_status,  # type: ignore[arg-type]
                objective_name=r.objective,
                category_name=r.category,
                # Kladder gemmer ingen vurdering (IMP-004); vis derfor ingen score.
                inherent_score=None if r.will_be_draft else score(r.inherent),
                residual_score=None if r.will_be_draft else score(r.residual),
                target_score=None if r.will_be_draft else score(r.target),
            )
            for r in record.risks
        ],
        expires_at=record.batch.expires_at,
    )
    return out.model_dump(mode="json", by_alias=True)


def result_body(record: ImportResultRecord) -> JsonBody:
    return ImportResultOut(
        batch_id=record.batch_id,
        created_risk_count=record.created_risk_count,
        created_action_count=record.created_action_count,
        draft_count=record.draft_count,
    ).model_dump(mode="json", by_alias=True)


@router.get(
    "/imports/template",
    operation_id="downloadImportTemplate",
    response_class=Response,
    responses={200: {"content": {XLSX_MEDIA_TYPE: {}}}},
)
async def download_import_template(
    identity: IdentityDep,
    service: ImportServiceDep,
    tenant_id: TenantHeader,
    language: Annotated[Language | None, Query(alias="language")] = None,
) -> Response:
    content = await service.template(identity, tenant_id, language or "en")
    name = _TEMPLATE_NAMES[language or "en"]
    return Response(
        content=content,
        media_type=XLSX_MEDIA_TYPE,
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )


@router.post(
    "/units/{unitType}/{unitId}/imports/preview",
    operation_id="previewRiskImport",
    dependencies=[Depends(limit_imports)],
    response_model=ImportPreviewOut,
)
async def preview_risk_import(
    identity: IdentityDep,
    service: ImportServiceDep,
    tenant_id: TenantHeader,
    unit_type: UnitTypePath,
    unit_id: UnitIdPath,
    idempotency_key: IdempotencyKeyHeader,
    file: UploadFile,
) -> JSONResponse:
    limit = service.max_upload_bytes
    # Læs højst grænsen + 1 byte, så en for stor fil aldrig ligger helt i hukommelsen.
    data = await file.read(limit + 1)
    if len(data) > limit:
        raise PayloadTooLargeError()
    if not file.filename:
        raise RequestValidationFailedError("file", "A file name is required")
    result = await service.preview(
        identity,
        tenant_id,
        DB_UNIT_TYPE[unit_type],
        unit_id,
        idempotency_key,
        file.filename,
        file.content_type,
        data,
        preview_body,
    )
    return mutation_response(result)


@router.get(
    "/imports/batches/{batchId}",
    operation_id="getImportPreview",
    response_model=ImportPreviewOut,
)
async def get_import_preview(
    identity: IdentityDep,
    service: ImportServiceDep,
    tenant_id: TenantHeader,
    batch_id: BatchIdPath,
) -> JsonBody:
    return preview_body(await service.get(identity, tenant_id, batch_id))


@router.post(
    "/imports/batches/{batchId}/confirm",
    operation_id="confirmRiskImport",
    dependencies=[Depends(limit_imports)],
    response_model=ImportResultOut,
)
async def confirm_risk_import(
    identity: IdentityDep,
    service: ImportServiceDep,
    tenant_id: TenantHeader,
    batch_id: BatchIdPath,
    idempotency_key: IdempotencyKeyHeader,
    body: ImportConfirmIn,
) -> JSONResponse:
    def resolutions(items: list[CatalogResolutionIn]) -> list[CatalogResolutionInput]:
        return [CatalogResolutionInput(i.source_value, i.resolution, i.target_id) for i in items]

    result = await service.confirm(
        identity,
        tenant_id,
        batch_id,
        idempotent_request(idempotency_key, "confirmRiskImport", {"batchId": str(batch_id)}, body),
        ConfirmInput(
            accept_duplicate=body.accept_duplicate,
            objective_resolutions=resolutions(body.objective_resolutions),
            category_resolutions=resolutions(body.category_resolutions),
        ),
        result_body,
    )
    return mutation_response(result)
