"""Policy-tests (06 §10) og If-Match-parsing (ADR-0001 pkt. 3)."""

import uuid

import pytest

from app.api.headers import parse_if_match
from app.api.problem import status_for_domain_error
from app.application.identity import build_me
from app.domain import errors
from app.domain.policy import Permission, Principal, TenantRoleName, is_allowed, require
from app.domain.tenant_scope import TenantScope
from app.infrastructure.db.enums import PreferredLanguage
from app.infrastructure.db.identity import IdentityTenant


def _principal(*roles: TenantRoleName) -> Principal:
    return Principal(TenantScope(uuid.uuid4()), uuid.uuid4(), frozenset(roles))


@pytest.mark.parametrize(
    ("roles", "permission", "allowed"),
    [
        ((TenantRoleName.TENANT_ADMIN,), Permission.TENANT_READ, True),
        ((TenantRoleName.MEMBER,), Permission.TENANT_READ, True),
        ((TenantRoleName.TENANT_ADMIN,), Permission.TENANT_UPDATE, True),
        ((TenantRoleName.MEMBER,), Permission.TENANT_UPDATE, False),
        ((TenantRoleName.MEMBER, TenantRoleName.TENANT_ADMIN), Permission.TENANT_UPDATE, True),
    ],
)
def test_policy_matrix(
    roles: tuple[TenantRoleName, ...], permission: Permission, allowed: bool
) -> None:
    assert is_allowed(_principal(*roles), permission) is allowed


def test_require_raises_access_denied() -> None:
    with pytest.raises(errors.AccessDeniedError):
        require(_principal(TenantRoleName.MEMBER), Permission.TENANT_UPDATE)


def test_principal_unit_role_lookup_is_read_only() -> None:
    principal = _principal(TenantRoleName.MEMBER)
    assert principal.unit_role(uuid.uuid4()) is None
    with pytest.raises(TypeError):
        principal.unit_roles[uuid.uuid4()] = "USER"  # type: ignore[index]


@pytest.mark.parametrize(("value", "expected"), [("1", 1), ('"3"', 3), (' "42" ', 42)])
def test_if_match_accepts_integer_versions(value: str, expected: int) -> None:
    assert parse_if_match(value) == expected


@pytest.mark.parametrize(
    "value", ["", "0", '"0"', "*", 'W/"3"', '"3', '3"', "3, 4", "-1", "1.0", "abc", "1" * 19]
)
def test_if_match_rejects_other_values(value: str) -> None:
    with pytest.raises(errors.RequestValidationFailedError):
        parse_if_match(value)


@pytest.mark.parametrize(
    ("error", "status"),
    [
        (errors.NotFoundError(), 404),
        (errors.PersistencePermissionError(), 404),
        (errors.AccessDeniedError(), 403),
        (errors.NoActiveProfileError(), 403),
        (errors.PreconditionFailedError(), 412),
        (errors.ConflictError(), 409),
        (errors.ConstraintViolationError(), 422),
        (errors.RequestValidationFailedError("body.x", "bad"), 422),
        (errors.DomainError(), 500),
    ],
)
def test_domain_error_status_mapping(error: errors.DomainError, status: int) -> None:
    assert status_for_domain_error(error) == status


def _profile(name: str, user_id: uuid.UUID, admin: bool, lang: str) -> IdentityTenant:
    return IdentityTenant(
        tenant_id=uuid.uuid4(),
        user_id=user_id,
        tenant_name=name,
        is_company_admin=admin,
        display_name=f"User {name}",
        email=None,
        preferred_language=PreferredLanguage(lang),
    )


def test_me_uses_first_profile_by_tenant_name_then_user_id() -> None:
    low, high = uuid.UUID(int=1), uuid.UUID(int=2)
    view = build_me(
        [
            _profile("Beta", low, True, "da"),
            _profile("Alpha", high, False, "en"),
            _profile("Alpha", low, True, "da"),
        ]
    )
    assert view.user.id == low and view.user.display_name == "User Alpha"
    assert view.preferred_language is PreferredLanguage.DA
    assert [(t.name, t.tenant_role.value) for t in view.tenants] == [
        ("Alpha", "TENANT_ADMIN"),
        ("Alpha", "MEMBER"),
        ("Beta", "TENANT_ADMIN"),
    ]


def test_me_without_profiles_is_no_active_profile() -> None:
    with pytest.raises(errors.NoActiveProfileError):
        build_me([])
