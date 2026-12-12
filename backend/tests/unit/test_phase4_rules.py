"""Fase 4 unit-tests: policy pr. rolle (06 §10 »Policy-tests«), organisationsregler (F4-07),
cursor og idempotency-fingeraftryk (F4-08)."""

import uuid
from types import MappingProxyType

import pytest

from app.api.problem import status_for_domain_error
from app.application.idempotency import IdempotentRequest, fingerprint
from app.application.pagination import (
    decode_code_cursor,
    decode_name_cursor,
    encode_cursor,
    make_page,
)
from app.domain import errors
from app.domain.organization import (
    LastTenantAdminError,
    MemberState,
    PrimaryUnitAdminError,
    ensure_primary_admin_kept,
    ensure_tenant_keeps_admin,
    require_non_blank,
)
from app.domain.policy import (
    Permission,
    Principal,
    TenantRoleName,
    UnitRoleName,
    can_manage_unit_members,
    can_see_unit,
    is_allowed,
)
from app.domain.tenant_scope import TenantScope

UNIT = uuid.uuid4()
OTHER = uuid.uuid4()


def _p(role: TenantRoleName, units: dict[uuid.UUID, UnitRoleName] | None = None) -> Principal:
    return Principal(
        TenantScope(uuid.uuid4()), uuid.uuid4(), frozenset({role}), MappingProxyType(units or {})
    )


ADMIN = _p(TenantRoleName.TENANT_ADMIN)
UNIT_ADMIN = _p(TenantRoleName.MEMBER, {UNIT: UnitRoleName.UNIT_ADMIN})
USER = _p(TenantRoleName.MEMBER, {UNIT: UnitRoleName.USER})
OUTSIDER = _p(TenantRoleName.MEMBER)


@pytest.mark.parametrize(
    ("principal", "permission", "allowed"),
    [
        (ADMIN, Permission.TENANT_MEMBERS_READ, True),
        (UNIT_ADMIN, Permission.TENANT_MEMBERS_READ, True),
        (USER, Permission.TENANT_MEMBERS_READ, False),
        (OUTSIDER, Permission.TENANT_MEMBERS_READ, False),
        (ADMIN, Permission.TENANT_MEMBERS_MANAGE, True),
        (UNIT_ADMIN, Permission.TENANT_MEMBERS_MANAGE, False),
        (ADMIN, Permission.UNITS_MANAGE, True),
        (UNIT_ADMIN, Permission.UNITS_MANAGE, False),
        (USER, Permission.UNITS_MANAGE, False),
    ],
)
def test_phase4_policy_matrix(principal: Principal, permission: Permission, allowed: bool) -> None:
    assert is_allowed(principal, permission) is allowed


def test_unit_visibility_and_member_management() -> None:
    assert can_see_unit(ADMIN, OTHER, unit_is_active=False)
    assert can_see_unit(USER, UNIT, unit_is_active=True)
    assert not can_see_unit(USER, UNIT, unit_is_active=False)
    assert not can_see_unit(USER, OTHER, unit_is_active=True)
    assert can_manage_unit_members(ADMIN, OTHER)
    assert can_manage_unit_members(UNIT_ADMIN, UNIT)
    assert not can_manage_unit_members(UNIT_ADMIN, OTHER)  # IAM-006: rolle pr. enhed
    assert not can_manage_unit_members(USER, UNIT)


def test_last_tenant_admin_rule() -> None:
    a, b = uuid.uuid4(), uuid.uuid4()
    demoted = MemberState(TenantRoleName.MEMBER, True)
    deactivated = MemberState(TenantRoleName.TENANT_ADMIN, False)
    for after in (demoted, deactivated):
        with pytest.raises(LastTenantAdminError):
            ensure_tenant_keeps_admin([a], a, after)
        ensure_tenant_keeps_admin([a, b], a, after)
    ensure_tenant_keeps_admin([a], b, demoted)  # target er ikke admin
    ensure_tenant_keeps_admin([a], a, MemberState(TenantRoleName.TENANT_ADMIN, True))


def test_primary_unit_admin_rule() -> None:
    primary, other = uuid.uuid4(), uuid.uuid4()
    with pytest.raises(PrimaryUnitAdminError):
        ensure_primary_admin_kept(
            primary, primary, role_after=UnitRoleName.USER, is_active_after=True
        )
    with pytest.raises(PrimaryUnitAdminError):
        ensure_primary_admin_kept(
            primary, primary, role_after=UnitRoleName.UNIT_ADMIN, is_active_after=False
        )
    ensure_primary_admin_kept(primary, other, role_after=UnitRoleName.USER, is_active_after=False)


def test_organization_errors_map_to_409_and_blank_to_422() -> None:
    assert status_for_domain_error(LastTenantAdminError()) == 409
    assert status_for_domain_error(PrimaryUnitAdminError()) == 409
    assert status_for_domain_error(errors.IdempotencyKeyReusedError()) == 409
    with pytest.raises(errors.RequestValidationFailedError) as exc:
        require_non_blank("  ", "body.name")
    assert exc.value.path == "body.name"


def test_cursor_round_trip_and_rejection() -> None:
    uid = uuid.uuid4()
    assert decode_name_cursor(encode_cursor(["Åse", uid])) == ("Åse", uid)
    assert decode_code_cursor(encode_cursor(["P1"])) == "P1"
    assert decode_name_cursor(None) is None
    for bad in ("x", encode_cursor(["only-one"]), encode_cursor(["a", "not-uuid"])):
        with pytest.raises(errors.RequestValidationFailedError):
            decode_name_cursor(bad)


def test_make_page_uses_extra_row_for_has_more() -> None:
    page = make_page([1, 2, 3], 2, lambda v: (str(v),))
    assert page.items == [1, 2] and page.has_more and page.next_cursor == encode_cursor(["2"])
    last = make_page([1], 2, lambda v: (str(v),))
    assert not last.has_more and last.next_cursor is None


def test_idempotency_fingerprint_is_stable_and_sensitive() -> None:
    actor = uuid.uuid4()
    base = IdempotentRequest("key-1234", "createProgram", {}, {"code": "A", "name": "N"})
    same = IdempotentRequest("key-1234", "createProgram", {}, {"name": "N", "code": "A"})
    assert fingerprint(base, actor) == fingerprint(same, actor)
    assert fingerprint(base, actor) != fingerprint(base, uuid.uuid4())
    changed = IdempotentRequest("key-1234", "createProgram", {}, {"code": "B", "name": "N"})
    assert fingerprint(base, actor) != fingerprint(changed, actor)
    other_op = IdempotentRequest("key-1234", "createProject", {}, {"code": "A", "name": "N"})
    assert fingerprint(base, actor) != fingerprint(other_op, actor)
