"""Gate B: ORM-modellerne matcher den migrerede SQL-kontrakt, og ingen ORM-relation kan omgå
tenant-FK'erne (06 §6 Fase 2 »Kontrol«)."""

from typing import Any

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import Connection, ForeignKeyConstraint, Table, inspect, text
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine
from sqlalchemy.pool import NullPool

from app.infrastructure.db.base import SCHEMA
from app.infrastructure.db.enums import PG_ENUMS
from app.infrastructure.db.models import Base
from tests.integration.conftest import MigratedDatabase

pytestmark = [pytest.mark.integration, pytest.mark.anyio]

# Tabeller uden tenant_id: produktskabeloner (globale referencedata) og tenants selv.
NON_TENANT_TABLES = {
    "product_template_versions",
    "product_template_level_labels",
    "product_template_matrix_cells",
    "product_template_catalog_items",
    "tenants",
}


def _diff(connection: Connection) -> list[Any]:
    context = MigrationContext.configure(
        connection,
        opts={
            "include_schemas": True,
            "compare_type": True,
            "include_name": lambda name, type_, _: type_ != "schema" or name == SCHEMA,
        },
    )
    return list(compare_metadata(context, Base.metadata))


async def test_alembic_compare_finds_no_difference(test_database: MigratedDatabase) -> None:
    # Egen engine uden search_path-option: risk_management må ikke være dialektens
    # default-schema, ellers sammenligner Alembic ukvalificeret mod kvalificeret metadata.
    engine = create_async_engine(test_database.owner_url, poolclass=NullPool)
    try:
        async with engine.connect() as conn:
            diff = await conn.run_sync(_diff)
    finally:
        await engine.dispose()
    assert diff == []


def _fk_signature(
    table: str, cols: list[str], ref_table: str, ref_cols: list[str], opts: dict[str, Any]
) -> tuple[Any, ...]:
    return (
        table,
        tuple(cols),
        ref_table,
        tuple(ref_cols),
        (opts.get("ondelete") or "NO ACTION").upper(),
        bool(opts.get("deferrable")),
        (opts.get("initially") or "IMMEDIATE").upper(),
    )


def _db_foreign_keys(connection: Connection) -> set[tuple[Any, ...]]:
    inspector = inspect(connection)
    result = set()
    for table in inspector.get_table_names(schema=SCHEMA):
        for fk in inspector.get_foreign_keys(table, schema=SCHEMA):
            result.add(
                _fk_signature(
                    table,
                    fk["constrained_columns"],
                    fk["referred_table"],
                    fk["referred_columns"],
                    fk.get("options", {}),
                )
            )
    return result


def _orm_foreign_keys() -> set[tuple[Any, ...]]:
    result = set()
    for table in Base.metadata.sorted_tables:
        for fk in table.foreign_key_constraints:
            result.add(
                _fk_signature(
                    table.name,
                    [c.name for c in fk.columns],
                    fk.referred_table.name,
                    [e.column.name for e in fk.elements],
                    {
                        "ondelete": fk.ondelete,
                        "deferrable": fk.deferrable,
                        "initially": fk.initially,
                    },
                )
            )
    return result


async def test_foreign_keys_match_including_options(owner_engine: AsyncEngine) -> None:
    async with owner_engine.connect() as conn:
        db_fks = await conn.run_sync(_db_foreign_keys)
    assert db_fks == _orm_foreign_keys()


def _db_indexes(connection: Connection) -> dict[str, bool]:
    rows = connection.execute(
        text(
            "SELECT i.relname, ix.indisunique FROM pg_index ix "
            "JOIN pg_class i ON i.oid = ix.indexrelid "
            "JOIN pg_namespace n ON n.oid = i.relnamespace "
            "WHERE n.nspname = :schema "
            "AND NOT EXISTS (SELECT 1 FROM pg_constraint c WHERE c.conindid = ix.indexrelid)"
        ),
        {"schema": SCHEMA},
    )
    return {name: unique for name, unique in rows}


async def test_standalone_indexes_match(owner_engine: AsyncEngine) -> None:
    async with owner_engine.connect() as conn:
        db_indexes = await conn.run_sync(_db_indexes)
    orm_indexes = {
        index.name: bool(index.unique)
        for table in Base.metadata.sorted_tables
        for index in table.indexes
    }
    assert db_indexes == orm_indexes


async def test_python_enums_equal_pg_enums(owner_engine: AsyncEngine) -> None:
    async with owner_engine.connect() as conn:
        rows = await conn.execute(
            text(
                "SELECT t.typname, array_agg(e.enumlabel ORDER BY e.enumsortorder) "
                "FROM pg_type t JOIN pg_enum e ON e.enumtypid = t.oid "
                "JOIN pg_namespace n ON n.oid = t.typnamespace "
                "WHERE n.nspname = :schema GROUP BY t.typname"
            ),
            {"schema": SCHEMA},
        )
        db_enums = {name: list(labels) for name, labels in rows}
    assert len(db_enums) == 20
    assert db_enums == {name: [m.value for m in cls] for name, (cls, _) in PG_ENUMS.items()}


def _tenant_tables() -> list[Table]:
    return [t for t in Base.metadata.sorted_tables if t.name not in NON_TENANT_TABLES]


def test_every_tenant_bound_table_has_non_null_tenant_id() -> None:
    """ORG-003 / 01 §26: tenant_id på alle tenantbundne tabeller."""
    tables = _tenant_tables()
    assert len(tables) == 33
    for table in tables:
        assert "tenant_id" in table.c, table.name
        assert table.c.tenant_id.nullable is False, table.name


def _is_tenant_safe(fk: ForeignKeyConstraint) -> bool:
    referred = fk.referred_table.name
    pairs = {(c.name, e.column.name) for c, e in zip(fk.columns, fk.elements, strict=True)}
    if referred in NON_TENANT_TABLES:
        return True  # tenants(id) eller globale produktskabeloner
    return ("tenant_id", "tenant_id") in pairs


def test_every_fk_between_tenant_tables_includes_tenant_id() -> None:
    """Relationer på tværs af tenants afvises af sammensatte FK'er (01 §23.2)."""
    offenders = [
        f"{table.name}.{[c.name for c in fk.columns]} -> {fk.referred_table.name}"
        for table in Base.metadata.sorted_tables
        for fk in table.foreign_key_constraints
        if not _is_tenant_safe(fk)
    ]
    assert offenders == []


def test_no_orm_relationships_can_bypass_tenant_fks() -> None:
    mappers = list(Base.registry.mappers)
    assert len(mappers) == 38
    with_relationships = [m.class_.__name__ for m in mappers if m.relationships]
    assert with_relationships == []


def test_no_generic_json_replacement_tables() -> None:
    """06 Fase 2: ingen generiske JSON-erstatninger. JSONB kun hvor SQL-kontrakten har det."""
    jsonb_columns = {
        f"{table.name}.{column.name}"
        for table in Base.metadata.sorted_tables
        for column in table.columns
        if column.type.__class__.__name__ == "JSONB"
    }
    assert jsonb_columns == {
        "import_staging_rows.normalized_data",
        "audit_events.before_data",
        "audit_events.after_data",
        "idempotency_keys.response_body",
    }
