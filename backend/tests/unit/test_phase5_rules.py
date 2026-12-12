"""Fase 5 unit-tests: matrixvalidering (MAT-001–MAT-007, F5-09), policy for kataloger/matrix
(05 §3.3, F5-04), katalogcursor og zonemapping."""

import uuid
from types import MappingProxyType

import pytest

from app.api.problem import status_for_domain_error
from app.application.catalogs import _decode_catalog_cursor
from app.application.matrix import DB_TO_ZONE, ZONE_TO_DB
from app.application.pagination import encode_cursor
from app.domain import errors
from app.domain.catalogs import CatalogNameTakenError
from app.domain.matrix import (
    LEVELS,
    AlreadyInheritsError,
    Cell,
    Level,
    LocalMatrixExistsError,
    MatrixDefinition,
    NoTenantMatrixError,
    Zone,
    cell_score,
    validate_matrix,
)
from app.domain.policy import (
    Permission,
    Principal,
    TenantRoleName,
    UnitRoleName,
    can_manage_unit_configuration,
    is_allowed,
)
from app.domain.tenant_scope import TenantScope
from app.infrastructure.db.enums import RiskZone

UNIT = uuid.uuid4()


def _principal(tenant_admin: bool = False, unit_role: UnitRoleName | None = None) -> Principal:
    return Principal(
        scope=TenantScope(uuid.uuid4()),
        user_id=uuid.uuid4(),
        tenant_roles=frozenset(
            {TenantRoleName.TENANT_ADMIN if tenant_admin else TenantRoleName.MEMBER}
        ),
        unit_roles=MappingProxyType({UNIT: unit_role} if unit_role else {}),
    )


def _levels() -> tuple[Level, ...]:
    return tuple(Level(v, f"DA {v}", f"EN {v}") for v in LEVELS)


def _definition(cells: tuple[Cell, ...] | None = None) -> MatrixDefinition:
    zones = list(Zone)
    return MatrixDefinition(
        _levels(),
        _levels(),
        cells or tuple(Cell(p, i, zones[(p + 2 * i) % 4]) for p in LEVELS for i in LEVELS),
    )


def test_valid_matrix_keeps_every_cell_zone_as_given() -> None:
    definition = _definition()
    valid = validate_matrix(definition)
    given = {(c.probability, c.impact): c.zone for c in definition.cells}
    assert {(c.probability, c.impact): c.zone for c in valid.cells} == given
    assert len(valid.cells) == 25


@pytest.mark.parametrize(("p", "i"), [(p, i) for p in LEVELS for i in LEVELS])
def test_score_is_display_only_probability_times_impact(p: int, i: int) -> None:
    # Alle 25 celler: score = P×I; farven afhænger ikke af scoren (MAT-007).
    assert cell_score(p, i) == p * i
    for zone in Zone:
        assert Cell(p, i, zone).zone is zone


def test_same_score_cells_may_have_different_zones() -> None:
    cells = tuple(
        Cell(p, i, Zone.RED if (p, i) == (2, 3) else Zone.GREEN) for p in LEVELS for i in LEVELS
    )
    valid = validate_matrix(_definition(cells))
    zones = {(c.probability, c.impact): c.zone for c in valid.cells}
    assert cell_score(2, 3) == cell_score(3, 2)
    assert zones[(2, 3)] is Zone.RED and zones[(3, 2)] is Zone.GREEN


@pytest.mark.parametrize(
    "mutate",
    [
        lambda d: MatrixDefinition(d.probability_levels[:4], d.impact_levels, d.cells),
        lambda d: MatrixDefinition(
            d.probability_levels,
            (*d.impact_levels[:4], Level(4, "x", "y")),
            d.cells,
        ),
        lambda d: MatrixDefinition(
            (Level(1, " ", "EN"), *d.probability_levels[1:]), d.impact_levels, d.cells
        ),
        lambda d: MatrixDefinition(d.probability_levels, d.impact_levels, d.cells[:24]),
        lambda d: MatrixDefinition(
            d.probability_levels, d.impact_levels, (*d.cells[:24], d.cells[0])
        ),
    ],
    ids=["missing-level", "duplicate-level", "blank-label", "24-cells", "duplicate-cell"],
)
def test_invalid_matrix_is_rejected(mutate: object) -> None:
    with pytest.raises(errors.RequestValidationFailedError):
        validate_matrix(mutate(_definition()))  # type: ignore[operator]


def test_zone_mapping_is_bijective_with_database_enum() -> None:
    assert set(ZONE_TO_DB) == set(Zone) and set(DB_TO_ZONE) == set(RiskZone)
    assert all(DB_TO_ZONE[ZONE_TO_DB[z]] is z for z in Zone)


@pytest.mark.parametrize(
    ("permission", "admin", "member"),
    [
        (Permission.TENANT_CATALOGS_READ, True, True),
        (Permission.TENANT_CATALOGS_MANAGE, True, False),
        (Permission.TENANT_MATRIX_MANAGE, True, False),
    ],
)
def test_tenant_catalog_and_matrix_policy(
    permission: Permission, admin: bool, member: bool
) -> None:
    assert is_allowed(_principal(tenant_admin=True), permission) is admin
    assert is_allowed(_principal(unit_role=UnitRoleName.UNIT_ADMIN), permission) is member


@pytest.mark.parametrize(
    ("tenant_admin", "role", "expected"),
    [
        (True, None, True),
        (False, UnitRoleName.UNIT_ADMIN, True),
        (False, UnitRoleName.USER, False),
        (False, None, False),
    ],
)
def test_local_configuration_policy(
    tenant_admin: bool, role: UnitRoleName | None, expected: bool
) -> None:
    assert can_manage_unit_configuration(_principal(tenant_admin, role), UNIT) is expected


def test_catalog_cursor_round_trip_and_rejects_garbage() -> None:
    item = uuid.uuid4()
    assert _decode_catalog_cursor(encode_cursor((1, "navn", item))) == (1, "navn", item)
    assert _decode_catalog_cursor(None) is None
    for bad in ("x", encode_cursor((2, "n", item)), encode_cursor(("a", "n", item))):
        with pytest.raises(errors.RequestValidationFailedError):
            _decode_catalog_cursor(bad)


@pytest.mark.parametrize(
    "error",
    [CatalogNameTakenError, LocalMatrixExistsError, AlreadyInheritsError, NoTenantMatrixError],
)
def test_catalog_and_matrix_conflicts_map_to_409(error: type[errors.DomainError]) -> None:
    assert status_for_domain_error(error()) == 409
