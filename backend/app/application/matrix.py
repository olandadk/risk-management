"""Tenantstandard og effektiv enhedsmatrix (06 §6 Fase 5; MAT-010–MAT-023; flow 8.9).

Hver ændring publiceres som en ny uforanderlig version (MAT-020). Enheder arver tenantens
standard dynamisk, indtil de opretter en fuld lokal kopi (MAT-011–MAT-015; F5-03). Den effektive
version slås op med samme DB-funktion, som vurderinger bruger (02 effective_matrix_version_id).
"""

import uuid
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from app.application.audit import (
    ACTION_MATRIX_VERSION_PUBLISHED,
    ACTION_UNIT_MATRIX_RETURNED,
    OBJECT_MATRIX_CONFIGURATION,
    OBJECT_MATRIX_VERSION,
    correlation_reference,
)
from app.application.idempotency import (
    IdempotentRequest,
    JsonBody,
    MutationResponse,
    run_idempotent,
)
from app.application.tenant_context import TenantContextFactory
from app.application.tenant_defaults import TENANT_CONFIGURATION_NAME, ensure_tenant_defaults
from app.application.units import load_visible_unit
from app.domain.errors import NotFoundError
from app.domain.identity import EntraIdentity
from app.domain.matrix import (
    AlreadyInheritsError,
    LocalMatrixExistsError,
    MatrixDefinition,
    MatrixScope,
    NoTenantMatrixError,
    UnitMatrixMode,
    Zone,
    validate_matrix,
)
from app.domain.policy import Permission, Principal, require, require_unit_configuration_manage
from app.infrastructure.db.enums import MatrixDimension, RiskZone, UnitType
from app.infrastructure.db.repositories.audit import append_audit_event
from app.infrastructure.db.repositories.matrix import (
    LevelRow,
    MatrixRepository,
    MatrixVersionRecord,
)
from app.infrastructure.db.tenant_session import TenantSession

LOCAL_CONFIGURATION_NAME = "Lokal"

ZONE_TO_DB = {
    Zone.GREEN: RiskZone.GREEN,
    Zone.YELLOW: RiskZone.YELLOW,
    Zone.ORANGE: RiskZone.ORANGE,
    Zone.RED: RiskZone.RED,
}
DB_TO_ZONE = {db: api for api, db in ZONE_TO_DB.items()}


@dataclass(frozen=True, slots=True)
class MatrixView:
    """En publiceret version set fra tenant- eller enhedskontekst (04 MatrixVersion)."""

    record: MatrixVersionRecord
    scope: MatrixScope
    inherits_tenant_default: bool | None


def _rows(definition: MatrixDefinition) -> tuple[list[LevelRow], list[tuple[int, int, RiskZone]]]:
    levels = [
        LevelRow(
            dimension,
            lvl.value,
            lvl.label_da,
            lvl.label_en,
            lvl.description_da,
            lvl.description_en,
        )
        for dimension, group in (
            (MatrixDimension.PROBABILITY, definition.probability_levels),
            (MatrixDimension.IMPACT, definition.impact_levels),
        )
        for lvl in group
    ]
    cells = [(c.probability, c.impact, ZONE_TO_DB[c.zone]) for c in definition.cells]
    return levels, cells


def _snapshot(view: MatrixView) -> dict[str, Any]:
    """Auditsnapshot uden personoplysninger: version, scope og de 25 zoner (MAT-020)."""
    record = view.record
    return {
        "scope": view.scope.value,
        "versionNumber": record.version_no,
        "unitId": str(record.unit_id) if record.unit_id else None,
        "cells": {f"{p}x{i}": DB_TO_ZONE[zone].value for p, i, zone in record.cells},
    }


async def _view(
    repo: MatrixRepository, version_id: uuid.UUID, *, unit_id: uuid.UUID | None
) -> MatrixView:
    record = await repo.load(version_id)
    if record is None:  # pragma: no cover – versionen er netop fundet/publiceret
        raise NotFoundError()
    if unit_id is None:
        return MatrixView(record, MatrixScope.TENANT, None)
    local = record.unit_id == unit_id
    return MatrixView(record, MatrixScope.LOCAL if local else MatrixScope.TENANT, not local)


async def _audit(
    tx: TenantSession,
    principal: Principal,
    *,
    action: str,
    object_type: str,
    object_id: uuid.UUID,
    unit_id: uuid.UUID | None,
    after: dict[str, Any],
) -> None:
    correlation_id, request_id = correlation_reference()
    await append_audit_event(
        tx,
        actor_user_id=principal.user_id,
        action_type=action,
        object_type=object_type,
        object_id=object_id,
        before=None,
        after=after,
        correlation_id=correlation_id,
        request_id=request_id,
        unit_id=unit_id,
    )


class MatrixService:
    def __init__(self, contexts: TenantContextFactory) -> None:
        self._contexts = contexts

    # ------------------------------------------------------------------ tenantstandard

    async def get_tenant_matrix(
        self, identity: EntraIdentity, selected_tenant_id: uuid.UUID, tenant_id: uuid.UUID
    ) -> MatrixView:
        async with self._contexts.open(identity, selected_tenant_id) as (tx, principal):
            if tenant_id != principal.scope.tenant_id:
                raise NotFoundError()
            require(principal, Permission.TENANT_CATALOGS_READ)
            await ensure_tenant_defaults(tx, principal)
            repo = MatrixRepository(tx)
            configuration_id = await repo.active_configuration(None)
            version_id = (
                await repo.latest_published_id(configuration_id) if configuration_id else None
            )
            if version_id is None:
                raise NotFoundError()
            return await _view(repo, version_id, unit_id=None)

    async def create_tenant_version(
        self,
        identity: EntraIdentity,
        selected_tenant_id: uuid.UUID,
        tenant_id: uuid.UUID,
        request: IdempotentRequest,
        definition: MatrixDefinition,
        to_body: Callable[[MatrixView], JsonBody],
    ) -> MutationResponse:
        async with self._contexts.open(identity, selected_tenant_id) as (tx, principal):
            if tenant_id != principal.scope.tenant_id:
                raise NotFoundError()
            require(principal, Permission.TENANT_MATRIX_MANAGE)
            valid = validate_matrix(definition)
            await ensure_tenant_defaults(tx, principal)

            async def mutate() -> tuple[int, JsonBody]:
                repo = MatrixRepository(tx)
                await repo.lock("tenant")
                configuration_id = await repo.active_configuration(None)
                if configuration_id is None:
                    configuration_id = await repo.create_configuration(
                        None, TENANT_CONFIGURATION_NAME, principal.user_id
                    )
                levels, cells = _rows(valid)
                version_id = await repo.publish(configuration_id, levels, cells, principal.user_id)
                view = await _view(repo, version_id, unit_id=None)
                await _audit(
                    tx,
                    principal,
                    action=ACTION_MATRIX_VERSION_PUBLISHED,
                    object_type=OBJECT_MATRIX_VERSION,
                    object_id=version_id,
                    unit_id=None,
                    after=_snapshot(view),
                )
                return 201, to_body(view)

            return await run_idempotent(tx, request, principal.user_id, mutate)

    # ------------------------------------------------------------------ enhed

    async def get_unit_matrix(
        self,
        identity: EntraIdentity,
        selected_tenant_id: uuid.UUID,
        unit_type: UnitType,
        unit_id: uuid.UUID,
    ) -> MatrixView:
        async with self._contexts.open(identity, selected_tenant_id) as (tx, principal):
            await load_visible_unit(tx, principal, unit_type, unit_id)
            await ensure_tenant_defaults(tx, principal)
            repo = MatrixRepository(tx)
            version_id = await repo.effective_version_id(unit_id)
            if version_id is None:
                raise NotFoundError()
            return await _view(repo, version_id, unit_id=unit_id)

    async def change_unit_mode(
        self,
        identity: EntraIdentity,
        selected_tenant_id: uuid.UUID,
        unit_type: UnitType,
        unit_id: uuid.UUID,
        request: IdempotentRequest,
        mode: UnitMatrixMode,
        definition: MatrixDefinition | None,
        to_body: Callable[[MatrixView], JsonBody],
    ) -> MutationResponse:
        async with self._contexts.open(identity, selected_tenant_id) as (tx, principal):
            await load_visible_unit(tx, principal, unit_type, unit_id)
            require_unit_configuration_manage(principal, unit_id)
            valid = (
                validate_matrix(definition, "body.matrix")
                if definition is not None and mode is UnitMatrixMode.CREATE_LOCAL_COPY
                else None
            )
            await ensure_tenant_defaults(tx, principal)

            async def mutate() -> tuple[int, JsonBody]:
                repo = MatrixRepository(tx)
                await repo.lock(f"unit:{unit_id}")
                local = await repo.active_configuration(unit_id)
                if mode is UnitMatrixMode.RETURN_TO_TENANT_DEFAULT:
                    if local is None:
                        raise AlreadyInheritsError()
                    await repo.deactivate_configuration(local, principal.user_id)
                    await _audit(
                        tx,
                        principal,
                        action=ACTION_UNIT_MATRIX_RETURNED,
                        object_type=OBJECT_MATRIX_CONFIGURATION,
                        object_id=local,
                        unit_id=unit_id,
                        after={"isActive": False, "inheritsTenantDefault": True},
                    )
                    version_id = await repo.effective_version_id(unit_id)
                    if version_id is None:
                        raise NoTenantMatrixError()
                    return 201, to_body(await _view(repo, version_id, unit_id=unit_id))

                if valid is not None:
                    levels, cells = _rows(valid)
                else:
                    # Kopi af den gældende tenantstandard (MAT-013) – kun når enheden arver.
                    if local is not None:
                        raise LocalMatrixExistsError()
                    tenant_configuration = await repo.active_configuration(None)
                    source_id = (
                        await repo.latest_published_id(tenant_configuration)
                        if tenant_configuration
                        else None
                    )
                    source = await repo.load(source_id) if source_id else None
                    if source is None:
                        raise NoTenantMatrixError()
                    levels, cells = list(source.levels), list(source.cells)
                if local is None:
                    local = await repo.create_configuration(
                        unit_id, LOCAL_CONFIGURATION_NAME, principal.user_id
                    )
                version_id = await repo.publish(local, levels, cells, principal.user_id)
                view = await _view(repo, version_id, unit_id=unit_id)
                await _audit(
                    tx,
                    principal,
                    action=ACTION_MATRIX_VERSION_PUBLISHED,
                    object_type=OBJECT_MATRIX_VERSION,
                    object_id=version_id,
                    unit_id=unit_id,
                    after=_snapshot(view),
                )
                return 201, to_body(view)

            return await run_idempotent(tx, request, principal.user_id, mutate)
