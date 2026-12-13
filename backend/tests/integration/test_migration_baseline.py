"""Gate B: Alembic etablerer en tom PostgreSQL 15+-database fra SQL-kontrakten (07 F-015)."""

import uuid
from collections.abc import Iterator
from pathlib import Path

import psycopg
import pytest
from alembic import command
from alembic.config import Config
from psycopg import errors, sql
from sqlalchemy.engine import make_url

from app.infrastructure.db.migration_sql import extract_function
from app.infrastructure.db.models import Base
from tests.integration.conftest import BACKEND_DIR, MigratedDatabase, run_alembic_upgrade

pytestmark = pytest.mark.integration

TEMPLATE_TABLES = {
    "product_template_versions",
    "product_template_level_labels",
    "product_template_matrix_cells",
    "product_template_catalog_items",
}
VIEWS = {
    "v_effective_matrix_versions",
    "v_current_risk_assessments",
    "v_current_risk_assessment_values",
    "v_owned_risk_register",
    "v_linked_risk_register",
}


def _connect(db: MigratedDatabase) -> psycopg.Connection:
    url = make_url(db.owner_url).set(drivername="postgresql")
    return psycopg.connect(url.render_as_string(hide_password=False), autocommit=True)


def _column(conn: psycopg.Connection, query: str) -> list[object]:
    return [row[0] for row in conn.execute(query).fetchall()]


def test_server_is_postgresql_15_or_newer(test_database: MigratedDatabase) -> None:
    with _connect(test_database) as conn:
        version = _column(conn, "SELECT current_setting('server_version_num')::int")[0]
    assert isinstance(version, int) and version >= 150000


def test_upgrade_creates_all_contract_tables_and_views(test_database: MigratedDatabase) -> None:
    with _connect(test_database) as conn:
        tables = set(
            _column(conn, "SELECT tablename FROM pg_tables WHERE schemaname = 'risk_management'")
        )
        views = set(
            _column(conn, "SELECT viewname FROM pg_views WHERE schemaname = 'risk_management'")
        )
        version = _column(conn, "SELECT version_num FROM public.alembic_version")
    assert len(tables) == 38
    assert tables == {t.name for t in Base.metadata.sorted_tables}
    assert views == VIEWS
    assert version == ["0007"]


def test_views_are_security_invoker(test_database: MigratedDatabase) -> None:
    with _connect(test_database) as conn:
        rows = conn.execute(
            "SELECT c.relname, c.reloptions FROM pg_class c "
            "JOIN pg_namespace n ON n.oid = c.relnamespace "
            "WHERE n.nspname = 'risk_management' AND c.relkind = 'v'"
        ).fetchall()
    assert {name for name, _ in rows} == VIEWS
    for name, options in rows:
        assert options is not None and "security_invoker=true" in options, name


def test_rls_enabled_and_forced_on_all_tenant_tables(test_database: MigratedDatabase) -> None:
    with _connect(test_database) as conn:
        rows = conn.execute(
            "SELECT c.relname, c.relrowsecurity, c.relforcerowsecurity, "
            "  (SELECT count(*) FROM pg_policy p WHERE p.polrelid = c.oid) "
            "FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
            "WHERE n.nspname = 'risk_management' AND c.relkind = 'r'"
        ).fetchall()
    protected = {name for name, enabled, forced, policies in rows if enabled and forced}
    unprotected = {name for name, enabled, forced, _ in rows if not (enabled or forced)}
    assert len(protected) == 34
    assert unprotected == TEMPLATE_TABLES
    assert all(policies == 1 for name, _, _, policies in rows if name in protected)


def test_product_template_seed(test_database: MigratedDatabase) -> None:
    with _connect(test_database) as conn:
        version = conn.execute(
            "SELECT id, status, published_at IS NOT NULL "
            "FROM risk_management.product_template_versions"
        ).fetchall()
        assert len(version) == 1 and version[0][1] == "published" and version[0][2]
        template_id = version[0][0]
        counts = conn.execute(
            "SELECT "
            " (SELECT count(*) FROM risk_management.product_template_level_labels "
            "  WHERE template_version_id = %(t)s),"
            " (SELECT count(DISTINCT (probability, impact)) "
            "  FROM risk_management.product_template_matrix_cells "
            "  WHERE template_version_id = %(t)s),"
            " (SELECT count(*) FROM risk_management.product_template_catalog_items "
            "  WHERE template_version_id = %(t)s AND catalog_type = 'risk_category')",
            {"t": template_id},
        ).fetchone()
    assert counts == (10, 25, 10)


def test_repeated_upgrade_is_a_noop(test_database: MigratedDatabase) -> None:
    run_alembic_upgrade(test_database.owner_url)
    with _connect(test_database) as conn:
        assert _column(conn, "SELECT version_num FROM public.alembic_version") == ["0007"]
        assert _column(conn, "SELECT count(*) FROM risk_management.product_template_versions") == [
            1
        ]


@pytest.mark.parametrize("target", ["0001", "base"])
def test_downgrade_is_refused_and_leaves_schema_intact(
    test_database: MigratedDatabase, monkeypatch: pytest.MonkeyPatch, target: str
) -> None:
    monkeypatch.setenv("RISK_MIGRATION_DATABASE_URL", test_database.owner_url)
    # Hele downgrade-kørslen er én transaktion: også 0007 → 0002 rulles tilbage.
    with pytest.raises(RuntimeError, match="nedgraderes"):
        command.downgrade(Config(str(BACKEND_DIR / "alembic.ini")), target)
    with _connect(test_database) as conn:
        assert _column(conn, "SELECT version_num FROM public.alembic_version") == ["0007"]
        assert (
            len(
                _column(
                    conn, "SELECT tablename FROM pg_tables WHERE schemaname = 'risk_management'"
                )
            )
            == 38
        )


CONTRACT_02 = Path(__file__).resolve().parents[3] / "docs" / "02-database-schema.sql"


def test_matrix_component_function_matches_contract(test_database: MigratedDatabase) -> None:
    contract = extract_function(
        CONTRACT_02.read_text(encoding="utf-8"), "prevent_published_matrix_component_change"
    )
    expected_body = contract.split("$$", 2)[1]
    with _connect(test_database) as conn:
        body = _column(
            conn,
            "SELECT prosrc FROM pg_proc "
            "WHERE proname = 'prevent_published_matrix_component_change'",
        )
    assert body == [expected_body]


@pytest.fixture
def scratch_database(test_database: MigratedDatabase) -> Iterator[str]:
    """Separat tom database til at afprøve opgradering af en eksisterende 0002-database."""
    admin = make_url(test_database.owner_url)
    name = f"risk_test_up_{uuid.uuid4().hex[:8]}"
    libpq = admin.set(drivername="postgresql").render_as_string(hide_password=False)
    with psycopg.connect(libpq, autocommit=True) as conn:
        conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
    try:
        yield admin.set(database=name).render_as_string(hide_password=False)
    finally:
        with psycopg.connect(libpq, autocommit=True) as conn:
            conn.execute(
                sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(name))
            )


def _insert_orphan_cell(sa_url: str) -> None:
    """Skriv en matrixcelle til en ikke-eksisterende version: triggeren kører før FK-tjekket."""
    libpq = make_url(sa_url).set(drivername="postgresql").render_as_string(hide_password=False)
    with psycopg.connect(libpq, options="-c search_path=risk_management,public") as conn:
        conn.execute(
            "INSERT INTO matrix_cells (tenant_id, matrix_version_id, probability, impact, zone) "
            "VALUES (%s, %s, 1, 1, 'green')",
            (uuid.uuid4(), uuid.uuid4()),
        )


def test_existing_0002_database_is_fixed_by_0003(
    scratch_database: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("RISK_MIGRATION_DATABASE_URL", scratch_database)
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    command.upgrade(config, "0002")
    with pytest.raises(errors.AmbiguousColumn):  # F2-05 før rettelsen
        _insert_orphan_cell(scratch_database)
    command.upgrade(config, "head")
    with pytest.raises(errors.ForeignKeyViolation):  # triggeren passerer; FK afviser
        _insert_orphan_cell(scratch_database)


IDENTITY_FUNCTIONS = ("resolve_identity_tenants", "update_identity_preferred_language")


@pytest.mark.parametrize("name", IDENTITY_FUNCTIONS)
def test_identity_function_matches_contract_and_is_owned_by_definer(
    test_database: MigratedDatabase, name: str
) -> None:
    """CR-2026-12-12-fase3-identity: krop = 02, SECURITY DEFINER, ejer risk_identity_definer."""
    expected_body = extract_function(CONTRACT_02.read_text(encoding="utf-8"), name).split("$$", 2)[
        1
    ]
    with _connect(test_database) as conn:
        rows = conn.execute(
            "SELECT p.prosrc, p.prosecdef, pg_get_userbyid(p.proowner), p.proconfig "
            "FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace "
            "WHERE n.nspname = 'risk_management' AND p.proname = %s",
            (name,),
        ).fetchall()
        assert len(rows) == 1
        body, secdef, owner, config = rows[0]
        can_execute = {
            role: _column(
                conn,
                f"SELECT has_function_privilege('{role}', "
                f"'risk_management.{name}'::regproc, 'EXECUTE')",
            )[0]
            for role in (
                "risk_app",
                "risk_identity_resolver",
                test_database.app_role,
                test_database.resolver_role,
            )
        }
    assert body == expected_body
    assert secdef and owner == "risk_identity_definer"
    assert config == ["search_path=risk_management, pg_temp"]
    assert can_execute == {
        "risk_app": False,
        "risk_identity_resolver": True,
        test_database.app_role: False,
        test_database.resolver_role: True,
    }


def test_definer_has_only_column_update_on_users(test_database: MigratedDatabase) -> None:
    with _connect(test_database) as conn:
        table_update = _column(
            conn,
            "SELECT has_table_privilege('risk_identity_definer', 'risk_management.users', "
            "'UPDATE')",
        )
        columns = _column(
            conn,
            "SELECT attname FROM pg_attribute WHERE attrelid = 'risk_management.users'::regclass "
            "AND attnum > 0 AND NOT attisdropped AND has_column_privilege("
            "'risk_identity_definer', 'risk_management.users', attname, 'UPDATE') ORDER BY 1",
        )
        resolver_select = _column(
            conn,
            "SELECT count(*) FROM pg_tables t WHERE t.schemaname = 'risk_management' AND "
            "has_table_privilege('risk_identity_resolver', "
            "quote_ident(t.schemaname) || '.' || quote_ident(t.tablename), 'SELECT')",
        )
    assert table_update == [False]
    assert columns == ["preferred_language"]
    assert resolver_select == [0]


def test_existing_0003_database_upgrades_to_0004_and_back(
    scratch_database: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("RISK_MIGRATION_DATABASE_URL", scratch_database)
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    libpq = make_url(scratch_database).set(drivername="postgresql")
    query = (
        "SELECT pg_get_function_result('risk_management.resolve_identity_tenants'::regproc), "
        "pg_get_userbyid(proowner), "
        "to_regproc('risk_management.update_identity_preferred_language') IS NOT NULL "
        "FROM pg_proc WHERE proname = 'resolve_identity_tenants'"
    )
    command.upgrade(config, "0003")
    with psycopg.connect(libpq.render_as_string(hide_password=False)) as conn:
        before = conn.execute(query).fetchone()
    command.upgrade(config, "head")
    with psycopg.connect(libpq.render_as_string(hide_password=False)) as conn:
        after = conn.execute(query).fetchone()
    command.downgrade(config, "0003")
    with psycopg.connect(libpq.render_as_string(hide_password=False)) as conn:
        restored = conn.execute(query).fetchone()
    assert before is not None and after is not None
    assert "display_name" not in before[0] and before[1:] == ("risk_identity_definer", False)
    assert "preferred_language" in after[0] and after[1:] == ("risk_identity_definer", True)
    assert restored == before


def test_existing_0004_database_upgrades_to_0005_and_back(
    scratch_database: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """F5-13: lokal matrixkonfiguration prioriteres i effective_matrix_version_id()."""
    monkeypatch.setenv("RISK_MIGRATION_DATABASE_URL", scratch_database)
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    libpq = make_url(scratch_database).set(drivername="postgresql")
    query = (
        "SELECT pg_get_functiondef('risk_management.effective_matrix_version_id'::regproc), "
        "pg_get_userbyid(proowner) FROM pg_proc WHERE proname = 'effective_matrix_version_id'"
    )
    command.upgrade(config, "0004")
    with psycopg.connect(libpq.render_as_string(hide_password=False)) as conn:
        before = conn.execute(query).fetchone()
    command.upgrade(config, "head")
    with psycopg.connect(libpq.render_as_string(hide_password=False)) as conn:
        after = conn.execute(query).fetchone()
    command.downgrade(config, "0004")
    with psycopg.connect(libpq.render_as_string(hide_password=False)) as conn:
        restored = conn.execute(query).fetchone()
    assert before is not None and after is not None
    assert "(mc.unit_id = p_unit) DESC" in before[0]
    assert "(mc.unit_id IS NOT NULL) DESC" in after[0] and after[1] == before[1]
    assert restored == before


def test_existing_0005_database_upgrades_to_0006_and_back(
    scratch_database: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """F6-10: v_effective_matrix_versions prioriterer lokal matrix; security_invoker bevares."""
    monkeypatch.setenv("RISK_MIGRATION_DATABASE_URL", scratch_database)
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    libpq = make_url(scratch_database).set(drivername="postgresql")
    query = (
        "SELECT pg_get_viewdef('risk_management.v_effective_matrix_versions'::regclass), "
        "c.reloptions, pg_get_userbyid(c.relowner) FROM pg_class c "
        "WHERE c.oid = 'risk_management.v_effective_matrix_versions'::regclass"
    )
    command.upgrade(config, "0005")
    with psycopg.connect(libpq.render_as_string(hide_password=False)) as conn:
        before = conn.execute(query).fetchone()
    command.upgrade(config, "head")
    with psycopg.connect(libpq.render_as_string(hide_password=False)) as conn:
        after = conn.execute(query).fetchone()
    command.downgrade(config, "0005")
    with psycopg.connect(libpq.render_as_string(hide_password=False)) as conn:
        restored = conn.execute(query).fetchone()
    assert before is not None and after is not None
    assert "(mc.unit_id = u.id) DESC" in before[0]
    assert "(mc.unit_id IS NOT NULL) DESC" in after[0]
    assert after[1] == before[1] == ["security_invoker=true"]
    assert after[2] == before[2]
    assert restored == before


def test_existing_0006_database_upgrades_to_0007_and_back(
    scratch_database: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """F12-11: assign_risk_business_id() afkorter ikke længere Risk ID ved nr. 1000+."""
    monkeypatch.setenv("RISK_MIGRATION_DATABASE_URL", scratch_database)
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    libpq = make_url(scratch_database).set(drivername="postgresql")
    query = (
        "SELECT prosrc FROM pg_proc WHERE oid = 'risk_management.assign_risk_business_id'::regproc"
    )
    command.upgrade(config, "0006")
    with psycopg.connect(libpq.render_as_string(hide_password=False)) as conn:
        before = conn.execute(query).fetchone()
    command.upgrade(config, "head")
    with psycopg.connect(libpq.render_as_string(hide_password=False)) as conn:
        after = conn.execute(query).fetchone()
        version = _column(conn, "SELECT version_num FROM public.alembic_version")
    command.downgrade(config, "0006")
    with psycopg.connect(libpq.render_as_string(hide_password=False)) as conn:
        restored = conn.execute(query).fetchone()
    assert before is not None and after is not None
    assert "lpad(allocated::text, 3, '0')" in before[0]
    assert "GREATEST(3, length(allocated::text))" in after[0]
    assert version == ["0007"]
    assert restored == before
