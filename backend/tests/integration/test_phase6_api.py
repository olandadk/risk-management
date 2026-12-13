"""Fase 6 end-to-end mod PostgreSQL: risikokladde, kernefelter, vurdering og livscyklus.

Appen kører med runtime-rollen (risk_app). Dækker 06 §6 Fase 6 (regler og exit-kriterier),
CR-2026-12-12-fase6-risks (F6-01–F6-17), Gate C (svar valideret mod 04), Gate E (cross-tenant
via header, path og body-UUID'er) og ADR-0001 (If-Match/412).
"""

import asyncio
import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Any

import httpx
import pytest
from sqlalchemy import func, insert, select, text, update

from app.domain.errors import DomainError
from app.infrastructure.db.enums import ActionScope
from app.infrastructure.db.models import (
    MitigatingAction,
    Risk,
    RiskAssessment,
    RiskAssessmentValue,
    RiskStatusHistory,
    RiskUnitLink,
)
from app.infrastructure.db.repositories.risks import reportable_risk_criteria
from app.infrastructure.db.tenant_session import tenant_transaction
from tests.integration.factories import SeededTenant, create_tenant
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
from tests.integration.test_phase5_api import _matrix_body

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


@dataclass
class Env:
    tenant: SeededTenant
    admin: Actor
    unit: dict[str, Any]
    unit_admin: Actor
    user: Actor
    user_id: str
    outsider: Actor
    outsider_id: str
    objective_id: str
    category_id: str
    matrix: dict[str, Any]

    @property
    def unit_id(self) -> str:
        return str(self.unit["id"])

    @property
    def risks_url(self) -> str:
        return f"{V}/units/PROJECT/{self.unit_id}/risks"


async def _env(api: httpx.AsyncClient, factory: Factory) -> Env:
    tenant = await create_tenant(factory)
    admin = admin_of(tenant)
    unit_admin, unit_admin_body = await _create_member(api, admin, name="Ulla Enhedsadmin")
    unit = await _create_unit(api, admin, "projects", unit_admin_body["id"])
    user, user_body = await _create_member(api, admin, name="Bo Bruger")
    added = await api.post(
        f"{V}/units/PROJECT/{unit['id']}/members",
        headers=admin.post(),
        json={"userId": user_body["id"], "role": "USER"},
    )
    assert added.status_code == 201, added.text
    outsider, outsider_body = await _create_member(api, admin, name="Olga Udenfor")
    matrix = await api.get(f"{V}/units/PROJECT/{unit['id']}/matrix", headers=admin.headers())
    assert matrix.status_code == 200, matrix.text
    suffix = uuid.uuid4().hex[:6]
    objective = await api.post(
        f"{V}/tenants/{_tid(tenant)}/risk-objectives",
        headers=admin.post(),
        json={"name": f"Mål {suffix}"},
    )
    category = await api.post(
        f"{V}/tenants/{_tid(tenant)}/risk-categories",
        headers=admin.post(),
        json={"name": f"Kategori {suffix}"},
    )
    assert objective.status_code == category.status_code == 201
    return Env(
        tenant=tenant,
        admin=admin,
        unit=unit,
        unit_admin=unit_admin,
        user=user,
        user_id=user_body["id"],
        outsider=outsider,
        outsider_id=outsider_body["id"],
        objective_id=objective.json()["id"],
        category_id=category.json()["id"],
        matrix=matrix.json(),
    )


async def _draft(
    api: httpx.AsyncClient, env: Env, actor: Actor | None = None, **body: Any
) -> dict[str, Any]:
    payload = {"title": "Leverandørsvigt", "riskEvent": "Leverandør leverer ikke", **body}
    response = await api.post(env.risks_url, headers=(actor or env.user).post(), json=payload)
    assert response.status_code == 201, response.text
    return response.json()


async def _get(api: httpx.AsyncClient, env: Env, risk_id: str) -> dict[str, Any]:
    response = await api.get(f"{V}/risks/{risk_id}", headers=env.user.headers())
    assert response.status_code == 200, response.text
    return response.json()


async def _complete(api: httpx.AsyncClient, env: Env, risk: dict[str, Any]) -> dict[str, Any]:
    response = await api.patch(
        f"{V}/risks/{risk['id']}",
        headers=env.user.patch(risk["version"]),
        json={
            "objectiveId": env.objective_id,
            "categoryId": env.category_id,
            "cause": "Én leverandør",
            "consequence": "Forsinkelse",
        },
    )
    assert response.status_code == 200, response.text
    return response.json()


def _rating(p: int, i: int, rationale: str = "Begrundelse") -> dict[str, Any]:
    return {"probability": p, "impact": i, "rationale": rationale}


async def _assess(
    api: httpx.AsyncClient,
    env: Env,
    risk_id: str,
    *,
    inherent: tuple[int, int] = (4, 4),
    residual: tuple[int, int] = (2, 3),
    target: tuple[int, int] | None = None,
    action_ids: list[str] | None = None,
    actor: Actor | None = None,
    unit_id: str | None = None,
) -> httpx.Response:
    body: dict[str, Any] = {
        "assessmentUnitType": "PROJECT",
        "assessmentUnitId": unit_id or env.unit_id,
        "inherent": _rating(*inherent),
        "residual": _rating(*residual),
    }
    if target is not None:
        body["target"] = _rating(*target)
    if action_ids is not None:
        body["targetActionIds"] = action_ids
    return await api.post(
        f"{V}/risks/{risk_id}/assessments", headers=(actor or env.user).post(), json=body
    )


async def _active_risk(api: httpx.AsyncClient, env: Env, **body: Any) -> dict[str, Any]:
    risk = await _complete(api, env, await _draft(api, env, **body))
    assert (await _assess(api, env, risk["id"])).status_code == 201
    risk = await _get(api, env, risk["id"])
    response = await api.post(
        f"{V}/risks/{risk['id']}/activate", headers=_lifecycle(env.user, risk["version"])
    )
    assert response.status_code == 200, response.text
    return response.json()


def _lifecycle(actor: Actor, version: int, key: str | None = None) -> dict[str, str]:
    return {**actor.post(key), "If-Match": f'"{version}"'}


def _cell_color(matrix: dict[str, Any], p: int, i: int) -> str:
    return next(c["color"] for c in matrix["cells"] if (c["probability"], c["impact"]) == (p, i))


async def _add_action(factory: Factory, env: Env, risk_id: str) -> str:
    async with tenant_transaction(factory, env.tenant.scope) as tx:
        action_id = (
            await tx.session.execute(
                insert(MitigatingAction)
                .values(
                    tenant_id=env.tenant.scope.tenant_id,
                    risk_id=uuid.UUID(risk_id),
                    scope=ActionScope.COMMON,
                    description="Find alternativ leverandør",
                    responsible_user_id=uuid.UUID(env.user_id),
                    deadline=date.today() + timedelta(days=30),
                    expected_effect="Lavere sandsynlighed",
                    created_by=env.tenant.admin_user_id,
                    updated_by=env.tenant.admin_user_id,
                )
                .returning(MitigatingAction.id)
            )
        ).scalar_one()
    return str(action_id)


def _error_paths(response: httpx.Response) -> set[str]:
    return {e["path"] for e in response.json().get("errors") or []}


# --------------------------------------------------------------------------- kladde og Risk ID


async def test_draft_gets_permanent_risk_id_and_audit(
    api: httpx.AsyncClient, session_factory: Factory, openapi_spec: dict[str, Any]
) -> None:
    env = await _env(api, session_factory)
    response = await api.post(
        env.risks_url,
        headers=env.user.post(),
        json={"title": "Leverandørsvigt", "riskEvent": "Foreløbig hændelse"},
    )
    assert response.status_code == 201, response.text
    _validate(openapi_spec, "/units/{unitType}/{unitId}/risks", "post", response)
    first = response.json()
    assert first["riskCode"] == f"{env.unit['code']}-001"
    assert first["status"] == "DRAFT" and first["isDraft"] is True
    assert first["isDeleted"] is False and first["linkedUnits"] == []
    assert first["residual"] is None and first["lastAssessedAt"] is None
    assert first["ownerUnit"]["id"] == env.unit_id

    second = await _draft(api, env)
    assert second["riskCode"] == f"{env.unit['code']}-002"
    assert await _audit_count(session_factory, env.tenant, "risk.created") == 2

    get = await api.get(f"{V}/risks/{first['id']}", headers=env.user.headers())
    _validate(openapi_spec, "/risks/{riskId}", "get", get)
    assert get.json()["riskCode"] == first["riskCode"]

    for body in (
        {"title": "x"},
        {"title": "  ", "riskEvent": "y"},
        {"title": "x", "riskEvent": "   "},
        {"title": "x" * 301, "riskEvent": "y"},
    ):
        bad = await api.post(env.risks_url, headers=env.user.post(), json=body)
        assert bad.status_code == 422, body
        _validate(openapi_spec, "/units/{unitType}/{unitId}/risks", "post", bad)


async def test_concurrent_drafts_get_distinct_risk_ids(
    api: httpx.AsyncClient, session_factory: Factory
) -> None:
    env = await _env(api, session_factory)
    responses = await asyncio.gather(
        *(
            api.post(
                env.risks_url,
                headers=env.user.post(),
                json={"title": f"Risiko {n}", "riskEvent": "Hændelse"},
            )
            for n in range(20)
        )
    )
    assert {r.status_code for r in responses} == {201}
    codes = {r.json()["riskCode"] for r in responses}
    assert codes == {f"{env.unit['code']}-{n:03d}" for n in range(1, 21)}


async def test_idempotent_draft_creation(api: httpx.AsyncClient, session_factory: Factory) -> None:
    env = await _env(api, session_factory)
    body = {"title": "Samme", "riskEvent": "Hændelse"}
    headers = env.user.post("key-draft-1")
    first = await api.post(env.risks_url, headers=headers, json=body)
    replay = await api.post(env.risks_url, headers=headers, json=body)
    assert first.status_code == replay.status_code == 201
    assert first.json() == replay.json()
    reused = await api.post(env.risks_url, headers=headers, json={**body, "title": "Anden"})
    assert reused.status_code == 409


# --------------------------------------------------------------------------- opdatering


async def test_update_risk_validation_and_concurrency(
    api: httpx.AsyncClient, session_factory: Factory, openapi_spec: dict[str, Any]
) -> None:
    env = await _env(api, session_factory)
    risk = await _draft(api, env)
    url = f"{V}/risks/{risk['id']}"

    stale = await api.patch(url, headers=env.user.patch(risk["version"] + 1), json={"title": "x"})
    assert stale.status_code == 412
    _validate(openapi_spec, "/risks/{riskId}", "patch", stale)
    assert (await api.patch(url, headers=env.user.patch(1), json={})).status_code == 422
    assert (
        await api.patch(url, headers=env.user.patch(1), json={"title": None})
    ).status_code == 422

    # F6-07: ansvarlig skal være aktivt medlem af ejerenheden.
    bad_owner = await api.patch(
        url, headers=env.user.patch(risk["version"]), json={"ownerUserId": env.outsider_id}
    )
    assert bad_owner.status_code == 422
    assert _error_paths(bad_owner) == {"body.ownerUserId"}

    # F6-07: lokalt Objective fra en anden enhed afvises.
    other = await _create_unit(api, env.admin, "projects", str(env.tenant.admin_user_id))
    local = await api.post(
        f"{V}/units/PROJECT/{other['id']}/risk-objectives",
        headers=env.admin.post(),
        json={"name": "Fremmed lokalt mål"},
    )
    foreign = await api.patch(
        url, headers=env.user.patch(risk["version"]), json={"objectiveId": local.json()["id"]}
    )
    assert foreign.status_code == 422

    ok = await api.patch(
        url,
        headers=env.user.patch(risk["version"]),
        json={
            "title": "Ny titel",
            "ownerUserId": env.user_id,
            "nextReviewDate": "2020-01-01",
            "objectiveId": env.objective_id,
        },
    )
    assert ok.status_code == 200, ok.text
    _validate(openapi_spec, "/risks/{riskId}", "patch", ok)
    body = ok.json()
    assert body["title"] == "Ny titel" and body["owner"]["id"] == env.user_id
    assert body["objective"]["id"] == env.objective_id
    assert body["version"] == risk["version"] + 1
    # Kladder er aldrig overskredne (F6-08).
    assert body["isReviewOverdue"] is False
    assert await _audit_count(session_factory, env.tenant, "risk.updated") == 1

    # OBJ-007: et inaktivt Objective kan ikke vælges, men et eksisterende valg bevares.
    deactivated = await api.post(
        f"{V}/tenants/{_tid(env.tenant)}/risk-objectives",
        headers=env.admin.post(),
        json={"name": f"Inaktivt {uuid.uuid4().hex[:4]}"},
    )
    patched = await api.patch(
        f"{V}/risk-objectives/{deactivated.json()['id']}",
        headers=env.admin.patch(deactivated.json()["version"]),
        json={"isActive": False},
    )
    assert patched.status_code == 200
    inactive = await api.patch(
        url,
        headers=env.user.patch(body["version"]),
        json={"objectiveId": deactivated.json()["id"]},
    )
    assert inactive.status_code == 422


# --------------------------------------------------------------------------- aktivering


async def test_activation_requires_checklist_and_saved_assessment(
    api: httpx.AsyncClient, session_factory: Factory, openapi_spec: dict[str, Any]
) -> None:
    env = await _env(api, session_factory)
    risk = await _draft(api, env)
    activate = f"{V}/risks/{risk['id']}/activate"

    missing = await api.post(activate, headers=_lifecycle(env.user, risk["version"]))
    assert missing.status_code == 422
    _validate(openapi_spec, "/risks/{riskId}/activate", "post", missing)
    assert _error_paths(missing) == {
        "risk.objectiveId",
        "risk.categoryId",
        "risk.cause",
        "risk.consequence",
        "assessment.inherent",
        "assessment.residual",
    }

    risk = await _complete(api, env, risk)
    only_assessment = await api.post(activate, headers=_lifecycle(env.user, risk["version"]))
    assert _error_paths(only_assessment) == {"assessment.inherent", "assessment.residual"}

    assert (await _assess(api, env, risk["id"])).status_code == 201
    risk = await _get(api, env, risk["id"])
    assert risk["status"] == "DRAFT" and risk["residual"] is not None
    assert risk["lastAssessedAt"] is not None

    stale = await api.post(activate, headers=_lifecycle(env.user, risk["version"] + 5))
    assert stale.status_code == 412

    headers = _lifecycle(env.user, risk["version"], key="key-activate-1")
    ok = await api.post(activate, headers=headers)
    assert ok.status_code == 200, ok.text
    _validate(openapi_spec, "/risks/{riskId}/activate", "post", ok)
    assert ok.json()["status"] == "OPEN" and ok.json()["isDraft"] is False
    # Replay giver samme svar uden ny mutation; ny nøgle giver 409 (allerede aktiv).
    replay = await api.post(activate, headers=headers)
    assert replay.status_code == 200 and replay.json() == ok.json()
    again = await api.post(activate, headers=_lifecycle(env.user, ok.json()["version"]))
    assert again.status_code == 409
    assert await _audit_count(session_factory, env.tenant, "risk.activated") == 1

    # F6-07: en aktiv risiko kan ikke få obligatoriske felter nulstillet.
    cleared = await api.patch(
        f"{V}/risks/{risk['id']}",
        headers=env.user.patch(ok.json()["version"]),
        json={"cause": None, "categoryId": None},
    )
    assert cleared.status_code == 422
    assert _error_paths(cleared) == {"body.cause", "body.categoryId"}

    async with tenant_transaction(session_factory, env.tenant.scope) as tx:
        history = (
            await tx.session.execute(
                select(RiskStatusHistory.from_status, RiskStatusHistory.to_status)
                .where(RiskStatusHistory.risk_id == uuid.UUID(risk["id"]))
                .order_by(RiskStatusHistory.id)
            )
        ).all()
    assert [(str(f) if f else None, str(t)) for f, t in history] == [
        (None, "draft"),
        ("draft", "open"),
    ]


# --------------------------------------------------------------------------- vurdering


async def test_assessment_versions_colors_and_immutability(
    api: httpx.AsyncClient, session_factory: Factory, openapi_spec: dict[str, Any]
) -> None:
    env = await _env(api, session_factory)
    risk = await _draft(api, env)
    url = f"{V}/risks/{risk['id']}/assessments"

    first = await _assess(api, env, risk["id"], inherent=(5, 4), residual=(3, 2))
    assert first.status_code == 201, first.text
    _validate(openapi_spec, "/risks/{riskId}/assessments", "post", first)
    body = first.json()
    assert body["versionNumber"] == 1 and body["target"] is None
    assert body["matrixVersionId"] == env.matrix["id"]
    assert body["inherent"]["score"] == 20 and body["residual"]["score"] == 6
    # Farve fra den konkrete matrixcelle (MAT-005), ikke scoreintervaller.
    assert body["inherent"]["savedColor"] == _cell_color(env.matrix, 5, 4)
    assert body["residual"]["currentColor"] == _cell_color(env.matrix, 3, 2)
    assert body["savedBy"]["id"] == env.user_id

    # Validering: Target kræver handling (F6-13), blank begrundelse, ukendt handling.
    no_action = await _assess(api, env, risk["id"], target=(1, 2))
    assert no_action.status_code == 422 and _error_paths(no_action) == {"body.targetActionIds"}
    blank = await api.post(
        url,
        headers=env.user.post(),
        json={
            "assessmentUnitType": "PROJECT",
            "assessmentUnitId": env.unit_id,
            "inherent": _rating(1, 1, "  "),
            "residual": _rating(1, 1),
        },
    )
    assert blank.status_code == 422 and _error_paths(blank) == {"body.inherent.rationale"}
    unknown = await _assess(api, env, risk["id"], target=(1, 2), action_ids=[str(uuid.uuid4())])
    assert unknown.status_code == 422
    out_of_range = await _assess(api, env, risk["id"], inherent=(6, 1))
    assert out_of_range.status_code == 422

    action_id = await _add_action(session_factory, env, risk["id"])
    second = await _assess(api, env, risk["id"], target=(1, 2), action_ids=[action_id])
    assert second.status_code == 201, second.text
    assert second.json()["versionNumber"] == 2
    assert second.json()["targetActionIds"] == [action_id]
    assert second.json()["target"]["score"] == 2

    current = await api.get(
        f"{url}/current",
        headers=env.user.headers(),
        params={"assessmentUnitType": "PROJECT", "assessmentUnitId": env.unit_id},
    )
    assert current.status_code == 200
    _validate(openapi_spec, "/risks/{riskId}/assessments/current", "get", current)
    assert current.json()["versionNumber"] == 2
    wrong_type = await api.get(
        f"{url}/current",
        headers=env.user.headers(),
        params={"assessmentUnitType": "PROGRAM", "assessmentUnitId": env.unit_id},
    )
    assert wrong_type.status_code == 404

    history = await api.get(url, headers=env.user.headers(), params={"limit": 1})
    _validate(openapi_spec, "/risks/{riskId}/assessments", "get", history)
    assert [a["versionNumber"] for a in history.json()["items"]] == [2]
    assert history.json()["meta"]["hasMore"] is True
    page2 = await api.get(
        url,
        headers=env.user.headers(),
        params={"limit": 1, "cursor": history.json()["meta"]["nextCursor"]},
    )
    assert [a["versionNumber"] for a in page2.json()["items"]] == [1]
    assert await _audit_count(session_factory, env.tenant, "risk_assessment.saved") == 2

    # ASM-004/Exit: gemte vurderinger og værdier kan ikke ændres eller slettes.
    for stmt in (
        update(RiskAssessmentValue).values(probability=1),
        update(RiskAssessment).values(version_no=9),
        text("DELETE FROM risk_management.risk_assessments"),
        update(RiskStatusHistory).values(reason="x"),
    ):
        with pytest.raises(DomainError):
            async with tenant_transaction(session_factory, env.tenant.scope) as tx:
                await tx.session.execute(stmt)


async def test_new_matrix_changes_current_but_not_saved_color(
    api: httpx.AsyncClient, session_factory: Factory
) -> None:
    """MAT-021/MAT-023 og F6-10: aktuel farve følger enhedens gældende (evt. lokale) matrix."""
    env = await _env(api, session_factory)
    risk = await _draft(api, env)
    saved = (await _assess(api, env, risk["id"], residual=(2, 3))).json()
    original = saved["residual"]["savedColor"]
    other = next(z for z in ("GREEN", "YELLOW", "ORANGE", "RED") if z != original)

    published = await api.post(
        f"{V}/tenants/{_tid(env.tenant)}/matrix",
        headers=env.admin.post(),
        json=_matrix_body(other),
    )
    assert published.status_code == 201, published.text
    detail = await _get(api, env, risk["id"])
    assert detail["residual"]["savedColor"] == original
    assert detail["residual"]["currentColor"] == other

    local_color = next(
        z for z in ("GREEN", "YELLOW", "ORANGE", "RED") if z not in (original, other)
    )
    local = await api.post(
        f"{V}/units/PROJECT/{env.unit_id}/matrix",
        headers=env.admin.post(),
        json={"mode": "CREATE_LOCAL_COPY", "matrix": _matrix_body(local_color)},
    )
    assert local.status_code in (200, 201), local.text
    detail = await _get(api, env, risk["id"])
    assert detail["residual"]["savedColor"] == original
    assert detail["residual"]["currentColor"] == local_color

    # F6-10 (rettet ved migration 0006): viewet vælger nu enhedens lokale matrix, og
    # v_current_risk_assessment_values.current_zone stemmer med API'ets currentColor.
    async with tenant_transaction(session_factory, env.tenant.scope) as tx:
        view_zone = await tx.session.scalar(
            text(
                "SELECT current_zone FROM risk_management.v_current_risk_assessment_values "
                "WHERE tenant_id = :t AND risk_id = :r AND assessment_type = 'residual'"
            ),
            {"t": env.tenant.scope.tenant_id, "r": uuid.UUID(risk["id"])},
        )
        is_local = await tx.session.scalar(
            text(
                "SELECT is_local FROM risk_management.v_effective_matrix_versions "
                "WHERE tenant_id = :t AND unit_id = :u"
            ),
            {"t": env.tenant.scope.tenant_id, "u": uuid.UUID(env.unit_id)},
        )
    assert str(view_zone).upper() == local_color
    assert is_local is True


# --------------------------------------------------------------------------- status/luk/genåbn


async def test_status_close_and_reopen(
    api: httpx.AsyncClient, session_factory: Factory, openapi_spec: dict[str, Any]
) -> None:
    env = await _env(api, session_factory)
    draft = await _draft(api, env)
    rid = draft["id"]
    status_url, close_url, reopen_url = (
        f"{V}/risks/{rid}/status",
        f"{V}/risks/{rid}/close",
        f"{V}/risks/{rid}/reopen",
    )

    # F6-03: kladder skifter ikke status og lukkes ikke direkte.
    on_draft = await api.post(
        status_url, headers=_lifecycle(env.user, draft["version"]), json={"status": "OPEN"}
    )
    assert on_draft.status_code == 409
    _validate(openapi_spec, "/risks/{riskId}/status", "post", on_draft)
    close_draft = await api.post(
        close_url, headers=_lifecycle(env.user, draft["version"]), json={"reason": "x"}
    )
    assert close_draft.status_code == 409

    risk = await _active_risk(api, env)
    rid = risk["id"]
    status_url, close_url, reopen_url = (
        f"{V}/risks/{rid}/status",
        f"{V}/risks/{rid}/close",
        f"{V}/risks/{rid}/reopen",
    )
    same = await api.post(
        status_url, headers=_lifecycle(env.user, risk["version"]), json={"status": "OPEN"}
    )
    assert same.status_code == 409
    invalid = await api.post(
        status_url, headers=_lifecycle(env.user, risk["version"]), json={"status": "DRAFT"}
    )
    assert invalid.status_code == 422

    mitigating = await api.post(
        status_url,
        headers=_lifecycle(env.user, risk["version"]),
        json={"status": "MITIGATING", "reason": "Handlinger igangsat"},
    )
    assert mitigating.status_code == 200, mitigating.text
    _validate(openapi_spec, "/risks/{riskId}/status", "post", mitigating)
    risk = mitigating.json()
    assert risk["status"] == "MITIGATING"

    no_reason = await api.post(close_url, headers=_lifecycle(env.user, risk["version"]), json={})
    assert no_reason.status_code == 422
    future = (datetime.now(UTC).date() + timedelta(days=2)).isoformat()
    in_future = await api.post(
        close_url,
        headers=_lifecycle(env.user, risk["version"]),
        json={"reason": "Udløbet", "closedOn": future},
    )
    assert in_future.status_code == 422 and _error_paths(in_future) == {"body.closedOn"}

    closed_on = (datetime.now(UTC).date() - timedelta(days=3)).isoformat()
    closed = await api.post(
        close_url,
        headers=_lifecycle(env.user, risk["version"]),
        json={"reason": "Projektet er leveret", "closedOn": closed_on},
    )
    assert closed.status_code == 200, closed.text
    _validate(openapi_spec, "/risks/{riskId}/close", "post", closed)
    risk = closed.json()
    assert risk["status"] == "CLOSED" and risk["closureReason"] == "Projektet er leveret"
    assert risk["closedAt"].startswith(f"{closed_on}T00:00:00")

    # Lukket risiko kan kun genåbnes (RSK-029) og er stadig i registret (REG-009).
    on_closed = await api.post(
        status_url, headers=_lifecycle(env.user, risk["version"]), json={"status": "ACCEPTED"}
    )
    assert on_closed.status_code == 409
    owned = await api.get(env.risks_url, headers=env.user.headers())
    assert rid in {r["id"] for r in owned.json()["items"]}

    reopened = await api.post(reopen_url, headers=_lifecycle(env.user, risk["version"]))
    assert reopened.status_code == 200, reopened.text
    _validate(openapi_spec, "/risks/{riskId}/reopen", "post", reopened)
    assert reopened.json()["status"] == "OPEN"
    assert reopened.json()["closedAt"] is None and reopened.json()["closureReason"] is None
    twice = await api.post(reopen_url, headers=_lifecycle(env.user, reopened.json()["version"]))
    assert twice.status_code == 409

    async with tenant_transaction(session_factory, env.tenant.scope) as tx:
        rows = (
            await tx.session.execute(
                select(RiskStatusHistory.to_status, RiskStatusHistory.reason)
                .where(RiskStatusHistory.risk_id == uuid.UUID(rid))
                .order_by(RiskStatusHistory.id)
            )
        ).all()
    assert [(str(s), r) for s, r in rows] == [
        ("draft", None),
        ("open", None),
        ("mitigating", "Handlinger igangsat"),
        ("closed", "Projektet er leveret"),
        ("open", None),
    ]
    for action in ("risk.status_changed", "risk.closed", "risk.reopened"):
        assert await _audit_count(session_factory, env.tenant, action) == 1


# --------------------------------------------------------------------------- papirkurv


async def test_soft_delete_trash_and_restore_preserve_status_and_relations(
    api: httpx.AsyncClient, session_factory: Factory, openapi_spec: dict[str, Any]
) -> None:
    env = await _env(api, session_factory)
    risk = await _active_risk(api, env)
    risk = (
        await api.post(
            f"{V}/risks/{risk['id']}/status",
            headers=_lifecycle(env.user, risk["version"]),
            json={"status": "MITIGATING"},
        )
    ).json()
    url = f"{V}/risks/{risk['id']}"

    no_reason = await api.request(
        "DELETE", url, headers=env.user.patch(risk["version"]), json={"reason": ""}
    )
    assert no_reason.status_code == 422
    stale = await api.request(
        "DELETE", url, headers=env.user.patch(risk["version"] + 1), json={"reason": "Dublet"}
    )
    assert stale.status_code == 412
    deleted = await api.request(
        "DELETE", url, headers=env.user.patch(risk["version"]), json={"reason": "Dublet"}
    )
    assert deleted.status_code == 204

    owned = await api.get(env.risks_url, headers=env.user.headers())
    assert risk["id"] not in {r["id"] for r in owned.json()["items"]}
    trash = await api.get(f"{V}/units/PROJECT/{env.unit_id}/trash", headers=env.user.headers())
    _validate(openapi_spec, "/units/{unitType}/{unitId}/trash", "get", trash)
    assert [(r["id"], r["status"]) for r in trash.json()["items"]] == [(risk["id"], "MITIGATING")]
    # F6-11 (UX-016): papirkurven viser hvem og hvornår.
    (trashed,) = trash.json()["items"]
    assert trashed["deletedAt"] is not None
    assert trashed["deletedBy"]["id"] == env.user_id
    assert trashed["deletedBy"]["displayName"] == "Bo Bruger"

    detail = await _get(api, env, risk["id"])
    assert detail["isDeleted"] is True and detail["deletedAt"] == trashed["deletedAt"]
    assert detail["deletedBy"]["id"] == env.user_id
    # F6-05: kun gendannelse er tilladt på en slettet risiko.
    edit = await api.patch(url, headers=env.user.patch(detail["version"]), json={"title": "x"})
    assert edit.status_code == 409
    assert (await _assess(api, env, risk["id"])).status_code == 409
    draft = await api.get(
        f"{url}/assessment-drafts", headers=env.user.headers(), params={"unitId": env.unit_id}
    )
    assert draft.status_code == 404
    again = await api.request(
        "DELETE", url, headers=env.user.patch(detail["version"]), json={"reason": "x"}
    )
    assert again.status_code == 409

    restored = await api.post(f"{url}/restore", headers=_lifecycle(env.user, detail["version"]))
    assert restored.status_code == 200, restored.text
    _validate(openapi_spec, "/risks/{riskId}/restore", "post", restored)
    body = restored.json()
    # DEL-005/DEL-008: status, Risk ID, katalog og vurderinger er bevaret.
    assert body["status"] == "MITIGATING" and body["isDeleted"] is False
    assert body["deletedAt"] is None and body["deletedBy"] is None
    assert body["riskCode"] == risk["riskCode"]
    assert body["objective"]["id"] == env.objective_id and body["residual"] is not None
    not_deleted = await api.post(f"{url}/restore", headers=_lifecycle(env.user, body["version"]))
    assert not_deleted.status_code == 409

    assert await _audit_count(session_factory, env.tenant, "risk.deleted") == 1
    assert await _audit_count(session_factory, env.tenant, "risk.restored") == 1
    async with tenant_transaction(session_factory, env.tenant.scope) as tx:
        reason = await tx.session.scalar(
            text(
                "SELECT after_data->>'reason' FROM risk_management.audit_events "
                "WHERE action_type = 'risk.deleted'"
            )
        )
    assert reason == "Dublet"


# --------------------------------------------------------------------------- register


async def test_register_search_filter_sort_and_pagination(
    api: httpx.AsyncClient, session_factory: Factory, openapi_spec: dict[str, Any]
) -> None:
    env = await _env(api, session_factory)
    alpha = await _draft(api, env, title="Alpha", cause="Unik årsag kvæg")
    beta = await _draft(api, env, title="beta", nextReviewDate="2030-01-01")
    active = await _active_risk(api, env, title="Gamma")

    listing = await api.get(env.risks_url, headers=env.user.headers())
    assert listing.status_code == 200
    _validate(openapi_spec, "/units/{unitType}/{unitId}/risks", "get", listing)
    codes = [r["riskCode"] for r in listing.json()["items"]]
    assert codes == sorted(codes) and len(codes) == 3

    search = await api.get(env.risks_url, headers=env.user.headers(), params={"search": "KVÆG"})
    assert [r["id"] for r in search.json()["items"]] == [alpha["id"]]
    by_code = await api.get(
        env.risks_url, headers=env.user.headers(), params={"search": beta["riskCode"]}
    )
    assert [r["id"] for r in by_code.json()["items"]] == [beta["id"]]
    wildcard = await api.get(env.risks_url, headers=env.user.headers(), params={"search": "%"})
    assert wildcard.json()["items"] == []

    drafts = await api.get(env.risks_url, headers=env.user.headers(), params={"status": "DRAFT"})
    assert {r["id"] for r in drafts.json()["items"]} == {alpha["id"], beta["id"]}

    by_score = await api.get(
        env.risks_url,
        headers=env.user.headers(),
        params={"sort": "residualScore", "direction": "desc"},
    )
    assert by_score.json()["items"][0]["id"] == active["id"]
    by_title = await api.get(env.risks_url, headers=env.user.headers(), params={"sort": "title"})
    assert [r["title"] for r in by_title.json()["items"]] == ["Alpha", "beta", "Gamma"]
    by_review = await api.get(
        env.risks_url, headers=env.user.headers(), params={"sort": "nextReviewDate"}
    )
    assert by_review.json()["items"][0]["id"] == beta["id"]

    seen: list[str] = []
    cursor: str | None = None
    while True:
        params: dict[str, Any] = {"limit": 1, "sort": "updatedAt", "direction": "desc"}
        if cursor:
            params["cursor"] = cursor
        page = (await api.get(env.risks_url, headers=env.user.headers(), params=params)).json()
        seen += [r["id"] for r in page["items"]]
        cursor = page["meta"]["nextCursor"]
        if not page["meta"]["hasMore"]:
            break
    assert len(seen) == len(set(seen)) == 3

    first = (await api.get(env.risks_url, headers=env.user.headers(), params={"limit": 1})).json()
    mismatch = await api.get(
        env.risks_url,
        headers=env.user.headers(),
        params={"limit": 1, "sort": "title", "cursor": first["meta"]["nextCursor"]},
    )
    assert mismatch.status_code == 422
    garbage = await api.get(env.risks_url, headers=env.user.headers(), params={"cursor": "%%%"})
    assert garbage.status_code == 422


async def test_reportable_criteria_exclude_drafts_and_deleted(
    api: httpx.AsyncClient, session_factory: Factory
) -> None:
    """Exit-kriterium (F6-15): dashboard/rapport kan ikke se kladder eller slettede risici."""
    env = await _env(api, session_factory)
    await _draft(api, env)
    active = await _active_risk(api, env)
    gone = await _active_risk(api, env)
    deleted = await api.request(
        "DELETE",
        f"{V}/risks/{gone['id']}",
        headers=env.user.patch(gone["version"]),
        json={"reason": "Fejl"},
    )
    assert deleted.status_code == 204
    async with tenant_transaction(session_factory, env.tenant.scope) as tx:
        ids = set(await tx.session.scalars(select(Risk.id).where(*reportable_risk_criteria())))
        total = await tx.session.scalar(select(func.count()).select_from(Risk))
    assert ids == {uuid.UUID(active["id"])} and total == 3


# --------------------------------------------------------------------------- kladder


async def test_assessment_draft_crud_and_if_match(
    api: httpx.AsyncClient, session_factory: Factory, openapi_spec: dict[str, Any]
) -> None:
    env = await _env(api, session_factory)
    risk = await _draft(api, env)
    url = f"{V}/risks/{risk['id']}/assessment-drafts"
    params = {"unitId": env.unit_id}
    path = "/risks/{riskId}/assessment-drafts"

    missing = await api.get(url, headers=env.user.headers(), params=params)
    assert missing.status_code == 404
    body: dict[str, Any] = {
        "unitId": env.unit_id,
        "matrixVersionId": env.matrix["id"],
        "inherent": {"probability": 3},
    }
    no_draft = await api.put(url, headers=env.user.patch(1), json=body)
    assert no_draft.status_code == 412
    _validate(openapi_spec, path, "put", no_draft)

    created = await api.put(url, headers=env.user.headers(**{"If-Match": "*"}), json=body)
    assert created.status_code == 200, created.text
    _validate(openapi_spec, path, "put", created)
    draft = created.json()
    assert draft["version"] == 1 and draft["inherent"] == {"probability": 3}
    assert "residual" not in draft

    star_again = await api.put(url, headers=env.user.headers(**{"If-Match": "*"}), json=body)
    assert star_again.status_code == 412
    updated = await api.put(
        url,
        headers=env.user.patch(1),
        json={**body, "residual": {"probability": 2, "impact": 2, "rationale": "Delvis"}},
    )
    assert updated.status_code == 200
    # PUT er fuld erstatning (F6-12): inherent bevares kun, fordi den er med igen.
    assert updated.json()["version"] == 2 and updated.json()["residual"]["impact"] == 2

    for bad in (
        {**body, "target": {"probability": 2}},
        {**body, "matrixVersionId": str(uuid.uuid4())},
        {**body, "inherent": {}},
        {**body, "extra": True},
    ):
        response = await api.put(url, headers=env.user.patch(2), json=bad)
        assert response.status_code == 422, bad

    got = await api.get(url, headers=env.user.headers(), params=params)
    _validate(openapi_spec, path, "get", got)
    assert got.json()["version"] == 2

    stale = await api.request("DELETE", url, headers=env.user.patch(1), params=params)
    assert stale.status_code == 412
    gone = await api.request("DELETE", url, headers=env.user.patch(2), params=params)
    assert gone.status_code == 200 and gone.json() == {"success": True}
    _validate(openapi_spec, path, "delete", gone)
    assert (await api.get(url, headers=env.user.headers(), params=params)).status_code == 404

    # Kladder danner ingen historik (ASM-001/ASM-002).
    async with tenant_transaction(session_factory, env.tenant.scope) as tx:
        count = await tx.session.scalar(select(func.count()).select_from(RiskAssessment))
    assert count == 0


# --------------------------------------------------------------------------- adgang


async def test_access_policy_and_linked_read_only(
    api: httpx.AsyncClient, session_factory: Factory
) -> None:
    env = await _env(api, session_factory)
    risk = await _draft(api, env)
    url = f"{V}/risks/{risk['id']}"

    # Ikke-medlem af ejerenheden: 404 uden lækage (F6-01, UX-A03).
    assert (await api.get(url, headers=env.outsider.headers())).status_code == 404
    assert (await api.get(env.risks_url, headers=env.outsider.headers())).status_code == 404
    create = await api.post(
        env.risks_url, headers=env.outsider.post(), json={"title": "x", "riskEvent": "y"}
    )
    assert create.status_code == 404

    # Tenantadmin og enhedsadmin må skrive.
    for actor in (env.admin, env.unit_admin):
        current = await _get(api, env, risk["id"])
        ok = await api.patch(
            url, headers=actor.patch(current["version"]), json={"title": f"Af {actor.oid}"}
        )
        assert ok.status_code == 200, ok.text

    # Tilknyttet enhed: fuld læseadgang, men ingen skriveadgang til fælles data (F6-01).
    other = await _create_unit(api, env.admin, "projects", env.outsider_id)
    async with tenant_transaction(session_factory, env.tenant.scope) as tx:
        await tx.session.execute(
            insert(RiskUnitLink).values(
                tenant_id=env.tenant.scope.tenant_id,
                risk_id=uuid.UUID(risk["id"]),
                unit_id=uuid.UUID(other["id"]),
                linked_by=env.tenant.admin_user_id,
            )
        )
    read = await api.get(url, headers=env.outsider.headers())
    assert read.status_code == 200
    assert [link["unit"]["id"] for link in read.json()["linkedUnits"]] == [other["id"]]
    write = await api.patch(
        url, headers=env.outsider.patch(read.json()["version"]), json={"title": "x"}
    )
    assert write.status_code == 403
    # Ejerens vurdering må ikke gemmes af den tilknyttede enhed: ejerenheden er usynlig for
    # kalderen og behandles som ikke-eksisterende (F6-02, UX-A03).
    assert (await _assess(api, env, risk["id"], actor=env.outsider)).status_code == 404


async def test_cross_tenant_manipulation_is_rejected(
    api: httpx.AsyncClient, session_factory: Factory
) -> None:
    env = await _env(api, session_factory)
    other = await _env(api, session_factory)
    risk = await _draft(api, env)
    url = f"{V}/risks/{risk['id']}"

    # Fremmed tenants admin: egen header (404) og manipuleret header (404, ikke medlem).
    assert (await api.get(url, headers=other.admin.headers())).status_code == 404
    assert (
        await api.get(url, headers=other.admin.headers(env.tenant.scope.tenant_id))
    ).status_code == 404
    patch = await api.patch(url, headers=other.admin.patch(risk["version"]), json={"title": "x"})
    assert patch.status_code == 404
    assert (
        await api.get(f"{V}/units/PROJECT/{env.unit_id}/risks", headers=other.admin.headers())
    ).status_code == 404

    # Body-UUID'er fra en anden tenant afvises uden lækage.
    for field, value in (
        ("objectiveId", other.objective_id),
        ("categoryId", other.category_id),
        ("ownerUserId", other.user_id),
    ):
        response = await api.patch(
            url, headers=env.user.patch(risk["version"]), json={field: value}
        )
        assert response.status_code == 422, field
    foreign_unit = await _assess(api, env, risk["id"], unit_id=other.unit_id)
    assert foreign_unit.status_code == 404
    draft = await api.put(
        f"{url}/assessment-drafts",
        headers=env.user.headers(**{"If-Match": "*"}),
        json={"unitId": env.unit_id, "matrixVersionId": other.matrix["id"]},
    )
    assert draft.status_code == 422
