"""Fase 5 end-to-end mod PostgreSQL: Risk Objectives, kategorier, tenantmatrix og enhedsmatrix.

Appen kører med runtime-rollen (risk_app). Dækker 06 §6 Fase 5 (regler og exit-kriterier),
CR-2026-12-12-fase5-catalogs-matrix (F5-01–F5-13), Gate C (svar valideret mod 04), Gate E
(cross-tenant) og ADR-0001 (If-Match/412).
"""

import asyncio
import uuid
from typing import Any

import httpx
import pytest
from sqlalchemy import func, select, update

from app.infrastructure.db.enums import PreferredLanguage
from app.infrastructure.db.models import (
    MatrixCell,
    MatrixConfiguration,
    MatrixVersion,
    ProductTemplateMatrixCell,
    ProductTemplateVersion,
    RiskAssessmentValue,
    User,
)
from app.infrastructure.db.tenant_session import tenant_transaction
from tests.integration.factories import (
    SeededTenant,
    add_assessment,
    add_draft_risk,
    create_tenant,
    create_world,
)
from tests.integration.test_phase4_api import (
    Actor,
    Factory,
    V,
    _audit_count,
    _create_member,
    _create_unit,
    _tid,
    _validate,
    admin_of,
)

pytestmark = [pytest.mark.integration, pytest.mark.anyio]

ZONES = ("GREEN", "YELLOW", "ORANGE", "RED")


def _matrix_body(color: str | None = None, *, label: str = "Niveau") -> dict[str, Any]:
    """Fuld MatrixVersionCreate. Farver vælges pr. celle (aldrig scoreintervaller)."""

    def levels(prefix: str) -> list[dict[str, Any]]:
        return [
            {
                "value": v,
                "labelDa": f"{label} {prefix}{v}",
                "labelEn": f"Level {prefix}{v}",
                "descriptionDa": f"Beskrivelse {v}",
            }
            for v in range(1, 6)
        ]

    cells = [
        {"probability": p, "impact": i, "color": color or ZONES[(p * 7 + i * 3) % 4]}
        for p in range(1, 6)
        for i in range(1, 6)
    ]
    return {"probabilityLevels": levels("P"), "impactLevels": levels("I"), "cells": cells}


def _colors(matrix: dict[str, Any]) -> dict[tuple[int, int], str]:
    return {(c["probability"], c["impact"]): c["color"] for c in matrix["cells"]}


async def _template_colors(factory: Factory, tenant: SeededTenant) -> dict[tuple[int, int], str]:
    async with tenant_transaction(factory, tenant.scope) as tx:
        template_id = await tx.session.scalar(
            select(ProductTemplateVersion.id).where(ProductTemplateVersion.version_no == 1)
        )
        cells = (
            await tx.session.scalars(
                select(ProductTemplateMatrixCell).where(
                    ProductTemplateMatrixCell.template_version_id == template_id
                )
            )
        ).all()
    return {(c.probability, c.impact): str(c.zone).upper() for c in cells}


async def _count(factory: Factory, tenant: SeededTenant, model: Any) -> int:
    async with tenant_transaction(factory, tenant.scope) as tx:
        return int(await tx.session.scalar(select(func.count()).select_from(model)) or 0)


async def _unit_with_roles(
    api: httpx.AsyncClient, admin: Actor
) -> tuple[dict[str, Any], Actor, Actor]:
    """Projekt med en enhedsadministrator og en almindelig bruger (begge MEMBER i tenanten)."""
    unit_admin, unit_admin_body = await _create_member(api, admin, name="Ulla Enhedsadmin")
    project = await _create_unit(api, admin, "projects", unit_admin_body["id"])
    user, user_body = await _create_member(api, admin, name="Bo Bruger")
    added = await api.post(
        f"{V}/units/PROJECT/{project['id']}/members",
        headers=admin.post(),
        json={"userId": user_body["id"], "role": "USER"},
    )
    assert added.status_code == 201, added.text
    return project, unit_admin, user


# --------------------------------------------------------------------------- F5-01 / F5-02


async def test_new_tenant_instantiates_template_once(
    api: httpx.AsyncClient, session_factory: Factory, openapi_spec: dict[str, Any]
) -> None:
    tenant = await create_tenant(session_factory)
    admin = admin_of(tenant)
    path = f"{V}/tenants/{_tid(tenant)}/matrix"

    # Samtidige første kald instantierer præcis én gang (advisory lock).
    responses = await asyncio.gather(*(api.get(path, headers=admin.headers()) for _ in range(4)))
    assert {r.status_code for r in responses} == {200}
    matrix = responses[0].json()
    _validate(openapi_spec, "/tenants/{tenantId}/matrix", "get", responses[0])
    assert matrix["versionNumber"] == 1 and matrix["scope"] == "TENANT"
    assert "inheritsTenantDefault" not in matrix
    # Alle 25 celler kommer fra skabelonen (01 §10.1.1); score er kun P×I.
    assert _colors(matrix) == await _template_colors(session_factory, tenant)
    assert all(c["score"] == c["probability"] * c["impact"] for c in matrix["cells"])
    assert matrix["probabilityLevels"][0]["labelDa"] == "Sjælden"
    assert matrix["createdBy"]["id"] == str(tenant.admin_user_id)

    assert await _count(session_factory, tenant, MatrixConfiguration) == 1
    assert await _count(session_factory, tenant, MatrixVersion) == 1
    assert await _audit_count(session_factory, tenant, "tenant_template.instantiated") == 1

    categories = await api.get(
        f"{V}/tenants/{_tid(tenant)}/risk-categories", headers=admin.headers()
    )
    assert categories.status_code == 200
    _validate(openapi_spec, "/tenants/{tenantId}/risk-categories", "get", categories)
    names = [c["name"] for c in categories.json()["items"]]
    assert len(names) == 10 and "Strategi" in names  # F5-02: opretterens sprog (da)
    assert all(
        c["scopeType"] == "TENANT" and c["scopeId"] is None for c in categories.json()["items"]
    )


async def test_template_names_follow_actor_language(
    api: httpx.AsyncClient, session_factory: Factory
) -> None:
    tenant = await create_tenant(session_factory)
    async with tenant_transaction(session_factory, tenant.scope) as tx:
        await tx.session.execute(
            update(User)
            .where(User.id == tenant.admin_user_id)
            .values(preferred_language=PreferredLanguage.EN)
        )
    admin = admin_of(tenant)
    listed = await api.get(f"{V}/tenants/{_tid(tenant)}/risk-categories", headers=admin.headers())
    assert "Strategy" in [c["name"] for c in listed.json()["items"]]


# --------------------------------------------------------------------------- kataloger


async def test_tenant_objectives_crud_conflicts_and_deactivation(
    api: httpx.AsyncClient, session_factory: Factory, openapi_spec: dict[str, Any]
) -> None:
    tenant = await create_tenant(session_factory)
    admin = admin_of(tenant)
    member, _ = await _create_member(api, admin)
    path = f"{V}/tenants/{_tid(tenant)}/risk-objectives"

    created = await api.post(
        path, headers=admin.post(), json={"name": "Leveringssikkerhed", "description": "Mål"}
    )
    assert created.status_code == 201, created.text
    _validate(openapi_spec, "/tenants/{tenantId}/risk-objectives", "post", created)
    objective = created.json()
    assert objective["scopeType"] == "TENANT" and objective["isActive"]

    # F5-08: normaliseret dublet i samme scope → 409.
    dup = await api.post(path, headers=admin.post(), json={"name": "  leveringssikkerhed "})
    assert dup.status_code == 409
    # 05 §3.3: kun virksomhedsadministrator redigerer fælles kataloger.
    assert (await api.post(path, headers=member.post(), json={"name": "X"})).status_code == 403
    listed = await api.get(path, headers=member.headers())
    assert listed.status_code == 200
    _validate(openapi_spec, "/tenants/{tenantId}/risk-objectives", "get", listed)

    item = f"{V}/risk-objectives/{objective['id']}"
    assert (
        await api.patch(item, headers=member.patch(objective["version"]), json={"name": "Y"})
    ).status_code == 403
    deactivated = await api.patch(
        item, headers=admin.patch(objective["version"]), json={"isActive": False}
    )
    assert deactivated.status_code == 200
    _validate(openapi_spec, "/risk-objectives/{objectiveId}", "patch", deactivated)
    assert deactivated.json()["isActive"] is False
    assert deactivated.json()["version"] == objective["version"] + 1
    stale = await api.patch(item, headers=admin.patch(objective["version"]), json={"name": "Z"})
    assert stale.status_code == 412
    # Deaktiveret element forbliver synligt (OBJ-007) og kan ikke slettes (ingen DELETE).
    ids = [o["id"] for o in (await api.get(path, headers=admin.headers())).json()["items"]]
    assert objective["id"] in ids
    assert (await api.delete(item, headers=admin.headers())).status_code == 405
    assert await _audit_count(session_factory, tenant, "risk_objective.created") == 1
    assert await _audit_count(session_factory, tenant, "risk_objective.updated") == 1


async def test_local_categories_parent_scope_and_authorization(
    api: httpx.AsyncClient, session_factory: Factory, openapi_spec: dict[str, Any]
) -> None:
    tenant = await create_tenant(session_factory)
    admin = admin_of(tenant)
    project, unit_admin, user = await _unit_with_roles(api, admin)
    outsider, _ = await _create_member(api, admin, name="Otto Udenfor")
    tenant_categories = (
        await api.get(f"{V}/tenants/{_tid(tenant)}/risk-categories", headers=admin.headers())
    ).json()["items"]
    parent = tenant_categories[0]
    unit_path = f"{V}/units/PROJECT/{project['id']}/risk-categories"

    local = await api.post(
        unit_path,
        headers=unit_admin.post(),
        json={"name": "Lokal leverandør", "parentTenantCategoryId": parent["id"]},
    )
    assert local.status_code == 201, local.text
    _validate(openapi_spec, "/units/{unitType}/{unitId}/risk-categories", "post", local)
    body = local.json()
    assert body["scopeType"] == "PROJECT" and body["scopeId"] == project["id"]
    assert body["parentTenantCategoryId"] == parent["id"]

    # Arv (CAT-002): fælles elementer før lokale (F5-06).
    listed = await api.get(unit_path, headers=user.headers())
    assert listed.status_code == 200
    _validate(openapi_spec, "/units/{unitType}/{unitId}/risk-categories", "get", listed)
    scopes = [c["scopeType"] for c in listed.json()["items"]]
    assert scopes == ["TENANT"] * 10 + ["PROJECT"]

    # F5-07: forælder skal være en aktiv tenantkategori; fælles kategorier har ingen forælder.
    bad_parent = await api.post(
        unit_path,
        headers=unit_admin.post(),
        json={"name": "A", "parentTenantCategoryId": body["id"]},
    )
    assert bad_parent.status_code == 422
    tenant_with_parent = await api.post(
        f"{V}/tenants/{_tid(tenant)}/risk-categories",
        headers=admin.post(),
        json={"name": "B", "parentTenantCategoryId": parent["id"]},
    )
    assert tenant_with_parent.status_code == 422
    await api.patch(
        f"{V}/risk-categories/{parent['id']}",
        headers=admin.patch(parent["version"]),
        json={"isActive": False},
    )
    inactive_parent = await api.post(
        unit_path,
        headers=unit_admin.post(),
        json={"name": "C", "parentTenantCategoryId": parent["id"]},
    )
    assert inactive_parent.status_code == 422

    # 05 §3.3: USER må ikke redigere lokale kataloger; ikke-medlem ser ikke enheden (404).
    assert (await api.post(unit_path, headers=user.post(), json={"name": "D"})).status_code == 403
    assert (await api.get(unit_path, headers=outsider.headers())).status_code == 404
    item = f"{V}/risk-categories/{body['id']}"
    assert (
        await api.patch(item, headers=outsider.patch(body["version"]), json={"name": "E"})
    ).status_code == 404
    assert (
        await api.patch(item, headers=user.patch(body["version"]), json={"name": "E"})
    ).status_code == 403
    renamed = await api.patch(
        item, headers=unit_admin.patch(body["version"]), json={"parentTenantCategoryId": None}
    )
    assert renamed.status_code == 200 and renamed.json()["parentTenantCategoryId"] is None


async def test_catalogs_are_tenant_isolated(
    api: httpx.AsyncClient, session_factory: Factory
) -> None:
    tenant_a = await create_tenant(session_factory, name="A")
    tenant_b = await create_tenant(session_factory, name="B")
    admin_a, admin_b = admin_of(tenant_a), admin_of(tenant_b)
    created = await api.post(
        f"{V}/tenants/{_tid(tenant_a)}/risk-objectives", headers=admin_a.post(), json={"name": "A1"}
    )
    objective = created.json()
    # Fremmed ID og fremmed tenant i path giver 404 uden lækage (Gate E).
    assert (
        await api.patch(
            f"{V}/risk-objectives/{objective['id']}",
            headers=admin_b.patch(objective["version"]),
            json={"name": "x"},
        )
    ).status_code == 404
    assert (
        await api.get(f"{V}/tenants/{_tid(tenant_a)}/risk-objectives", headers=admin_b.headers())
    ).status_code == 404
    assert (
        await api.get(
            f"{V}/tenants/{_tid(tenant_a)}/matrix",
            headers=admin_b.headers(tenant_a.scope.tenant_id),
        )
    ).status_code == 404


# --------------------------------------------------------------------------- tenantmatrix


async def test_tenant_matrix_versions_are_appended_and_validated(
    api: httpx.AsyncClient, session_factory: Factory, openapi_spec: dict[str, Any]
) -> None:
    tenant = await create_tenant(session_factory)
    admin = admin_of(tenant)
    member, _ = await _create_member(api, admin)
    path = f"{V}/tenants/{_tid(tenant)}/matrix"
    first = (await api.get(path, headers=admin.headers())).json()

    body = _matrix_body()
    created = await api.post(path, headers=admin.post(), json=body)
    assert created.status_code == 201, created.text
    _validate(openapi_spec, "/tenants/{tenantId}/matrix", "post", created)
    second = created.json()
    assert second["versionNumber"] == 2 and second["id"] != first["id"]
    # Matricetest for alle 25 celler: farven er præcis den angivne for hver celle (MAT-007).
    assert _colors(second) == {(c["probability"], c["impact"]): c["color"] for c in body["cells"]}
    assert second["probabilityLevels"][2]["labelDa"] == "Niveau P3"
    assert (await api.get(path, headers=member.headers())).json()["id"] == second["id"]

    # Version 1 er uændret (immutabel; MAT-020).
    async with tenant_transaction(session_factory, tenant.scope) as tx:
        zones = (
            await tx.session.scalars(
                select(MatrixCell.zone).where(
                    MatrixCell.matrix_version_id == uuid.UUID(first["id"])
                )
            )
        ).all()
    assert len(zones) == 25

    invalid_cells = _matrix_body()
    invalid_cells["cells"][1] = dict(invalid_cells["cells"][0])  # dublet (P,I)
    missing_level = _matrix_body()
    missing_level["impactLevels"][4]["value"] = 4
    blank_label = _matrix_body()
    blank_label["probabilityLevels"][0]["labelEn"] = "  "
    for bad in (invalid_cells, missing_level, blank_label):
        response = await api.post(path, headers=admin.post(), json=bad)
        assert response.status_code == 422, response.text
    too_few = _matrix_body()
    too_few["cells"] = too_few["cells"][:24]
    assert (await api.post(path, headers=admin.post(), json=too_few)).status_code == 422
    # MAT-016: kun virksomhedsadministrator redigerer standardmatricen.
    assert (await api.post(path, headers=member.post(), json=body)).status_code == 403

    # Idempotency-replay: samme nøgle og body → samme svar, ingen ny version.
    key = f"key-{uuid.uuid4()}"
    replay_a = await api.post(path, headers=admin.post(key), json=_matrix_body("RED"))
    replay_b = await api.post(path, headers=admin.post(key), json=_matrix_body("RED"))
    assert replay_a.status_code == replay_b.status_code == 201
    assert replay_a.json() == replay_b.json()
    assert await _count(session_factory, tenant, MatrixVersion) == 3
    assert await _audit_count(session_factory, tenant, "matrix_version.published") == 2


# --------------------------------------------------------------------------- enhedsmatrix


async def test_unit_matrix_inherit_local_copy_and_return(
    api: httpx.AsyncClient, session_factory: Factory, openapi_spec: dict[str, Any]
) -> None:
    tenant = await create_tenant(session_factory)
    admin = admin_of(tenant)
    project, unit_admin, user = await _unit_with_roles(api, admin)
    tenant_path = f"{V}/tenants/{_tid(tenant)}/matrix"
    unit_path = f"{V}/units/PROJECT/{project['id']}/matrix"

    inherited = await api.get(unit_path, headers=user.headers())
    assert inherited.status_code == 200
    _validate(openapi_spec, "/units/{unitType}/{unitId}/matrix", "get", inherited)
    assert inherited.json()["scope"] == "TENANT" and inherited.json()["inheritsTenantDefault"]

    # MAT-012: ændringer i standarden gælder straks for arvende enheder.
    tenant_v2 = (await api.post(tenant_path, headers=admin.post(), json=_matrix_body())).json()
    assert (await api.get(unit_path, headers=user.headers())).json()["id"] == tenant_v2["id"]

    # MAT-016/05 §3.3: USER må ikke oprette lokal matrix.
    command = {"mode": "CREATE_LOCAL_COPY"}
    assert (await api.post(unit_path, headers=user.post(), json=command)).status_code == 403

    copy = await api.post(unit_path, headers=unit_admin.post(), json=command)
    assert copy.status_code == 201, copy.text
    _validate(openapi_spec, "/units/{unitType}/{unitId}/matrix", "post", copy)
    local_v1 = copy.json()
    assert local_v1["scope"] == "LOCAL" and local_v1["inheritsTenantDefault"] is False
    assert local_v1["versionNumber"] == 1 and _colors(local_v1) == _colors(tenant_v2)

    # F5-03: kopi uden matrix på en enhed med lokal matrix → 409; med matrix → ny lokal version.
    assert (await api.post(unit_path, headers=unit_admin.post(), json=command)).status_code == 409
    local_v2 = await api.post(
        unit_path,
        headers=unit_admin.post(),
        json={"mode": "CREATE_LOCAL_COPY", "matrix": _matrix_body("ORANGE")},
    )
    assert local_v2.status_code == 201
    assert local_v2.json()["versionNumber"] == 2
    assert set(_colors(local_v2.json()).values()) == {"ORANGE"}

    # MAT-014: lokal kopi er uafhængig af nye tenantversioner.
    await api.post(tenant_path, headers=admin.post(), json=_matrix_body("GREEN"))
    effective = (await api.get(unit_path, headers=user.headers())).json()
    assert effective["id"] == local_v2.json()["id"] and effective["scope"] == "LOCAL"

    # MAT-015: tilbage til standard; lokale versioner bevares til historik.
    returned = await api.post(
        unit_path, headers=unit_admin.post(), json={"mode": "RETURN_TO_TENANT_DEFAULT"}
    )
    assert returned.status_code == 201
    assert returned.json()["scope"] == "TENANT" and returned.json()["inheritsTenantDefault"]
    assert set(_colors(returned.json()).values()) == {"GREEN"}
    again = await api.post(
        unit_path, headers=unit_admin.post(), json={"mode": "RETURN_TO_TENANT_DEFAULT"}
    )
    assert again.status_code == 409
    async with tenant_transaction(session_factory, tenant.scope) as tx:
        local_versions = await tx.session.scalar(
            select(func.count())
            .select_from(MatrixVersion)
            .join(
                MatrixConfiguration,
                (MatrixConfiguration.tenant_id == MatrixVersion.tenant_id)
                & (MatrixConfiguration.id == MatrixVersion.configuration_id),
            )
            .where(MatrixConfiguration.unit_id == uuid.UUID(project["id"]))
        )
    assert local_versions == 2

    # En ny lokal kopi efter retur starter en ny konfiguration (version 1).
    recopy = await api.post(unit_path, headers=unit_admin.post(), json=command)
    assert recopy.status_code == 201 and recopy.json()["versionNumber"] == 1
    assert await _audit_count(session_factory, tenant, "matrix_configuration.deactivated") == 1


async def test_unit_matrix_hidden_for_non_members(
    api: httpx.AsyncClient, session_factory: Factory
) -> None:
    tenant = await create_tenant(session_factory)
    admin = admin_of(tenant)
    project, _, _ = await _unit_with_roles(api, admin)
    outsider, _ = await _create_member(api, admin, name="Otto")
    path = f"{V}/units/PROJECT/{project['id']}/matrix"
    assert (await api.get(path, headers=outsider.headers())).status_code == 404
    assert (
        await api.get(f"{V}/units/PROGRAM/{project['id']}/matrix", headers=admin.headers())
    ).status_code == 404


# --------------------------------------------------------------------------- historik


async def test_saved_assessment_keeps_zone_after_new_matrix(
    api: httpx.AsyncClient, session_factory: Factory
) -> None:
    """F5-10 / MAT-023: gammel vurderingsfarve og matrixversion ændres ikke ved ny publicering."""
    world = await create_world(session_factory)
    admin = admin_of(world.tenant)
    async with tenant_transaction(session_factory, world.tenant.scope) as tx:
        risk = await add_draft_risk(tx, world.unit_id, world.tenant.admin_user_id)
        assessment = await add_assessment(
            tx, risk.id, world.unit_id, world.matrix_version_id, world.tenant.admin_user_id
        )
    async with tenant_transaction(session_factory, world.tenant.scope) as tx:
        before = (
            await tx.session.execute(
                select(RiskAssessmentValue.assessment_type, RiskAssessmentValue.zone).where(
                    RiskAssessmentValue.assessment_id == assessment.id
                )
            )
        ).all()
    assert {str(zone) for _, zone in before} != {"red"}

    published = await api.post(
        f"{V}/tenants/{_tid(world.tenant)}/matrix", headers=admin.post(), json=_matrix_body("RED")
    )
    assert published.status_code == 201
    unit_matrix = await api.get(
        f"{V}/units/PROJECT/{world.unit_id}/matrix", headers=admin.headers()
    )
    assert unit_matrix.json()["id"] == published.json()["id"]

    async with tenant_transaction(session_factory, world.tenant.scope) as tx:
        after = (
            await tx.session.execute(
                select(RiskAssessmentValue.assessment_type, RiskAssessmentValue.zone).where(
                    RiskAssessmentValue.assessment_id == assessment.id
                )
            )
        ).all()
        version_id = await tx.session.scalar(
            select(MatrixVersion.id).where(MatrixVersion.id == world.matrix_version_id)
        )
    assert sorted(after) == sorted(before)
    assert version_id == world.matrix_version_id


async def test_assessment_in_local_matrix_unit_uses_local_version(
    api: httpx.AsyncClient, session_factory: Factory
) -> None:
    """F5-13: validate_assessment_scope bruger den lokale matrix, når enheden har en."""
    world = await create_world(session_factory)
    admin = admin_of(world.tenant)
    local = await api.post(
        f"{V}/units/PROJECT/{world.unit_id}/matrix",
        headers=admin.post(),
        json={"mode": "CREATE_LOCAL_COPY", "matrix": _matrix_body("YELLOW")},
    )
    assert local.status_code == 201, local.text
    async with tenant_transaction(session_factory, world.tenant.scope) as tx:
        risk = await add_draft_risk(tx, world.unit_id, world.tenant.admin_user_id)
        assessment = await add_assessment(
            tx, risk.id, world.unit_id, uuid.UUID(local.json()["id"]), world.tenant.admin_user_id
        )
    async with tenant_transaction(session_factory, world.tenant.scope) as tx:
        zones = (
            await tx.session.scalars(
                select(RiskAssessmentValue.zone).where(
                    RiskAssessmentValue.assessment_id == assessment.id
                )
            )
        ).all()
    assert {str(z) for z in zones} == {"yellow"}
