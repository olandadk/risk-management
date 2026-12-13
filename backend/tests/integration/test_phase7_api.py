"""Fase 7 end-to-end mod PostgreSQL: tilknytninger, ejerskifte, handlinger, opfølgning og
dokumentlinks samt tilknyttede enheders egne vurderinger.

Dækker 06 §6 Fase 7 (regler og exit-kriterier: tilknyttet risiko tælles kun hos ejeren;
negative policy-tests for læse-/skriveforskellen; handlinger ændrer aldrig vurderinger),
CR-2026-12-13-fase7-crossunit (F7-01–F7-17), Gate C (svar valideret mod 04) og Gate E
(cross-tenant via header, path og body-UUID'er).
"""

import uuid
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

import httpx
import pytest
from sqlalchemy import func, select

from app.infrastructure.db.models import (
    AuditEvent,
    MitigatingAction,
    MitigatingActionHistory,
    RiskAssessment,
    RiskOwnershipHistory,
)
from app.infrastructure.db.tenant_session import tenant_transaction
from tests.integration.factories import create_tenant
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
from tests.integration.test_phase6_api import (
    Env,
    _active_risk,
    _assess,
    _env,
    _error_paths,
    _get,
    _lifecycle,
    _rating,
)

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


@dataclass
class Cross:
    """Ejerenhed A (fra Fase 6-miljøet) og en anden enhed B med sin egen bruger."""

    env: Env
    unit_b: dict[str, Any]
    user_b: Actor
    user_b_id: str

    @property
    def a(self) -> str:
        return self.env.unit_id

    @property
    def b(self) -> str:
        return str(self.unit_b["id"])


async def _cross(api: httpx.AsyncClient, factory: Factory) -> Cross:
    env = await _env(api, factory)
    user_b, user_b_body = await _create_member(api, env.admin, name="Berit B")
    unit_b = await _create_unit(api, env.admin, "projects", user_b_body["id"])
    return Cross(env=env, unit_b=unit_b, user_b=user_b, user_b_id=user_b_body["id"])


async def _link(
    api: httpx.AsyncClient, cross: Cross, risk_id: str, actor: Actor | None = None
) -> httpx.Response:
    return await api.post(
        f"{V}/risks/{risk_id}/links",
        headers=(actor or cross.env.admin).post(),
        json={"unitType": "PROJECT", "unitId": cross.b},
    )


def _action_body(responsible: str, **overrides: Any) -> dict[str, Any]:
    return {
        "description": "Kvalificér alternativ leverandør",
        "responsibleUserId": responsible,
        "deadline": (date.today() + timedelta(days=14)).isoformat(),
        "status": "NOT_STARTED",
        "expectedEffect": "Lavere sandsynlighed",
        "scope": "COMMON",
        **overrides,
    }


async def _count(factory: Factory, env: Env, model: Any, *where: Any) -> int:
    async with tenant_transaction(factory, env.tenant.scope) as tx:
        return int(
            await tx.session.scalar(select(func.count()).select_from(model).where(*where)) or 0
        )


async def _linked_assessment(
    api: httpx.AsyncClient, cross: Cross, risk_id: str, actor: Actor, **overrides: Any
) -> httpx.Response:
    body = {
        "assessmentUnitType": "PROJECT",
        "assessmentUnitId": cross.b,
        "inherent": _rating(3, 3),
        "residual": _rating(1, 2),
        **overrides,
    }
    return await api.post(
        f"{V}/units/PROJECT/{cross.b}/linked-risks/{risk_id}/assessment",
        headers=actor.post(),
        json=body,
    )


# --------------------------------------------------------------------------- tilknytninger


async def test_links_give_read_access_and_count_only_at_owner(
    api: httpx.AsyncClient, session_factory: Factory, openapi_spec: dict[str, Any]
) -> None:
    """LNK-002, LNK-006, LNK-009, LNK-011; F7-02, F7-03, F7-10."""
    cross = await _cross(api, session_factory)
    env = cross.env
    risk = await _active_risk(api, env)
    url = f"{V}/risks/{risk['id']}"

    # Før tilknytning: B kan hverken se eller tilknytte (404, ingen lækage).
    assert (await api.get(url, headers=cross.user_b.headers())).status_code == 404
    assert (await _link(api, cross, risk["id"], cross.user_b)).status_code == 404

    # Ejerens bruger kan ikke se B (F4-05) → samme 422 som ukendt enhed (F7-02).
    hidden = await _link(api, cross, risk["id"], env.user)
    assert hidden.status_code == 422
    _validate(openapi_spec, "/risks/{riskId}/links", "post", hidden)
    assert _error_paths(hidden) == {"body.unitId"}

    created = await _link(api, cross, risk["id"])
    assert created.status_code == 201, created.text
    _validate(openapi_spec, "/risks/{riskId}/links", "post", created)
    link = created.json()
    assert link["unit"]["id"] == cross.b

    duplicate = await _link(api, cross, risk["id"])
    assert duplicate.status_code == 409
    owner_as_link = await api.post(
        f"{url}/links",
        headers=env.admin.post(),
        json={"unitType": "PROJECT", "unitId": env.unit_id},
    )
    assert owner_as_link.status_code == 422
    wrong_type = await api.post(
        f"{url}/links", headers=env.admin.post(), json={"unitType": "PROGRAM", "unitId": cross.b}
    )
    assert wrong_type.status_code == 422

    listed = await api.get(f"{url}/links", headers=cross.user_b.headers())
    _validate(openapi_spec, "/risks/{riskId}/links", "get", listed)
    assert [item["id"] for item in listed.json()["items"]] == [link["id"]]
    detail = await api.get(url, headers=cross.user_b.headers())
    assert detail.status_code == 200
    assert [u["unit"]["id"] for u in detail.json()["linkedUnits"]] == [cross.b]

    # Tilknyttede risici (UX-006) – tælles ikke i B's egne risici (LNK-006/LNK-011).
    linked = await api.get(
        f"{V}/units/PROJECT/{cross.b}/linked-risks", headers=cross.user_b.headers()
    )
    _validate(openapi_spec, "/units/{unitType}/{unitId}/linked-risks", "get", linked)
    assert [r["id"] for r in linked.json()["items"]] == [risk["id"]]
    assert linked.json()["items"][0]["ownerUnit"]["id"] == env.unit_id
    owned_b = await api.get(f"{V}/units/PROJECT/{cross.b}/risks", headers=cross.user_b.headers())
    assert owned_b.json()["items"] == []
    linked_a = await api.get(
        f"{V}/units/PROJECT/{cross.a}/linked-risks", headers=env.user.headers()
    )
    assert linked_a.json()["items"] == []
    searched = await api.get(
        f"{V}/units/PROJECT/{cross.b}/linked-risks",
        params={"search": "findes-ikke", "status": "OPEN"},
        headers=cross.user_b.headers(),
    )
    assert searched.json()["items"] == []
    hidden_unit = await api.get(
        f"{V}/units/PROJECT/{cross.b}/linked-risks", headers=env.user.headers()
    )
    assert hidden_unit.status_code == 404

    # Læse-/skriveforskel (05 §3.2/§3.3): B kan ikke ændre fælles data.
    assert (
        await api.patch(url, headers=cross.user_b.patch(risk["version"]), json={"title": "x"})
    ).status_code == 403
    assert (
        await api.delete(f"{url}/links/{link['id']}", headers=cross.user_b.headers())
    ).status_code == 403
    assert (await api.get(f"{url}/assessments", headers=cross.user_b.headers())).status_code == 200

    assert await _audit_count(session_factory, env.tenant, "risk_unit_link.created") == 1

    removed = await api.delete(f"{url}/links/{link['id']}", headers=env.user.headers())
    assert removed.status_code == 204
    assert (await api.get(url, headers=cross.user_b.headers())).status_code == 404
    again = await api.delete(f"{url}/links/{link['id']}", headers=env.user.headers())
    assert again.status_code == 404
    _validate(openapi_spec, "/risks/{riskId}/links/{linkId}", "delete", again)
    assert await _audit_count(session_factory, env.tenant, "risk_unit_link.deleted") == 1


# --------------------------------------------------------------------------- tilknyttet vurdering


async def test_linked_unit_assessment_is_not_assessed_until_saved_locally(
    api: httpx.AsyncClient, session_factory: Factory, openapi_spec: dict[str, Any]
) -> None:
    """LNK-004, LNK-010, IAM-008; F7-08. Ejerens vurdering kopieres aldrig."""
    cross = await _cross(api, session_factory)
    env = cross.env
    risk = await _active_risk(api, env)
    assert (await _link(api, cross, risk["id"])).status_code == 201
    path = "/units/{unitType}/{unitId}/linked-risks/{riskId}/assessment"
    url = f"{V}/units/PROJECT/{cross.b}/linked-risks/{risk['id']}/assessment"

    initial = await api.get(url, headers=cross.user_b.headers())
    _validate(openapi_spec, path, "get", initial)
    assert initial.json()["status"] == "NOT_ASSESSED"
    assert initial.json()["assessment"] is None
    assert initial.json()["unit"]["id"] == cross.b

    owner_path = f"{V}/units/PROJECT/{cross.a}/linked-risks/{risk['id']}/assessment"
    assert (await api.get(owner_path, headers=env.user.headers())).status_code == 404
    # Ejerens bruger er ikke medlem af B → B er usynlig → 404.
    assert (await _linked_assessment(api, cross, risk["id"], env.user)).status_code == 404

    mismatch = await _linked_assessment(
        api, cross, risk["id"], cross.user_b, assessmentUnitId=cross.a
    )
    assert mismatch.status_code == 422
    assert _error_paths(mismatch) == {"body.assessmentUnitId"}

    saved = await _linked_assessment(api, cross, risk["id"], cross.user_b)
    assert saved.status_code == 201, saved.text
    _validate(openapi_spec, path, "post", saved)
    body = saved.json()
    assert body["status"] == "ASSESSED"
    assert body["assessment"]["assessmentUnit"]["id"] == cross.b
    assert body["assessment"]["versionNumber"] == 1
    assert body["assessment"]["inherent"]["score"] == 9

    after = await api.get(url, headers=cross.user_b.headers())
    assert after.json()["status"] == "ASSESSED"
    # Ejerens vurdering er uændret (LNK-007, F6-09).
    owner_view = await _get(api, env, risk["id"])
    assert owner_view["inherent"]["score"] == 16
    assert owner_view["residual"]["score"] == 6


# --------------------------------------------------------------------------- handlinger


async def test_actions_common_and_local_scope_permissions_and_history(
    api: httpx.AsyncClient, session_factory: Factory, openapi_spec: dict[str, Any]
) -> None:
    """ACT-001–ACT-006, LNK-005, IAM-008; F7-05. Afslutning ændrer aldrig vurderinger."""
    cross = await _cross(api, session_factory)
    env = cross.env
    risk = await _active_risk(api, env)
    assert (await _link(api, cross, risk["id"])).status_code == 201
    actions_url = f"{V}/risks/{risk['id']}/actions"
    actions_path = "/risks/{riskId}/actions"

    common = await api.post(
        actions_url,
        headers=env.user.post(),
        json=_action_body(env.user_id, relevantUnitIds=[cross.a, cross.b]),
    )
    assert common.status_code == 201, common.text
    _validate(openapi_spec, actions_path, "post", common)
    common_action = common.json()
    assert common_action["scope"] == "COMMON" and common_action["localUnitId"] is None
    assert set(common_action["relevantUnitIds"]) == {cross.a, cross.b}

    # Tilknyttet enhed kan ikke oprette fælles handlinger (05 §7.10).
    forbidden = await api.post(
        actions_url, headers=cross.user_b.post(), json=_action_body(cross.user_b_id)
    )
    assert forbidden.status_code == 403
    _validate(openapi_spec, actions_path, "post", forbidden)

    local_b = await api.post(
        actions_url,
        headers=cross.user_b.post(),
        json=_action_body(
            cross.user_b_id, scope="LOCAL", localUnitType="PROJECT", localUnitId=cross.b
        ),
    )
    assert local_b.status_code == 201, local_b.text
    local_action = local_b.json()
    assert local_action["localUnitId"] == cross.b and local_action["relevantUnitIds"] == []

    for actor, unit in ((cross.user_b, cross.a), (env.user, cross.b)):
        denied = await api.post(
            actions_url,
            headers=actor.post(),
            json=_action_body(
                env.user_id, scope="LOCAL", localUnitType="PROJECT", localUnitId=unit
            ),
        )
        assert denied.status_code == 403, (actor, unit)

    invalid = [
        (_action_body(env.outsider_id), {"body.responsibleUserId"}),
        (_action_body(env.user_id, localUnitId=cross.a), {"body.localUnitId"}),
        (
            _action_body(env.user_id, relevantUnitIds=[str(uuid.uuid4())]),
            {"body.relevantUnitIds"},
        ),
        (
            _action_body(
                env.user_id,
                scope="LOCAL",
                localUnitType="PROJECT",
                localUnitId=cross.a,
                relevantUnitIds=[cross.a],
            ),
            {"body.relevantUnitIds"},
        ),
        (
            _action_body(env.user_id, scope="LOCAL", localUnitType="PROGRAM", localUnitId=cross.a),
            {"body.localUnitType"},
        ),
        (_action_body(env.user_id, description="   "), {"body.description"}),
    ]
    for body, paths in invalid:
        response = await api.post(actions_url, headers=env.user.post(), json=body)
        assert response.status_code == 422, body
        _validate(openapi_spec, actions_path, "post", response)
        assert _error_paths(response) == paths, body

    listed = await api.get(actions_url, headers=cross.user_b.headers())
    _validate(openapi_spec, actions_path, "get", listed)
    assert {a["id"] for a in listed.json()["items"]} == {common_action["id"], local_action["id"]}

    # PATCH-rettigheder følger scope.
    action_url = f"{V}/actions/{common_action['id']}"
    assert (
        await api.patch(action_url, headers=cross.user_b.patch(1), json={"status": "IN_PROGRESS"})
    ).status_code == 403
    assert (
        await api.patch(
            f"{V}/actions/{local_action['id']}",
            headers=env.user.patch(1),
            json={"status": "IN_PROGRESS"},
        )
    ).status_code == 403

    assessments_before = await _count(
        session_factory, env, RiskAssessment, RiskAssessment.risk_id == uuid.UUID(risk["id"])
    )
    risk_before = await _get(api, env, risk["id"])
    completed = await api.patch(
        action_url,
        headers=env.user.patch(common_action["version"]),
        json={"status": "COMPLETED", "deadline": date.today().isoformat()},
    )
    assert completed.status_code == 200, completed.text
    _validate(openapi_spec, "/actions/{actionId}", "patch", completed)
    assert completed.json()["status"] == "COMPLETED"
    assert completed.json()["version"] > common_action["version"]

    # ACT-005: historik pr. ændring; ACT-006/ASM-008: vurderinger røres ikke.
    history = await _count(
        session_factory,
        env,
        MitigatingActionHistory,
        MitigatingActionHistory.action_id == uuid.UUID(common_action["id"]),
    )
    assert history == 2
    async with tenant_transaction(session_factory, env.tenant.scope) as tx:
        completed_at = await tx.session.scalar(
            select(MitigatingAction.completed_at).where(
                MitigatingAction.id == uuid.UUID(common_action["id"])
            )
        )
    assert completed_at is not None
    assert (
        await _count(
            session_factory, env, RiskAssessment, RiskAssessment.risk_id == uuid.UUID(risk["id"])
        )
        == assessments_before
    )
    risk_after = await _get(api, env, risk["id"])
    assert risk_after["residual"] == risk_before["residual"]
    assert risk_after["status"] == risk_before["status"]

    stale = await api.patch(
        action_url, headers=env.user.patch(common_action["version"]), json={"status": "CANCELLED"}
    )
    assert stale.status_code == 412
    _validate(openapi_spec, "/actions/{actionId}", "patch", stale)
    empty = await api.patch(action_url, headers=env.user.patch(1), json={})
    assert empty.status_code == 422
    local_relevant = await api.patch(
        f"{V}/actions/{local_action['id']}",
        headers=cross.user_b.patch(local_action["version"]),
        json={"relevantUnitIds": [cross.b]},
    )
    assert local_relevant.status_code == 422
    reopened = await api.patch(
        action_url,
        headers=env.user.patch(completed.json()["version"]),
        json={"status": "IN_PROGRESS", "relevantUnitIds": [cross.a]},
    )
    assert reopened.status_code == 200, reopened.text
    assert reopened.json()["relevantUnitIds"] == [cross.a]
    assert await _audit_count(session_factory, env.tenant, "mitigating_action.created") == 2
    assert await _audit_count(session_factory, env.tenant, "mitigating_action.updated") == 2

    # F7-03: fjernet tilknytning fjerner relevansen for B; lokale handlinger bevares.
    restored = await api.patch(
        action_url,
        headers=env.user.patch(reopened.json()["version"]),
        json={"relevantUnitIds": [cross.a, cross.b]},
    )
    assert restored.status_code == 200
    link_id = (await _get(api, env, risk["id"]))["linkedUnits"][0]["id"]
    assert (
        await api.delete(f"{V}/risks/{risk['id']}/links/{link_id}", headers=env.user.headers())
    ).status_code == 204
    final = await api.get(actions_url, headers=env.user.headers())
    by_id = {a["id"]: a for a in final.json()["items"]}
    assert by_id[common_action["id"]]["relevantUnitIds"] == [cross.a]
    assert local_action["id"] in by_id


async def test_target_assessment_references_actions(
    api: httpx.AsyncClient, session_factory: Factory, openapi_spec: dict[str, Any]
) -> None:
    """01 §9.1, F6-13 og F7-12 (ophæver F6-18): Target kræver mindst én handling."""
    cross = await _cross(api, session_factory)
    env = cross.env
    risk = await _active_risk(api, env)
    created = await api.post(
        f"{V}/risks/{risk['id']}/actions", headers=env.user.post(), json=_action_body(env.user_id)
    )
    action_id = created.json()["id"]
    missing = await _assess(api, env, risk["id"], target=(1, 2), action_ids=[])
    assert missing.status_code == 422
    saved = await _assess(api, env, risk["id"], target=(1, 2), action_ids=[action_id])
    assert saved.status_code == 201, saved.text
    _validate(openapi_spec, "/risks/{riskId}/assessments", "post", saved)
    assert saved.json()["targetActionIds"] == [action_id]
    assert saved.json()["target"]["score"] == 2


# ------------------------------------------------------------- opfølgning og dokumenter


async def test_follow_up_log_is_append_only_and_owner_written(
    api: httpx.AsyncClient, session_factory: Factory, openapi_spec: dict[str, Any]
) -> None:
    """01 §12.2, FOL-010, FOL-011, LNK-009; F7-06."""
    cross = await _cross(api, session_factory)
    env = cross.env
    risk = await _active_risk(api, env)
    assert (await _link(api, cross, risk["id"])).status_code == 201
    url = f"{V}/risks/{risk['id']}/follow-up-entries"
    path = "/risks/{riskId}/follow-up-entries"

    first = await api.post(
        url, headers=env.user.post(), json={"entryType": "OBSERVATION", "text": "Første"}
    )
    assert first.status_code == 201, first.text
    _validate(openapi_spec, path, "post", first)
    second = await api.post(
        url, headers=env.user.post(), json={"entryType": "DECISION", "text": "Beslutning"}
    )
    assert second.status_code == 201
    assert second.json()["createdBy"]["id"] == env.user_id

    listed = await api.get(url, headers=cross.user_b.headers())
    _validate(openapi_spec, path, "get", listed)
    assert [e["text"] for e in listed.json()["items"]] == ["Beslutning", "Første"]

    denied = await api.post(
        url, headers=cross.user_b.post(), json={"entryType": "COMMENT", "text": "Tilknyttet"}
    )
    assert denied.status_code == 403
    blank = await api.post(url, headers=env.user.post(), json={"entryType": "COMMENT", "text": " "})
    assert blank.status_code == 422
    _validate(openapi_spec, path, "post", blank)
    bad_type = await api.post(url, headers=env.user.post(), json={"entryType": "X", "text": "y"})
    assert bad_type.status_code == 422

    # FOL-010: status og vurdering er uændrede.
    after = await _get(api, env, risk["id"])
    assert after["status"] == risk["status"] and after["version"] == risk["version"]
    assert await _audit_count(session_factory, env.tenant, "follow_up_entry.created") == 2
    async with tenant_transaction(session_factory, env.tenant.scope) as tx:
        audit_after = await tx.session.scalar(
            select(AuditEvent.after_data)
            .where(AuditEvent.action_type == "follow_up_entry.created")
            .limit(1)
        )
    assert "text" not in (audit_after or {})


async def test_document_links_require_https_and_are_audited(
    api: httpx.AsyncClient, session_factory: Factory, openapi_spec: dict[str, Any]
) -> None:
    """DOC-001–DOC-005; F7-07; Gate E (usikre URL'er)."""
    cross = await _cross(api, session_factory)
    env = cross.env
    risk = await _active_risk(api, env)
    assert (await _link(api, cross, risk["id"])).status_code == 201
    url = f"{V}/risks/{risk['id']}/document-links"
    path = "/risks/{riskId}/document-links"

    created = await api.post(
        url,
        headers=env.user.post(),
        json={
            "title": " Leverandøraftale ",
            "url": "https://contoso.sharepoint.com/sites/risk/aftale.pdf",
            "documentType": "Kontrakt",
        },
    )
    assert created.status_code == 201, created.text
    _validate(openapi_spec, path, "post", created)
    link = created.json()
    assert link["title"] == "Leverandøraftale" and link["documentType"] == "Kontrakt"

    for bad in (
        "http://example.com/a.pdf",
        "javascript:alert(1)",
        "https://user:pw@example.com/a",
        "ftp://example.com/a",
    ):
        rejected = await api.post(url, headers=env.user.post(), json={"title": "x", "url": bad})
        assert rejected.status_code == 422, bad
        _validate(openapi_spec, path, "post", rejected)
        assert _error_paths(rejected) == {"body.url"}

    listed = await api.get(url, headers=cross.user_b.headers())
    _validate(openapi_spec, path, "get", listed)
    assert [item["id"] for item in listed.json()["items"]] == [link["id"]]

    link_url = f"{url}/{link['id']}"
    assert (await api.delete(link_url, headers=cross.user_b.headers())).status_code == 403
    assert (
        await api.post(url, headers=cross.user_b.post(), json={"title": "x", "url": "https://a.b"})
    ).status_code == 403
    deleted = await api.delete(link_url, headers=env.user.headers())
    assert deleted.status_code == 204
    missing = await api.delete(link_url, headers=env.user.headers())
    assert missing.status_code == 404
    _validate(openapi_spec, "/risks/{riskId}/document-links/{documentLinkId}", "delete", missing)
    assert await _audit_count(session_factory, env.tenant, "document_link.created") == 1
    assert await _audit_count(session_factory, env.tenant, "document_link.deleted") == 1


# --------------------------------------------------------------------------- ejerskifte


async def test_transfer_ownership_preserves_identity_and_history(
    api: httpx.AsyncClient, session_factory: Factory, openapi_spec: dict[str, Any]
) -> None:
    """RSK-027, LNK-001, LNK-003; F7-04."""
    cross = await _cross(api, session_factory)
    env = cross.env
    risk = await _active_risk(api, env, ownerUserId=env.user_id)
    assert risk["owner"]["id"] == env.user_id
    assert (await _link(api, cross, risk["id"])).status_code == 201
    risk = await _get(api, env, risk["id"])
    url = f"{V}/risks/{risk['id']}/transfer"
    path = "/risks/{riskId}/transfer"
    local_objective = await api.post(
        f"{V}/units/PROJECT/{cross.a}/risk-objectives",
        headers=env.admin.post(),
        json={"name": f"Lokalt mål {uuid.uuid4().hex[:4]}"},
    )
    assert local_objective.status_code == 201
    body = {
        "newOwnerUnitType": "PROJECT",
        "newOwnerUnitId": cross.b,
        "objectiveId": env.objective_id,
        "categoryId": env.category_id,
        "reason": "Overdrages til B",
    }

    assert (
        await api.post(url, headers=_lifecycle(cross.user_b, risk["version"]), json=body)
    ).status_code == 403
    local = await api.post(
        url,
        headers=_lifecycle(env.admin, risk["version"]),
        json={**body, "objectiveId": local_objective.json()["id"]},
    )
    assert local.status_code == 422
    _validate(openapi_spec, path, "post", local)
    assert _error_paths(local) == {"body.objectiveId"}
    same = await api.post(
        url,
        headers=_lifecycle(env.admin, risk["version"]),
        json={**body, "newOwnerUnitId": cross.a},
    )
    assert same.status_code == 422
    stale = await api.post(url, headers=_lifecycle(env.admin, risk["version"] - 1), json=body)
    assert stale.status_code == 412
    _validate(openapi_spec, path, "post", stale)

    # F7-17 (02 `validate_risk_activation_assessment`): aktiv risiko kræver, at den nye ejer
    # selv har gemt Inherent og Residual – typisk som tilknyttet enhed.
    unassessed = await api.post(url, headers=_lifecycle(env.admin, risk["version"]), json=body)
    assert unassessed.status_code == 422
    _validate(openapi_spec, path, "post", unassessed)
    assert _error_paths(unassessed) == {"body.newOwnerUnitId"}
    assert (await _linked_assessment(api, cross, risk["id"], cross.user_b)).status_code == 201

    key = f"key-{uuid.uuid4()}"
    moved = await api.post(url, headers=_lifecycle(env.admin, risk["version"], key), json=body)
    assert moved.status_code == 200, moved.text
    _validate(openapi_spec, path, "post", moved)
    detail = moved.json()
    assert detail["id"] == risk["id"] and detail["riskCode"] == risk["riskCode"]
    assert detail["ownerUnit"]["id"] == cross.b
    assert detail["linkedUnits"] == []  # ejeren kan ikke også være tilknyttet (02)
    assert detail["owner"] is None  # tidligere ansvarlig er ikke medlem af B (F7-04)
    replay = await api.post(url, headers=_lifecycle(env.admin, risk["version"], key), json=body)
    assert replay.status_code == 200 and replay.json() == detail

    assert (
        await _count(
            session_factory,
            env,
            RiskOwnershipHistory,
            RiskOwnershipHistory.risk_id == uuid.UUID(risk["id"]),
        )
        == 2
    )
    async with tenant_transaction(session_factory, env.tenant.scope) as tx:
        audit_after = await tx.session.scalar(
            select(AuditEvent.after_data).where(
                AuditEvent.action_type == "risk.ownership_transferred"
            )
        )
    assert audit_after is not None and audit_after["reason"] == "Overdrages til B"

    # Ejer B ser risikoen som egen; A har ikke længere adgang (hverken ejer eller tilknyttet).
    owned_b = await api.get(f"{V}/units/PROJECT/{cross.b}/risks", headers=cross.user_b.headers())
    assert [r["id"] for r in owned_b.json()["items"]] == [risk["id"]]
    assert (await api.get(f"{V}/risks/{risk['id']}", headers=env.user.headers())).status_code == 404


# ------------------------------------------------------- slettet risiko og cross-tenant


async def test_deleted_risk_blocks_phase7_mutations(
    api: httpx.AsyncClient, session_factory: Factory
) -> None:
    """F6-05/F7-06/F7-07/F7-08: 409, hvor 04 deklarerer det; ellers 404."""
    cross = await _cross(api, session_factory)
    env = cross.env
    risk = await _active_risk(api, env)
    assert (await _link(api, cross, risk["id"])).status_code == 201
    risk = await _get(api, env, risk["id"])
    deleted = await api.request(
        "DELETE",
        f"{V}/risks/{risk['id']}",
        headers=env.user.patch(risk["version"]),
        json={"reason": "Dublet"},
    )
    assert deleted.status_code == 204
    risk = await _get(api, env, risk["id"])
    base = f"{V}/risks/{risk['id']}"

    other_unit = await _create_unit(api, env.admin, "projects", env.user_id)
    link = await api.post(
        f"{base}/links",
        headers=env.admin.post(),
        json={"unitType": "PROJECT", "unitId": other_unit["id"]},
    )
    assert link.status_code == 409
    action = await api.post(
        f"{base}/actions", headers=env.user.post(), json=_action_body(env.user_id)
    )
    assert action.status_code == 409
    follow_up = await api.post(
        f"{base}/follow-up-entries",
        headers=env.user.post(),
        json={"entryType": "COMMENT", "text": "x"},
    )
    assert follow_up.status_code == 404
    document = await api.post(
        f"{base}/document-links", headers=env.user.post(), json={"title": "x", "url": "https://a.b"}
    )
    assert document.status_code == 404
    linked_save = await _linked_assessment(api, cross, risk["id"], cross.user_b)
    assert linked_save.status_code == 404
    transfer = await api.post(
        f"{base}/transfer",
        headers=_lifecycle(env.admin, risk["version"]),
        json={
            "newOwnerUnitType": "PROJECT",
            "newOwnerUnitId": cross.b,
            "objectiveId": env.objective_id,
            "categoryId": env.category_id,
        },
    )
    assert transfer.status_code == 409
    linked = await api.get(
        f"{V}/units/PROJECT/{cross.b}/linked-risks", headers=cross.user_b.headers()
    )
    assert linked.json()["items"] == []


async def test_declared_409_on_follow_up_document_and_linked_assessment(
    api: httpx.AsyncClient, session_factory: Factory, openapi_spec: dict[str, Any]
) -> None:
    """F7-09 (godkendt): genbrugt Idempotency-Key med anden body giver 409, som 04 deklarerer."""
    cross = await _cross(api, session_factory)
    env = cross.env
    risk = await _active_risk(api, env)
    assert (await _link(api, cross, risk["id"])).status_code == 201
    base = f"{V}/risks/{risk['id']}"
    cases = [
        (
            f"{base}/follow-up-entries",
            "/risks/{riskId}/follow-up-entries",
            env.user,
            {"entryType": "COMMENT", "text": "Første"},
            {"entryType": "COMMENT", "text": "Anden"},
        ),
        (
            f"{base}/document-links",
            "/risks/{riskId}/document-links",
            env.user,
            {"title": "Analyse", "url": "https://firma.example/a"},
            {"title": "Analyse", "url": "https://firma.example/b"},
        ),
        (
            f"{V}/units/PROJECT/{cross.b}/linked-risks/{risk['id']}/assessment",
            "/units/{unitType}/{unitId}/linked-risks/{riskId}/assessment",
            cross.user_b,
            {
                "assessmentUnitType": "PROJECT",
                "assessmentUnitId": cross.b,
                "inherent": _rating(3, 3),
                "residual": _rating(1, 2),
            },
            {
                "assessmentUnitType": "PROJECT",
                "assessmentUnitId": cross.b,
                "inherent": _rating(4, 4),
                "residual": _rating(1, 2),
            },
        ),
    ]
    for url, path, actor, body, other_body in cases:
        key = f"key-{uuid.uuid4()}"
        created = await api.post(url, headers=actor.post(key), json=body)
        assert created.status_code == 201, created.text
        replay = await api.post(url, headers=actor.post(key), json=body)
        assert replay.status_code == 201 and replay.json() == created.json()
        conflict = await api.post(url, headers=actor.post(key), json=other_body)
        assert conflict.status_code == 409, path
        _validate(openapi_spec, path, "post", conflict)


async def test_cross_tenant_access_to_phase7_resources_is_404(
    api: httpx.AsyncClient, session_factory: Factory
) -> None:
    """Gate E: fremmed tenant via header, path og body-UUID'er."""
    cross = await _cross(api, session_factory)
    env = cross.env
    risk = await _active_risk(api, env)
    assert (await _link(api, cross, risk["id"])).status_code == 201
    action = await api.post(
        f"{V}/risks/{risk['id']}/actions", headers=env.user.post(), json=_action_body(env.user_id)
    )
    action_id = action.json()["id"]

    other = await create_tenant(session_factory)
    stranger = admin_of(other)
    base = f"{V}/risks/{risk['id']}"
    for suffix in ("links", "actions", "follow-up-entries", "document-links"):
        response = await api.get(f"{base}/{suffix}", headers=stranger.headers())
        assert response.status_code == 404, suffix
    assert (
        await api.get(f"{V}/units/PROJECT/{cross.b}/linked-risks", headers=stranger.headers())
    ).status_code == 404
    assert (
        await api.get(
            f"{V}/units/PROJECT/{cross.b}/linked-risks/{risk['id']}/assessment",
            headers=stranger.headers(),
        )
    ).status_code == 404
    assert (
        await api.patch(
            f"{V}/actions/{action_id}", headers=stranger.patch(1), json={"status": "CANCELLED"}
        )
    ).status_code == 404
    # Fremmed X-Tenant-ID for en gyldig bruger.
    assert (
        await api.get(f"{base}/actions", headers=env.user.headers(tenant_id=uuid.uuid4()))
    ).status_code == 404

    # Body-UUID'er fra en anden tenant afvises (enhed og ansvarlig).
    foreign_unit = await api.post(
        f"{base}/links",
        headers=env.admin.post(),
        json={"unitType": "PROJECT", "unitId": str(other.scope.tenant_id)},
    )
    assert foreign_unit.status_code == 422
    foreign_user = await api.post(
        f"{base}/actions",
        headers=env.user.post(),
        json=_action_body(str(other.admin_user_id)),
    )
    assert foreign_user.status_code == 422
    assert _tid(env.tenant) != _tid(other)
