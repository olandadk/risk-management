"""Fase 8 end-to-end mod PostgreSQL: dashboard (UX-004) og auditvisning (UX-024/UX-013).

Dækker 06 §6 Fase 8:
- regler: kun ejede, aktiverede, ikke-slettede risici; lukkede kun i statusfordeling; Target
  udelader risici uden Target; aktuel farve mod gældende matrix uden at overskrive snapshot;
- exit: ingen dobbelttælling; auditvisning uden secrets eller tekniske felter;
- CR-2026-12-13-fase8-dashboard-audit (F8-01–F8-12);
- Gate C (svar valideret mod 04) og Gate E (cross-tenant og rolleadgang).
"""

import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Any

import httpx
import pytest

from app.infrastructure.db.repositories.audit import append_audit_event
from app.infrastructure.db.tenant_session import tenant_transaction
from tests.integration.factories import create_tenant
from tests.integration.test_phase4_api import Factory, V, _tid, _validate, admin_of
from tests.integration.test_phase5_api import _matrix_body
from tests.integration.test_phase6_api import (
    Env,
    _active_risk,
    _add_action,
    _assess,
    _draft,
    _env,
    _get,
    _lifecycle,
)
from tests.integration.test_phase7_api import _action_body, _cross, _link

pytestmark = [pytest.mark.integration, pytest.mark.anyio]

TODAY = datetime.now(UTC).date()


def _dash(env: Env, suffix: str) -> str:
    return f"{V}/units/PROJECT/{env.unit_id}/dashboard/{suffix}"


def _counts(items: list[dict[str, Any]], key: str) -> dict[str, int]:
    return {item[key]: item["count"] for item in items}


async def _summary(
    api: httpx.AsyncClient, env: Env, spec: dict[str, Any], risk_type: str | None = None
) -> dict[str, Any]:
    params = {"riskType": risk_type} if risk_type else {}
    response = await api.get(_dash(env, "summary"), headers=env.user.headers(), params=params)
    assert response.status_code == 200, response.text
    _validate(spec, "/units/{unitType}/{unitId}/dashboard/summary", "get", response)
    return response.json()


async def _matrix(
    api: httpx.AsyncClient, env: Env, spec: dict[str, Any], risk_type: str
) -> dict[str, Any]:
    response = await api.get(
        _dash(env, "matrix"), headers=env.user.headers(), params={"riskType": risk_type}
    )
    assert response.status_code == 200, response.text
    _validate(spec, "/units/{unitType}/{unitId}/dashboard/matrix", "get", response)
    return response.json()


async def _close(api: httpx.AsyncClient, env: Env, risk: dict[str, Any]) -> None:
    response = await api.post(
        f"{V}/risks/{risk['id']}/close",
        headers=_lifecycle(env.user, risk["version"]),
        json={"reason": "Ophørt"},
    )
    assert response.status_code == 200, response.text


async def _trash(api: httpx.AsyncClient, env: Env, risk: dict[str, Any]) -> None:
    response = await api.request(
        "DELETE",
        f"{V}/risks/{risk['id']}",
        headers=env.user.patch(risk["version"]),
        json={"reason": "Dublet"},
    )
    assert response.status_code == 204, response.text


async def _set_review(
    api: httpx.AsyncClient, env: Env, risk: dict[str, Any], day: date
) -> dict[str, Any]:
    response = await api.patch(
        f"{V}/risks/{risk['id']}",
        headers=env.user.patch(risk["version"]),
        json={"nextReviewDate": day.isoformat()},
    )
    assert response.status_code == 200, response.text
    return response.json()


# --------------------------------------------------------------------------- datagrundlag


async def test_dashboard_counts_only_owned_activated_risks_without_double_counting(
    api: httpx.AsyncClient, session_factory: Factory, openapi_spec: dict[str, Any]
) -> None:
    """DSH-002/003/011, UX-A06, UX-A20; F8-02. Exit: ingen dobbelttælling."""
    cross = await _cross(api, session_factory)
    env = cross.env
    await _draft(api, env)  # kladde: indgår ikke
    counted = await _active_risk(api, env)
    # To gemte vurderinger – kun den seneste tæller (ingen dobbelttælling).
    assert (await _assess(api, env, counted["id"], residual=(4, 5))).status_code == 201
    closed = await _active_risk(api, env)
    await _close(api, env, await _get(api, env, closed["id"]))
    trashed = await _active_risk(api, env)
    await _trash(api, env, await _get(api, env, trashed["id"]))
    # En risiko ejet af enheden er tilknyttet B; tælles kun hos ejeren (A).
    assert (await _link(api, cross, counted["id"])).status_code == 201

    summary = await _summary(api, env, openapi_spec)
    assert summary["riskType"] == "RESIDUAL"
    assert summary["unit"]["id"] == env.unit_id
    assert _counts(summary["riskStatusDistribution"], "status") == {
        "OPEN": 1,
        "MITIGATING": 0,
        "ACCEPTED": 0,
        "CLOSED": 1,
    }
    colors = _counts(summary["colorDistribution"], "color")
    assert list(colors) == ["GREEN", "YELLOW", "ORANGE", "RED"]
    assert sum(colors.values()) == 1  # lukket, slettet og kladde udeladt (DSH-011)
    current = (await _get(api, env, counted["id"]))["residual"]
    assert colors[current["currentColor"]] == 1

    matrix = await _matrix(api, env, openapi_spec, "RESIDUAL")
    assert [(m["riskCode"], m["probability"], m["impact"]) for m in matrix["risks"]] == [
        (counted["riskCode"], 4, 5)
    ]
    assert matrix["risks"][0]["color"] == current["currentColor"]

    # B ejer intet; den tilknyttede risiko tælles ikke hos B (UX-A20).
    b_summary = await api.get(
        f"{V}/units/PROJECT/{cross.b}/dashboard/summary", headers=cross.user_b.headers()
    )
    assert b_summary.status_code == 200
    assert sum(_counts(b_summary.json()["riskStatusDistribution"], "status").values()) == 0
    b_matrix = await api.get(
        f"{V}/units/PROJECT/{cross.b}/dashboard/matrix",
        headers=cross.user_b.headers(),
        params={"riskType": "RESIDUAL"},
    )
    assert b_matrix.json()["risks"] == []


async def test_target_view_omits_risks_without_target(
    api: httpx.AsyncClient, session_factory: Factory, openapi_spec: dict[str, Any]
) -> None:
    """DSH-005/DSH-006; F8-03."""
    env = await _env(api, session_factory)
    with_target = await _active_risk(api, env)
    without_target = await _active_risk(api, env)
    action_id = await _add_action(session_factory, env, with_target["id"])
    saved = await _assess(
        api, env, with_target["id"], residual=(3, 3), target=(1, 2), action_ids=[action_id]
    )
    assert saved.status_code == 201, saved.text

    target = await _matrix(api, env, openapi_spec, "TARGET")
    assert [(m["riskId"], m["probability"], m["impact"]) for m in target["risks"]] == [
        (with_target["id"], 1, 2)
    ]
    inherent = await _matrix(api, env, openapi_spec, "INHERENT")
    assert {m["riskId"] for m in inherent["risks"]} == {with_target["id"], without_target["id"]}
    target_summary = await _summary(api, env, openapi_spec, "TARGET")
    assert sum(_counts(target_summary["colorDistribution"], "color").values()) == 1
    # Statusfordelingen afhænger ikke af vurderingstypen.
    assert _counts(target_summary["riskStatusDistribution"], "status")["OPEN"] == 2


async def test_dashboard_color_follows_current_matrix_without_changing_snapshot(
    api: httpx.AsyncClient, session_factory: Factory, openapi_spec: dict[str, Any]
) -> None:
    """DSH-010, MAT-021; F8-03: ny publiceret matrix ændrer aktuel farve, ikke snapshot."""
    env = await _env(api, session_factory)
    risk = await _active_risk(api, env)
    before = await _matrix(api, env, openapi_spec, "RESIDUAL")
    saved_color = (await _get(api, env, risk["id"]))["residual"]["savedColor"]
    other = next(z for z in ("GREEN", "YELLOW", "ORANGE", "RED") if z != saved_color)

    published = await api.post(
        f"{V}/tenants/{_tid(env.tenant)}/matrix", headers=env.admin.post(), json=_matrix_body(other)
    )
    assert published.status_code == 201, published.text
    after = await _matrix(api, env, openapi_spec, "RESIDUAL")
    assert after["matrixVersionId"] != before["matrixVersionId"]
    assert after["risks"][0]["color"] == other
    assert (
        _counts((await _summary(api, env, openapi_spec))["colorDistribution"], "color")[other] == 1
    )
    assert (await _get(api, env, risk["id"]))["residual"]["savedColor"] == saved_color


# --------------------------------------------------------------------------- forfald


async def test_actions_and_reviews_due_are_scoped_classified_and_sorted(
    api: httpx.AsyncClient, session_factory: Factory, openapi_spec: dict[str, Any]
) -> None:
    """ACT-007, FOL-003, 05 §7.4; F8-04–F8-07 (»kommende« = alle fremtidige datoer)."""
    cross = await _cross(api, session_factory)
    env = cross.env
    risk = await _active_risk(api, env)
    other = await _active_risk(api, env)
    closed = await _active_risk(api, env)
    assert (await _link(api, cross, risk["id"])).status_code == 201
    actions_url = f"{V}/risks/{risk['id']}/actions"

    async def action(target: dict[str, Any], deadline: date, **overrides: Any) -> dict[str, Any]:
        body = _action_body(env.user_id, deadline=deadline.isoformat(), **overrides)
        response = await api.post(
            f"{V}/risks/{target['id']}/actions", headers=env.user.post(), json=body
        )
        assert response.status_code == 201, response.text
        return response.json()

    late = await action(risk, TODAY - timedelta(days=5), description="Forsinket")
    today = await action(other, TODAY, description="I dag", status="IN_PROGRESS")
    far = await action(risk, TODAY + timedelta(days=900), description="Langt ude")
    await action(risk, TODAY - timedelta(days=9), description="Afsluttet", status="COMPLETED")
    await action(risk, TODAY - timedelta(days=9), description="Aflyst", status="CANCELLED")
    await action(closed, TODAY - timedelta(days=3), description="På lukket risiko")
    # B's lokale handling på A's risiko hører til B's kontekst (F8-04).
    local_b = await api.post(
        actions_url,
        headers=cross.user_b.post(),
        json=_action_body(
            cross.user_b_id,
            scope="LOCAL",
            localUnitType="PROJECT",
            localUnitId=cross.b,
            deadline=(TODAY - timedelta(days=1)).isoformat(),
        ),
    )
    assert local_b.status_code == 201, local_b.text
    await _close(api, env, await _get(api, env, closed["id"]))

    due = await api.get(_dash(env, "actions-due"), headers=env.user.headers())
    assert due.status_code == 200, due.text
    _validate(openapi_spec, "/units/{unitType}/{unitId}/dashboard/actions-due", "get", due)
    items = due.json()["items"]
    assert [i["id"] for i in items] == [late["id"], today["id"], far["id"]]
    assert [i["isOverdue"] for i in items] == [True, False, False]
    assert items[0]["riskCode"] == risk["riskCode"]
    assert items[0]["responsible"]["id"] == env.user_id

    later = await _set_review(api, env, await _get(api, env, other["id"]), TODAY + timedelta(400))
    soon = await _set_review(api, env, await _get(api, env, risk["id"]), TODAY - timedelta(2))
    reviews = await api.get(_dash(env, "reviews-due"), headers=env.user.headers())
    assert reviews.status_code == 200
    _validate(openapi_spec, "/units/{unitType}/{unitId}/dashboard/reviews-due", "get", reviews)
    review_items = reviews.json()["items"]
    assert [r["riskId"] for r in review_items] == [soon["id"], later["id"]]
    assert [r["isOverdue"] for r in review_items] == [True, False]
    assert review_items[0]["lastAssessedAt"] is not None

    summary = await _summary(api, env, openapi_spec)
    assert (summary["overdueActions"], summary["upcomingActions"]) == (1, 2)
    assert (summary["overdueReviews"], summary["upcomingReviews"]) == (1, 1)
    # Handlingsstatus: fælles handlinger på ejede, aktiverede risici – også lukkede (F8-04).
    assert _counts(summary["actionStatusDistribution"], "status") == {
        "NOT_STARTED": 3,
        "IN_PROGRESS": 1,
        "COMPLETED": 1,
        "CANCELLED": 1,
    }


# --------------------------------------------------------------------------- adgang


async def test_dashboard_access_is_visibility_based_and_validated(
    api: httpx.AsyncClient, session_factory: Factory
) -> None:
    """F8-01 (UX-A03) og Gate E."""
    env = await _env(api, session_factory)
    for suffix in ("summary", "matrix?riskType=RESIDUAL", "actions-due", "reviews-due"):
        url = _dash(env, suffix)
        assert (await api.get(url, headers=env.user.headers())).status_code == 200, suffix
        assert (await api.get(url, headers=env.admin.headers())).status_code == 200, suffix
        # Ikke-medlem af enheden: neutral 404.
        assert (await api.get(url, headers=env.outsider.headers())).status_code == 404, suffix
        stranger = admin_of(await create_tenant(session_factory))
        assert (await api.get(url, headers=stranger.headers())).status_code == 404, suffix
    unknown = f"{V}/units/PROJECT/{uuid.uuid4()}/dashboard/summary"
    assert (await api.get(unknown, headers=env.admin.headers())).status_code == 404
    wrong_type = f"{V}/units/PROGRAM/{env.unit_id}/dashboard/summary"
    assert (await api.get(wrong_type, headers=env.admin.headers())).status_code == 404
    assert (await api.get(_dash(env, "matrix"), headers=env.user.headers())).status_code == 422
    bad = await api.get(_dash(env, "summary?riskType=SCORE"), headers=env.user.headers())
    assert bad.status_code == 422


# --------------------------------------------------------------------------- audit


async def test_audit_events_are_admin_only_filtered_paged_and_masked(
    api: httpx.AsyncClient, session_factory: Factory, openapi_spec: dict[str, Any]
) -> None:
    """UX-024, 04 listAuditEvents; F8-08/F8-09 og 06 Fase 8 exit (ingen secrets)."""
    env = await _env(api, session_factory)
    risk = await _active_risk(api, env)
    url = f"{V}/tenants/{_tid(env.tenant)}/audit-events"
    path = "/tenants/{tenantId}/audit-events"
    async with tenant_transaction(session_factory, env.tenant.scope) as tx:
        await append_audit_event(
            tx,
            actor_user_id=env.tenant.admin_user_id,
            action_type="test.sensitive",
            object_type="test_object",
            object_id=uuid.uuid4(),
            before=None,
            after={"name": "Synlig", "accessToken": "hemmelig", "nested": {"password": "x"}},
            correlation_id=None,
            request_id="req-123",
        )

    listed = await api.get(url, headers=env.admin.headers(), params={"limit": 200})
    assert listed.status_code == 200, listed.text
    _validate(openapi_spec, path, "get", listed)
    items = listed.json()["items"]
    stamps = [(i["occurredAt"], int(i["id"])) for i in items]
    assert stamps == sorted(stamps, reverse=True)
    sensitive = next(i for i in items if i["action"] == "test.sensitive")
    assert sensitive["after"] == {
        "name": "Synlig",
        "accessToken": "***",
        "nested": {"password": "***"},
    }
    assert sensitive["correlationId"] == "req-123"
    for item in items:
        assert not {"sourceIp", "userAgent", "requestId", "source_ip"} & set(item)
    assert "hemmelig" not in listed.text

    by_risk = await api.get(
        url, headers=env.admin.headers(), params={"objectType": "risk", "objectId": risk["id"]}
    )
    assert by_risk.status_code == 200
    risk_events = by_risk.json()["items"]
    assert risk_events and {e["objectId"] for e in risk_events} == {risk["id"]}
    assert {"risk.activated", "risk.created"} <= {e["action"] for e in risk_events}
    assert all(e["unitId"] == env.unit_id for e in risk_events if e["unitId"])

    # Keyset-cursor uden overlap.
    first = await api.get(url, headers=env.admin.headers(), params={"limit": 1})
    assert first.json()["meta"]["hasMore"] is True
    second = await api.get(
        url,
        headers=env.admin.headers(),
        params={"limit": 1, "cursor": first.json()["meta"]["nextCursor"]},
    )
    assert second.json()["items"][0]["id"] != first.json()["items"][0]["id"]

    future = (datetime.now(UTC) + timedelta(days=1)).isoformat()
    empty = await api.get(url, headers=env.admin.headers(), params={"from": future})
    assert empty.json()["items"] == []
    reversed_range = await api.get(
        url,
        headers=env.admin.headers(),
        params={"from": future, "to": datetime.now(UTC).isoformat()},
    )
    # F3-06: 422 er standardvalidering (Problem + FieldError), også hvor 04 ikke lister den.
    assert reversed_range.status_code == 422
    assert reversed_range.json()["errors"][0]["path"] == "query.from"

    # Kun virksomhedsadministrator (enhedsadministrator og bruger → 403).
    for actor in (env.unit_admin, env.user):
        denied = await api.get(url, headers=actor.headers())
        assert denied.status_code == 403
        _validate(openapi_spec, path, "get", denied)
    # tenantId i path ≠ valgt tenant → 404; fremmed tenant → 404.
    other = await create_tenant(session_factory)
    mismatch = await api.get(f"{V}/tenants/{_tid(other)}/audit-events", headers=env.admin.headers())
    assert mismatch.status_code == 404
    stranger = admin_of(other)
    assert (await api.get(url, headers=stranger.headers())).status_code == 404
    bad_cursor = await api.get(url, headers=env.admin.headers(), params={"cursor": "x"})
    assert bad_cursor.status_code == 422
