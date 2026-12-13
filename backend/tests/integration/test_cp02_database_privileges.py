"""CP-02 / F2-01 / F2-03 (Fase 12, Gate F): samlet bevis for databaseprivilegier og RLS.

03 »Release gates« pkt. 1 og »Sikkerhedspræcisering 2026-12-03«: runtime-rollen er hverken
owner, superuser eller BYPASSRLS. SECURITY DEFINER-funktioner ejes af den dedikerede NOLOGIN-
definer, pinner `search_path` og kan kun eksekveres af resolver-rollen. Runtime-rollen kan
ikke oprette objekter i schemas på sin `search_path` (afbøder F2-01). Append-only-tabeller kan
ikke ændres. Supplerer Fase 2/3-testene (`test_rls_tenant_context`, `test_identity_resolver`,
`test_migration_baseline`).
"""

import psycopg
import pytest
from sqlalchemy.engine import make_url

from tests.integration.conftest import MigratedDatabase

pytestmark = pytest.mark.integration

DEFINER_FUNCTIONS = {"resolve_identity_tenants", "update_identity_preferred_language"}
APPEND_ONLY = {
    "audit_events",
    "risk_assessments",
    "risk_assessment_values",
    "risk_status_history",
    "risk_ownership_history",
    "mitigating_action_history",
    "follow_up_entries",
    "user_anonymization_events",
}


def _connect(db: MigratedDatabase) -> psycopg.Connection:
    url = make_url(db.owner_url).set(drivername="postgresql")
    return psycopg.connect(url.render_as_string(hide_password=False), autocommit=True)


def test_runtime_roles_are_unprivileged_and_cannot_assume_definer(
    test_database: MigratedDatabase,
) -> None:
    with _connect(test_database) as conn:
        for role in ("risk_app", test_database.app_role, "risk_identity_resolver"):
            row = conn.execute(
                "SELECT rolsuper, rolbypassrls, rolcreaterole, rolcreatedb, "
                "  pg_has_role(%s, 'risk_identity_definer', 'MEMBER') "
                "FROM pg_roles WHERE rolname = %s",
                (role, role),
            ).fetchone()
            assert row == (False, False, False, False, False), role
        definer = conn.execute(
            "SELECT rolcanlogin, rolbypassrls FROM pg_roles WHERE rolname = 'risk_identity_definer'"
        ).fetchone()
        assert definer == (False, True)  # NOLOGIN BYPASSRLS (02b)
        owner = conn.execute(
            "SELECT DISTINCT pg_get_userbyid(c.relowner) FROM pg_class c "
            "JOIN pg_namespace n ON n.oid = c.relnamespace WHERE n.nspname = 'risk_management'"
        ).fetchall()
        assert {test_database.app_role, "risk_app"}.isdisjoint({r[0] for r in owner})


def test_security_definer_functions_are_pinned_owned_by_definer_and_not_public(
    test_database: MigratedDatabase,
) -> None:
    with _connect(test_database) as conn:
        rows = conn.execute(
            "SELECT p.proname, pg_get_userbyid(p.proowner), p.proconfig, "
            "  has_function_privilege('risk_app', p.oid, 'EXECUTE'), "
            "  has_function_privilege(%s, p.oid, 'EXECUTE'), "
            "  has_function_privilege('risk_identity_resolver', p.oid, 'EXECUTE'), "
            "  EXISTS (SELECT 1 FROM aclexplode(coalesce(p.proacl, acldefault('f', p.proowner))) a "
            "          WHERE a.grantee = 0 AND a.privilege_type = 'EXECUTE') "
            "FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace "
            "WHERE n.nspname = 'risk_management' AND p.prosecdef",
            (test_database.app_role,),
        ).fetchall()
    assert {r[0] for r in rows} == DEFINER_FUNCTIONS
    for name, owner, config, app_exec, login_exec, resolver_exec, public_exec in rows:
        assert owner == "risk_identity_definer", name
        assert any(c.startswith("search_path=risk_management") for c in config or []), name
        assert not app_exec and not login_exec and not public_exec, name
        assert resolver_exec, name


def test_runtime_role_cannot_create_objects_on_its_search_path(
    test_database: MigratedDatabase,
) -> None:
    """F2-01: triggerfunktioner uden pinnet `search_path` kan ikke kapres, når runtime-rollen
    ikke kan oprette objekter i `risk_management` eller `public`."""
    with _connect(test_database) as conn:
        for schema in ("risk_management", "public"):
            for role in ("risk_app", test_database.app_role, "risk_identity_resolver"):
                created = conn.execute(
                    "SELECT has_schema_privilege(%s, %s, 'CREATE')", (role, schema)
                ).fetchone()
                assert created == (False,), (role, schema)
        temp = conn.execute(
            "SELECT has_database_privilege(%s, current_database(), 'CREATE')",
            (test_database.app_role,),
        ).fetchone()
        assert temp == (False,)


def test_append_only_tables_reject_update_and_delete_privileges(
    test_database: MigratedDatabase,
) -> None:
    with _connect(test_database) as conn:
        for table in APPEND_ONLY:
            privileges = conn.execute(
                "SELECT has_table_privilege(%s, %s, 'UPDATE'), "
                "       has_table_privilege(%s, %s, 'DELETE'), "
                "       has_table_privilege(%s, %s, 'INSERT')",
                (
                    test_database.app_role,
                    f"risk_management.{table}",
                    test_database.app_role,
                    f"risk_management.{table}",
                    test_database.app_role,
                    f"risk_management.{table}",
                ),
            ).fetchone()
            assert privileges == (False, False, True), table


def test_every_tenant_table_is_forced_rls_with_tenant_policy(
    test_database: MigratedDatabase,
) -> None:
    with _connect(test_database) as conn:
        rows = conn.execute(
            "SELECT c.relname, c.relforcerowsecurity, "
            "  bool_and(pg_get_expr(p.polqual, p.polrelid) LIKE '%%app.tenant_id%%' "
            "       AND pg_get_expr(p.polwithcheck, p.polrelid) LIKE '%%app.tenant_id%%') "
            "FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
            "JOIN pg_attribute a ON a.attrelid = c.oid AND a.attname = 'tenant_id' "
            "LEFT JOIN pg_policy p ON p.polrelid = c.oid "
            "WHERE n.nspname = 'risk_management' AND c.relkind = 'r' "
            "GROUP BY c.relname, c.relforcerowsecurity"
        ).fetchall()
    assert rows, "ingen tenanttabeller fundet"
    for name, forced, tenant_policy in rows:
        assert forced and tenant_policy, name
