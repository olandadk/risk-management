"""Fase 9 end-to-end mod PostgreSQL: Excel-import (UX-014; IMP-001–IMP-017; F9-01–F9-13).

Dækker 06 §6 Fase 9 og Gate C/E: preview → confirm, atomisk rollback, dublet, udløb,
katalogmatching og lokal oprettelse, adgang, idempotens og svar valideret mod 04.
"""

import io
import uuid
from datetime import date, timedelta
from typing import Any

import httpx
import pytest
from openpyxl import load_workbook
from sqlalchemy import func, select, update

from app.application import imports as import_module
from app.domain.imports import IMPORT_RATIONALE, SHEET_RISKS
from app.infrastructure.db.models import ImportBatch, MitigatingAction, Risk, RiskCategory
from app.infrastructure.db.tenant_session import tenant_transaction
from tests.integration.factories import create_tenant
from tests.integration.test_phase4_api import Factory, V, _tid, _validate, admin_of
from tests.integration.test_phase6_api import Env, _env
from tests.unit.test_phase9_import import ACTION, FULL_RISK, workbook_bytes

pytestmark = [pytest.mark.integration, pytest.mark.anyio]

PREVIEW = "/units/{unitType}/{unitId}/imports/preview"
BATCH = "/imports/batches/{batchId}"
CONFIRM = "/imports/batches/{batchId}/confirm"


async def _catalog_names(api: httpx.AsyncClient, env: Env) -> tuple[str, str]:
    """Unikke tenantkatalogværdier, som filen kan matche case-insensitivt."""
    suffix = uuid.uuid4().hex[:6]
    names = (f"Tid {suffix}", f"Leverandør {suffix}")
    for path, name in (("risk-objectives", names[0]), ("risk-categories", names[1])):
        response = await api.post(
            f"{V}/tenants/{_tid(env.tenant)}/{path}", headers=env.admin.post(), json={"name": name}
        )
        assert response.status_code == 201, response.text
    return names


def _risk(objective: str, category: str, **overrides: Any) -> dict[str, Any]:
    return {**FULL_RISK, "objective": objective.upper(), "category": f"  {category} ", **overrides}


async def _preview(
    api: httpx.AsyncClient,
    env: Env,
    data: bytes,
    *,
    actor: Any = None,
    key: str | None = None,
    name: str = "risici.xlsx",
    spec: dict[str, Any] | None = None,
) -> httpx.Response:
    response = await api.post(
        f"{V}/units/PROJECT/{env.unit_id}/imports/preview",
        headers=(actor or env.user).post(key),
        files={"file": (name, data, "application/octet-stream")},
    )
    if spec is not None:
        _validate(spec, PREVIEW, "post", response)
    return response


async def _confirm(
    api: httpx.AsyncClient,
    env: Env,
    batch_id: str,
    *,
    actor: Any = None,
    accept_duplicate: bool = False,
    objectives: list[dict[str, Any]] | None = None,
    categories: list[dict[str, Any]] | None = None,
) -> httpx.Response:
    return await api.post(
        f"{V}/imports/batches/{batch_id}/confirm",
        headers=(actor or env.user).post(),
        json={
            "acceptDuplicate": accept_duplicate,
            "objectiveResolutions": objectives or [],
            "categoryResolutions": categories or [],
        },
    )


async def _owned(api: httpx.AsyncClient, env: Env) -> list[dict[str, Any]]:
    response = await api.get(
        f"{V}/units/PROJECT/{env.unit_id}/risks", headers=env.user.headers(), params={"limit": 200}
    )
    assert response.status_code == 200, response.text
    return list(response.json()["items"])


async def _count(factory: Factory, env: Env, model: Any) -> int:
    async with tenant_transaction(factory, env.tenant.scope) as tx:
        return int(await tx.session.scalar(select(func.count()).select_from(model)) or 0)


# --------------------------------------------------------------------------- skabelon


async def test_template_download_is_localized_xlsx(
    api: httpx.AsyncClient, session_factory: Factory
) -> None:
    env = await _env(api, session_factory)
    response = await api.get(
        f"{V}/imports/template", headers=env.user.headers(), params={"language": "da"}
    )
    assert response.status_code == 200
    assert response.headers["content-type"].startswith(
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    assert "attachment" in response.headers["content-disposition"]
    workbook = load_workbook(io.BytesIO(response.content))
    assert workbook[SHEET_RISKS]["B1"].value == "Titel"


# --------------------------------------------------------------------------- hovedflow


async def test_preview_and_confirm_create_risks_actions_drafts_and_local_catalog(
    api: httpx.AsyncClient, session_factory: Factory, openapi_spec: dict[str, Any]
) -> None:
    """IMP-001–IMP-008, IMP-015/016; F9-01–F9-04, F9-09."""
    env = await _env(api, session_factory)
    objective, category = await _catalog_names(api, env)
    tenant_categories_before = (
        await api.get(
            f"{V}/tenants/{_tid(env.tenant)}/risk-categories",
            headers=env.admin.headers(),
            params={"limit": 200},
        )
    ).json()["items"]
    data = workbook_bytes(
        [
            _risk(objective, category, targetP=2, targetI=2),
            _risk(objective, "Ny kategori", reference="R2", status="Accepted"),
            _risk(objective, category, reference="R3", cause=None),
        ],
        [
            ACTION,
            {**ACTION, "description": "Aflyst plan", "status": "Cancelled"},
            {**ACTION, "reference": "R2", "deadline": date.today() - timedelta(days=3)},
        ],
    )
    preview = await _preview(api, env, data, spec=openapi_spec)
    assert preview.status_code == 200, preview.text
    body = preview.json()
    assert (body["riskCount"], body["actionCount"], body["draftCount"]) == (3, 3, 1)
    assert body["canConfirm"] is True and body["isDuplicate"] is False
    assert body["unknownObjectives"] == [] and body["unknownCategories"] == ["Ny kategori"]
    assert [r["willBeDraft"] for r in body["rows"]] == [False, False, True]
    assert [r["status"] for r in body["rows"]] == ["MITIGATING", "ACCEPTED", "DRAFT"]
    assert body["rows"][0]["residualScore"] == 12 and body["rows"][2]["residualScore"] is None
    assert {i["code"] for i in body["issues"]} >= {"WILL_BE_DRAFT", "UNKNOWN_CATALOG_VALUE"}
    assert not any(i["severity"] == "ERROR" for i in body["issues"])

    fetched = await api.get(f"{V}/imports/batches/{body['batchId']}", headers=env.user.headers())
    assert fetched.status_code == 200
    _validate(openapi_spec, BATCH, "get", fetched)
    assert fetched.json()["rows"] == body["rows"]

    # Uløst ukendt værdi blokerer bekræftelsen (IMP-015/017).
    unresolved = await _confirm(api, env, body["batchId"])
    assert unresolved.status_code == 422
    assert unresolved.json()["errors"][0]["path"] == "body.categoryResolutions"

    confirmed = await _confirm(
        api,
        env,
        body["batchId"],
        categories=[{"sourceValue": "ny KATEGORI", "resolution": "CREATE_LOCAL"}],
    )
    assert confirmed.status_code == 200, confirmed.text
    _validate(openapi_spec, CONFIRM, "post", confirmed)
    assert confirmed.json() == {
        "batchId": body["batchId"],
        "createdRiskCount": 3,
        "createdActionCount": 3,
        "draftCount": 1,
    }

    owned = await _owned(api, env)
    by_status = sorted(r["status"] for r in owned)
    assert by_status == ["ACCEPTED", "DRAFT", "MITIGATING"]
    mitigating = next(r for r in owned if r["status"] == "MITIGATING")
    detail = (await api.get(f"{V}/risks/{mitigating['id']}", headers=env.user.headers())).json()
    assert detail["owner"]["id"] == env.user_id  # F9-03
    assert detail["target"]["probability"] == 2
    history = (
        await api.get(f"{V}/risks/{mitigating['id']}/assessments", headers=env.user.headers())
    ).json()["items"]
    assert len(history) == 1
    assert IMPORT_RATIONALE in str(history[0])  # F9-01
    actions = (
        await api.get(f"{V}/risks/{mitigating['id']}/actions", headers=env.user.headers())
    ).json()["items"]
    assert {a["status"] for a in actions} == {"IN_PROGRESS", "CANCELLED"}
    assert all(a["responsibleUser"]["id"] == env.user_id for a in actions)
    active_action = next(a["id"] for a in actions if a["status"] == "IN_PROGRESS")
    assert history[0]["targetActionIds"] == [active_action]  # F9-04

    # Lokal kategori oprettet for enheden; tenantkataloget er uændret (IMP-016).
    tenant_categories_after = (
        await api.get(
            f"{V}/tenants/{_tid(env.tenant)}/risk-categories",
            headers=env.admin.headers(),
            params={"limit": 200},
        )
    ).json()["items"]
    assert len(tenant_categories_after) == len(tenant_categories_before)
    unit_categories = (
        await api.get(
            f"{V}/units/PROJECT/{env.unit_id}/risk-categories",
            headers=env.user.headers(),
            params={"limit": 200},
        )
    ).json()["items"]
    assert any(c["name"] == "Ny kategori" for c in unit_categories)

    # Batchen er afsluttet; ny bekræftelse afvises, og preview kan ikke længere bekræftes.
    again = await _confirm(api, env, body["batchId"], accept_duplicate=True)
    assert again.status_code == 409
    refetched = (
        await api.get(f"{V}/imports/batches/{body['batchId']}", headers=env.user.headers())
    ).json()
    assert refetched["canConfirm"] is False


async def test_duplicate_file_requires_explicit_acceptance_and_creates_new_risks(
    api: httpx.AsyncClient, session_factory: Factory, openapi_spec: dict[str, Any]
) -> None:
    """IMP-011–IMP-013, F9-08."""
    env = await _env(api, session_factory)
    objective, category = await _catalog_names(api, env)
    data = workbook_bytes([_risk(objective, category)])
    first = (await _preview(api, env, data)).json()
    assert (await _confirm(api, env, first["batchId"])).status_code == 200

    second = await _preview(api, env, data, name="andet-navn.xlsx", spec=openapi_spec)
    body = second.json()
    assert body["isDuplicate"] is True and body["canConfirm"] is True
    assert "DUPLICATE_FILE" in {i["code"] for i in body["issues"]}
    refused = await _confirm(api, env, body["batchId"])
    assert refused.status_code == 409
    _validate(openapi_spec, CONFIRM, "post", refused)
    assert len(await _owned(api, env)) == 1
    accepted = await _confirm(api, env, body["batchId"], accept_duplicate=True)
    assert accepted.status_code == 200
    assert len(await _owned(api, env)) == 2  # aldrig fletning (IMP-013)


async def test_blocking_errors_prevent_confirmation(
    api: httpx.AsyncClient, session_factory: Factory, openapi_spec: dict[str, Any]
) -> None:
    """IMP-003, F9-02: Closed kan ikke importeres."""
    env = await _env(api, session_factory)
    objective, category = await _catalog_names(api, env)
    data = workbook_bytes([_risk(objective, category, status="Closed")])
    body = (await _preview(api, env, data, spec=openapi_spec)).json()
    assert body["canConfirm"] is False
    error = next(i for i in body["issues"] if i["severity"] == "ERROR")
    assert (error["code"], error["sheet"], error["row"], error["column"]) == (
        "STATUS_NOT_IMPORTABLE",
        "Risks",
        2,
        "Status",
    )
    response = await _confirm(api, env, body["batchId"])
    assert response.status_code == 409
    assert await _owned(api, env) == []


async def test_failure_mid_confirm_rolls_back_everything(
    api: httpx.AsyncClient,
    session_factory: Factory,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """IMP-008, UX-A31: ingen delvise data – heller ikke lokale katalogposter."""
    env = await _env(api, session_factory)
    objective, category = await _catalog_names(api, env)
    data = workbook_bytes(
        [_risk(objective, "Rul tilbage"), _risk(objective, category, reference="R2")], [ACTION]
    )
    body = (await _preview(api, env, data)).json()
    risks_before = await _count(session_factory, env, Risk)
    actions_before = await _count(session_factory, env, MitigatingAction)
    categories_before = await _count(session_factory, env, RiskCategory)
    calls = 0
    original = import_module._transition

    async def failing(*args: Any, **kwargs: Any) -> Any:
        nonlocal calls
        calls += 1
        if calls == 2:  # efter første risiko er oprettet og aktiveret
            raise RuntimeError("simuleret fejl midt i batchen")
        return await original(*args, **kwargs)

    monkeypatch.setattr(import_module, "_transition", failing)
    failed = await _confirm(
        api,
        env,
        body["batchId"],
        categories=[{"sourceValue": "Rul tilbage", "resolution": "CREATE_LOCAL"}],
    )
    assert failed.status_code == 500 and calls == 2
    assert await _count(session_factory, env, Risk) == risks_before
    assert await _count(session_factory, env, MitigatingAction) == actions_before
    assert await _count(session_factory, env, RiskCategory) == categories_before
    monkeypatch.setattr(import_module, "_transition", original)
    status = await api.get(f"{V}/imports/batches/{body['batchId']}", headers=env.user.headers())
    assert status.json()["canConfirm"] is True  # batchen kan forsøges igen


async def test_expired_preview_is_rejected(
    api: httpx.AsyncClient, session_factory: Factory
) -> None:
    """CR-2026-12-03: bekræftelse efter `expires_at` afvises (F9-07)."""
    env = await _env(api, session_factory)
    objective, category = await _catalog_names(api, env)
    body = (await _preview(api, env, workbook_bytes([_risk(objective, category)]))).json()
    async with tenant_transaction(session_factory, env.tenant.scope) as tx:
        await tx.session.execute(
            update(ImportBatch)
            .where(ImportBatch.id == uuid.UUID(body["batchId"]))
            .values(expires_at=func.now() - timedelta(minutes=1))
        )
    response = await _confirm(api, env, body["batchId"])
    assert response.status_code == 409
    assert "expired" in response.json()["detail"]
    assert await _owned(api, env) == []


async def test_ambiguous_catalog_value_requires_mapping(
    api: httpx.AsyncClient, session_factory: Factory
) -> None:
    """IMP-017, F9-10: tenant- og lokal post med samme navn."""
    env = await _env(api, session_factory)
    objective, _ = await _catalog_names(api, env)
    tenant_cat = await api.post(
        f"{V}/tenants/{_tid(env.tenant)}/risk-categories",
        headers=env.admin.post(),
        json={"name": "Dublet"},
    )
    local_cat = await api.post(
        f"{V}/units/PROJECT/{env.unit_id}/risk-categories",
        headers=env.unit_admin.post(),
        json={"name": "dublet"},
    )
    assert tenant_cat.status_code == local_cat.status_code == 201, local_cat.text
    body = (await _preview(api, env, workbook_bytes([_risk(objective, "DUBLET")]))).json()
    assert body["unknownCategories"] == ["DUBLET"]
    assert "AMBIGUOUS_CATALOG_VALUE" in {i["code"] for i in body["issues"]}
    create = await _confirm(
        api,
        env,
        body["batchId"],
        categories=[{"sourceValue": "DUBLET", "resolution": "CREATE_LOCAL"}],
    )
    assert create.status_code == 422
    foreign = await _confirm(
        api,
        env,
        body["batchId"],
        categories=[
            {"sourceValue": "DUBLET", "resolution": "MAP_EXISTING", "targetId": str(uuid.uuid4())}
        ],
    )
    assert foreign.status_code == 422
    mapped = await _confirm(
        api,
        env,
        body["batchId"],
        categories=[
            {
                "sourceValue": "dublet",
                "resolution": "MAP_EXISTING",
                "targetId": tenant_cat.json()["id"],
            }
        ],
    )
    assert mapped.status_code == 200, mapped.text
    (risk,) = await _owned(api, env)
    detail = (await api.get(f"{V}/risks/{risk['id']}", headers=env.user.headers())).json()
    assert detail["category"]["id"] == tenant_cat.json()["id"]


async def test_non_member_importer(api: httpx.AsyncClient, session_factory: Factory) -> None:
    """F9-03a: virksomhedsadministrator uden medlemskab – ingen ejer; handlinger blokerer."""
    env = await _env(api, session_factory)
    objective, category = await _catalog_names(api, env)
    with_actions = (
        await _preview(
            api, env, workbook_bytes([_risk(objective, category)], [ACTION]), actor=env.admin
        )
    ).json()
    assert with_actions["canConfirm"] is False
    assert "IMPORTER_NOT_UNIT_MEMBER" in {
        i["code"] for i in with_actions["issues"] if i["severity"] == "ERROR"
    }
    risks_only = (
        await _preview(api, env, workbook_bytes([_risk(objective, category)]), actor=env.admin)
    ).json()
    assert risks_only["canConfirm"] is True
    assert (await _confirm(api, env, risks_only["batchId"], actor=env.admin)).status_code == 200
    (risk,) = await _owned(api, env)
    detail = (await api.get(f"{V}/risks/{risk['id']}", headers=env.user.headers())).json()
    assert detail["owner"] is None and detail["status"] == "MITIGATING"


# --------------------------------------------------------------------------- adgang og robusthed


async def test_access_media_type_and_idempotency(
    api: httpx.AsyncClient, session_factory: Factory, openapi_spec: dict[str, Any]
) -> None:
    """Gate E: 404 for usynlig enhed/batch og fremmed tenant; 415; Idempotency-Key."""
    env = await _env(api, session_factory)
    objective, category = await _catalog_names(api, env)
    data = workbook_bytes([_risk(objective, category)])

    outsider = await _preview(api, env, data, actor=env.outsider, spec=openapi_spec)
    assert outsider.status_code == 404
    unknown = await api.post(
        f"{V}/units/PROJECT/{uuid.uuid4()}/imports/preview",
        headers=env.user.post(),
        files={"file": ("a.xlsx", data, "application/octet-stream")},
    )
    assert unknown.status_code == 404

    csv = await _preview(api, env, b"title,risk\nA,B", name="risici.csv", spec=openapi_spec)
    assert csv.status_code == 415
    assert csv.json()["code"] == "UNSUPPORTED_MEDIA_TYPE"

    key = f"key-{uuid.uuid4()}"
    first = await _preview(api, env, data, key=key)
    replay = await _preview(api, env, data, key=key)
    assert first.status_code == replay.status_code == 200
    assert first.json()["batchId"] == replay.json()["batchId"]
    other_file = workbook_bytes([_risk(objective, category, title="Anden")])
    reused = await _preview(api, env, other_file, key=key)
    assert reused.status_code == 409

    batch_id = first.json()["batchId"]
    hidden = await api.get(f"{V}/imports/batches/{batch_id}", headers=env.outsider.headers())
    assert hidden.status_code == 404
    _validate(openapi_spec, BATCH, "get", hidden)
    stranger = admin_of(await create_tenant(session_factory))
    for response in (
        await api.get(f"{V}/imports/batches/{batch_id}", headers=stranger.headers()),
        await _confirm(api, env, batch_id, actor=stranger),
    ):
        assert response.status_code == 404
    assert await _owned(api, env) == []
