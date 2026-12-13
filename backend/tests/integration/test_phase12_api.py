"""Fase 12 end-to-end mod PostgreSQL: `anonymizeTenantUser` (IAM-013/IAM-014, UX-018, F4-06).

Dækker CR-2026-12-13-fase12-security-release (F12-01 409, F12-02 label, F12-03 Entra-OID,
F12-04 forløb), Gate C (svar valideret mod 04), Gate E (cross-tenant/adgang) samt 06 §10
(»deaktiverede/anonymiserede brugere« i testdata) og 01 §23.5 (audit og bevaret historik).
"""

import uuid
from typing import Any

import httpx
import pytest
from sqlalchemy import func, select

from app.infrastructure.db.enums import UserStatus
from app.infrastructure.db.models import AuditEvent, IdempotencyKey, User, UserAnonymizationEvent
from app.infrastructure.db.tenant_session import tenant_transaction
from tests.integration.factories import SeededTenant, create_tenant
from tests.integration.test_phase4_api import (
    Actor,
    Factory,
    V,
    _create_member,
    _tid,
    _validate,
    admin_of,
)
from tests.tokens import bearer

pytestmark = [pytest.mark.integration, pytest.mark.anyio]

ANONYMIZE = "/tenants/{tenantId}/users/{userId}/anonymize"
MEMBERS = "/tenants/{tenantId}/members"


async def _anonymize(
    api: httpx.AsyncClient,
    actor: Actor,
    user_id: str,
    *,
    reason: Any = "GDPR-anmodning",
    key: str | None = None,
    tenant_id: str | None = None,
) -> httpx.Response:
    return await api.post(
        f"{V}/tenants/{tenant_id or _tid(actor.tenant)}/users/{user_id}/anonymize",
        headers=actor.post(key),
        json={"reason": reason},
    )


async def _user(factory: Factory, tenant: SeededTenant, user_id: str) -> User:
    async with tenant_transaction(factory, tenant.scope) as tx:
        user = await tx.session.get(User, uuid.UUID(user_id))
        assert user is not None
        tx.session.expunge(user)
        return user


async def _events(factory: Factory, tenant: SeededTenant, user_id: str) -> list[Any]:
    async with tenant_transaction(factory, tenant.scope) as tx:
        rows = await tx.session.execute(
            select(
                UserAnonymizationEvent.event_type,
                UserAnonymizationEvent.reason,
                UserAnonymizationEvent.performed_by,
            ).where(UserAnonymizationEvent.user_id == uuid.UUID(user_id))
        )
        return list(rows.all())


async def _audits(factory: Factory, tenant: SeededTenant, user_id: str) -> list[Any]:
    async with tenant_transaction(factory, tenant.scope) as tx:
        rows = await tx.session.execute(
            select(AuditEvent.before_data, AuditEvent.after_data, AuditEvent.actor_user_id).where(
                AuditEvent.action_type == "tenant_member.anonymized",
                AuditEvent.object_id == uuid.UUID(user_id),
            )
        )
        return list(rows.all())


async def _deactivate(api: httpx.AsyncClient, admin: Actor, member: dict[str, Any]) -> None:
    response = await api.patch(
        f"{V}/tenants/{_tid(admin.tenant)}/members/{member['id']}",
        headers=admin.patch(member["version"]),
        json={"isActive": False},
    )
    assert response.status_code == 200, response.text


# --------------------------------------------------------------------------- hovedflow


async def test_anonymizes_deactivated_member_and_preserves_anonymous_reference(
    api: httpx.AsyncClient, session_factory: Factory, openapi_spec: dict[str, Any]
) -> None:
    tenant = await create_tenant(session_factory)
    admin = admin_of(tenant)
    oid = uuid.uuid4()
    created = await api.post(
        f"{V}/tenants/{_tid(tenant)}/members",
        headers=admin.post(),
        json={
            "entraObjectId": str(oid),
            "displayName": "Karen Persondata",
            "email": "karen@example.test",
            "role": "MEMBER",
        },
    )
    assert created.status_code == 201, created.text
    member = created.json()
    await _deactivate(api, admin, member)

    response = await _anonymize(api, admin, member["id"], reason="  Slettebegæring 42  ")
    assert response.status_code == 200, response.text
    assert response.json() == {"success": True}
    _validate(openapi_spec, ANONYMIZE, "post", response)

    user = await _user(session_factory, tenant, member["id"])
    assert user.status == UserStatus.ANONYMIZED
    assert user.email is None and user.user_principal_name is None
    assert user.display_name == f"Anonymiseret bruger {uuid.UUID(member['id']).hex[:8]}"
    assert user.entra_object_id != oid  # F12-03: koblingen til Entra er brudt
    assert user.deactivated_at is not None and user.anonymized_at is not None
    assert user.entra_tenant_id is not None

    events = await _events(session_factory, tenant, member["id"])
    assert [(e.event_type, e.reason, e.performed_by) for e in events] == [
        ("anonymized", "Slettebegæring 42", tenant.admin_user_id)
    ]
    audits = await _audits(session_factory, tenant, member["id"])
    assert len(audits) == 1
    before, after, actor = audits[0]
    assert actor == tenant.admin_user_id
    assert before == {"role": "MEMBER", "isActive": False, "status": "deactivated"}
    assert after == {"role": "MEMBER", "isActive": False, "status": "anonymized"}
    assert "Karen" not in str(audits) and "Slettebegæring" not in str(audits)

    listed = await api.get(f"{V}/tenants/{_tid(tenant)}/members", headers=admin.headers())
    row = next(m for m in listed.json()["items"] if m["id"] == member["id"])
    assert row["user"]["displayName"].startswith("Anonymiseret bruger ")
    assert row["user"].get("email") is None and row["isActive"] is False
    _validate(openapi_spec, MEMBERS, "get", listed)

    # Tidligere audit (oprettelse) refererer stadig den samme anonyme users.id.
    async with tenant_transaction(session_factory, tenant.scope) as tx:
        created_audits = await tx.session.scalar(
            select(func.count())
            .select_from(AuditEvent)
            .where(
                AuditEvent.action_type == "tenant_member.created",
                AuditEvent.object_id == uuid.UUID(member["id"]),
            )
        )
    assert created_audits == 1


async def test_anonymizing_an_active_member_deactivates_and_cuts_access_immediately(
    api: httpx.AsyncClient, session_factory: Factory, openapi_spec: dict[str, Any]
) -> None:
    tenant = await create_tenant(session_factory)
    admin = admin_of(tenant)
    member_actor, member = await _create_member(api, admin)
    assert (
        await api.get(f"{V}/me", headers=bearer(tenant.entra_tenant_id, member_actor.oid))
    ).status_code == 200

    response = await _anonymize(api, admin, member["id"])
    assert response.status_code == 200, response.text

    user = await _user(session_factory, tenant, member["id"])
    assert user.status == UserStatus.ANONYMIZED
    assert user.deactivated_at == user.anonymized_at  # samme transaktionstid

    me = await api.get(f"{V}/me", headers=bearer(tenant.entra_tenant_id, member_actor.oid))
    assert me.status_code == 403
    assert me.json()["code"] == "NO_ACTIVE_PROFILE"
    tenant_call = await api.get(f"{V}/tenants/{_tid(tenant)}", headers=member_actor.headers())
    assert tenant_call.status_code in (403, 404)


async def test_same_entra_identity_can_be_added_again_after_anonymization(
    api: httpx.AsyncClient, session_factory: Factory
) -> None:
    tenant = await create_tenant(session_factory)
    admin = admin_of(tenant)
    member_actor, member = await _create_member(api, admin)
    assert (await _anonymize(api, admin, member["id"])).status_code == 200

    again = await api.post(
        f"{V}/tenants/{_tid(tenant)}/members",
        headers=admin.post(),
        json={"entraObjectId": str(member_actor.oid), "displayName": "Ny profil", "role": "MEMBER"},
    )
    assert again.status_code == 201, again.text
    assert again.json()["id"] != member["id"]


# --------------------------------------------------------------------------- idempotens og PII


async def test_replay_returns_stored_response_and_reused_key_with_other_body_is_409(
    api: httpx.AsyncClient, session_factory: Factory, openapi_spec: dict[str, Any]
) -> None:
    tenant = await create_tenant(session_factory)
    admin = admin_of(tenant)
    _, member = await _create_member(api, admin)
    key = f"anon-{uuid.uuid4()}"

    first = await _anonymize(api, admin, member["id"], key=key)
    replay = await _anonymize(api, admin, member["id"], key=key)
    assert first.status_code == replay.status_code == 200
    assert replay.json() == first.json()
    assert len(await _events(session_factory, tenant, member["id"])) == 1
    assert len(await _audits(session_factory, tenant, member["id"])) == 1

    reused = await _anonymize(api, admin, member["id"], key=key, reason="Anden begrundelse")
    assert reused.status_code == 409
    _validate(openapi_spec, ANONYMIZE, "post", reused)


async def test_stored_member_creation_response_no_longer_contains_personal_data(
    api: httpx.AsyncClient, session_factory: Factory
) -> None:
    tenant = await create_tenant(session_factory)
    admin = admin_of(tenant)
    key = f"create-{uuid.uuid4()}"
    body = {
        "entraObjectId": str(uuid.uuid4()),
        "displayName": 'Søren "Citat" Hansen',
        "email": "soren@example.test",
        "role": "MEMBER",
    }
    created = await api.post(
        f"{V}/tenants/{_tid(tenant)}/members", headers=admin.post(key), json=body
    )
    assert created.status_code == 201, created.text
    member_id = created.json()["id"]
    assert (await _anonymize(api, admin, member_id)).status_code == 200

    async with tenant_transaction(session_factory, tenant.scope) as tx:
        stored = await tx.session.scalar(
            select(IdempotencyKey.response_body).where(IdempotencyKey.idempotency_key == key)
        )
    assert stored is not None
    assert "Søren" not in str(stored) and "soren@example.test" not in str(stored)
    assert stored["user"]["displayName"] == f"Anonymiseret bruger {uuid.UUID(member_id).hex[:8]}"
    assert stored["user"]["email"] is None

    # Retry med samme nøgle afspilles stadig (ingen ny profil), nu uden personoplysninger.
    replay = await api.post(
        f"{V}/tenants/{_tid(tenant)}/members", headers=admin.post(key), json=body
    )
    assert replay.status_code == 201
    assert replay.json()["id"] == member_id
    assert "Søren" not in replay.text


# --------------------------------------------------------------------------- 409


async def test_already_anonymized_profile_is_409_and_cannot_be_changed(
    api: httpx.AsyncClient, session_factory: Factory, openapi_spec: dict[str, Any]
) -> None:
    tenant = await create_tenant(session_factory)
    admin = admin_of(tenant)
    _, member = await _create_member(api, admin)
    assert (await _anonymize(api, admin, member["id"])).status_code == 200

    again = await _anonymize(api, admin, member["id"])
    assert again.status_code == 409
    _validate(openapi_spec, ANONYMIZE, "post", again)
    assert len(await _events(session_factory, tenant, member["id"])) == 1

    user = await _user(session_factory, tenant, member["id"])
    reactivate = await api.patch(
        f"{V}/tenants/{_tid(tenant)}/members/{member['id']}",
        headers=admin.patch(user.row_version),
        json={"isActive": True},
    )
    assert reactivate.status_code == 409


async def test_last_active_tenant_admin_cannot_be_anonymized_but_self_with_peer_can(
    api: httpx.AsyncClient, session_factory: Factory, openapi_spec: dict[str, Any]
) -> None:
    tenant = await create_tenant(session_factory)
    admin = admin_of(tenant)
    admin_id = str(tenant.admin_user_id)

    last = await _anonymize(api, admin, admin_id)
    assert last.status_code == 409
    _validate(openapi_spec, ANONYMIZE, "post", last)
    assert (await _user(session_factory, tenant, admin_id)).status == UserStatus.ACTIVE

    peer_actor, peer = await _create_member(api, admin, role="TENANT_ADMIN", name="Anden admin")
    self_anon = await _anonymize(api, admin, admin_id)
    assert self_anon.status_code == 200, self_anon.text
    assert (await _user(session_factory, tenant, admin_id)).status == UserStatus.ANONYMIZED
    # Den tilbageværende administrator er nu den sidste og kan ikke anonymisere sig selv.
    assert (await _anonymize(api, peer_actor, peer["id"])).status_code == 409


# --------------------------------------------------------------------------- adgang og validering


async def test_member_is_forbidden(
    api: httpx.AsyncClient, session_factory: Factory, openapi_spec: dict[str, Any]
) -> None:
    tenant = await create_tenant(session_factory)
    admin = admin_of(tenant)
    member_actor, _ = await _create_member(api, admin)
    _, victim = await _create_member(api, admin, name="Offer")
    response = await _anonymize(api, member_actor, victim["id"])
    assert response.status_code == 403
    _validate(openapi_spec, ANONYMIZE, "post", response)
    assert (await _user(session_factory, tenant, victim["id"])).status == UserStatus.ACTIVE


async def test_cross_tenant_and_unknown_users_are_404(
    api: httpx.AsyncClient, session_factory: Factory, openapi_spec: dict[str, Any]
) -> None:
    tenant_a = await create_tenant(session_factory, name="Samme navn")
    tenant_b = await create_tenant(session_factory, name="Samme navn")
    admin_a, admin_b = admin_of(tenant_a), admin_of(tenant_b)
    _, member_b = await _create_member(api, admin_b)

    # Bruger i en anden tenant via egen tenant-path.
    foreign_user = await _anonymize(api, admin_a, member_b["id"])
    # Fremmed tenant i path med egen tenant-header.
    foreign_path = await _anonymize(api, admin_a, member_b["id"], tenant_id=_tid(tenant_b))
    # Fremmed tenant som selector (ingen profil dér).
    foreign_header = await api.post(
        f"{V}/tenants/{_tid(tenant_b)}/users/{member_b['id']}/anonymize",
        headers=admin_a.headers(
            tenant_id=tenant_b.scope.tenant_id, **{"Idempotency-Key": f"k-{uuid.uuid4()}"}
        ),
        json={"reason": "x"},
    )
    unknown = await _anonymize(api, admin_a, str(uuid.uuid4()))
    for response in (foreign_user, foreign_path, unknown):
        assert response.status_code == 404, response.text
        _validate(openapi_spec, ANONYMIZE, "post", response)
    assert foreign_header.status_code in (403, 404)
    assert (await _user(session_factory, tenant_b, member_b["id"])).status == UserStatus.ACTIVE


@pytest.mark.parametrize("reason", ["", "   ", None])
async def test_blank_or_missing_reason_is_422(
    api: httpx.AsyncClient, session_factory: Factory, reason: Any
) -> None:
    tenant = await create_tenant(session_factory)
    admin = admin_of(tenant)
    _, member = await _create_member(api, admin)
    response = await _anonymize(api, admin, member["id"], reason=reason)
    assert response.status_code == 422
    assert response.headers["content-type"].startswith("application/problem+json")
    assert (await _user(session_factory, tenant, member["id"])).status == UserStatus.ACTIVE


async def test_missing_idempotency_key_is_rejected(
    api: httpx.AsyncClient, session_factory: Factory
) -> None:
    tenant = await create_tenant(session_factory)
    admin = admin_of(tenant)
    _, member = await _create_member(api, admin)
    response = await api.post(
        f"{V}/tenants/{_tid(tenant)}/users/{member['id']}/anonymize",
        headers=admin.headers(),
        json={"reason": "x"},
    )
    assert response.status_code == 422
    assert (await _user(session_factory, tenant, member["id"])).status == UserStatus.ACTIVE
