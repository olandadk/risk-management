"""F3-01/F3-02: udvidet resolve_identity_tenants og update_identity_preferred_language.

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-12

CR-2026-12-12-fase3-identity (godkendt af produktejer 2026-12-12). Kører den frosne kopi
`migrations/sql/0004_identity_profile_resolution.sql`, som indeholder identitetsblokken fra
docs/02-database-schema.sql og grantblokken fra docs/02b-database-roles.sql. Returtypen for
resolve_identity_tenants ændres; funktionen droppes og genoprettes, og dens ejerskab/EXECUTE
fra 02b gen-anvendes. 0001–0003 er uændrede.
"""

from collections.abc import Sequence

from alembic import op

from app.infrastructure.db.migration_sql import (
    as_create_or_replace,
    execute_script,
    extract_function,
    load_frozen_sql,
)

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SQL_FILE = "0004_identity_profile_resolution.sql"
SQL_SHA256 = "011e4bdff24a6d0635aeaea733fc762773031de4486a534f33714004599a9643"

# Funktionerne bruger ukvalificerede typer (preferred_language) ligesom resten af 02 (F2-01).
_SEARCH_PATH = "SET LOCAL search_path TO risk_management, public"

# Til downgrade: resolverens baseline-krop (0001) og dens ejerskab/grants (0002).
_BASELINE_FILE = "0001_risk_management_schema.sql"
_BASELINE_SHA256 = "4a93a7f098f13b05fdaff179ece2436c25e763d1cb925b3b4ed234835ae68a44"
_SYNC_SIGNATURE = (
    "risk_management.update_identity_preferred_language"
    "(uuid, uuid, risk_management.preferred_language)"
)
_RESOLVER_GRANTS = """
REVOKE ALL ON FUNCTION risk_management.resolve_identity_tenants(uuid, uuid) FROM PUBLIC;
ALTER FUNCTION risk_management.resolve_identity_tenants(uuid, uuid)
    OWNER TO risk_identity_definer;
GRANT EXECUTE ON FUNCTION risk_management.resolve_identity_tenants(uuid, uuid)
    TO risk_identity_resolver;
REVOKE EXECUTE ON FUNCTION risk_management.resolve_identity_tenants(uuid, uuid)
    FROM risk_app, PUBLIC;
"""


def upgrade() -> None:
    bind = op.get_bind()
    execute_script(bind, _SEARCH_PATH)
    execute_script(bind, load_frozen_sql(SQL_FILE, SQL_SHA256))
    execute_script(bind, "RESET search_path")


def downgrade() -> None:
    baseline = load_frozen_sql(_BASELINE_FILE, _BASELINE_SHA256)
    resolver = extract_function(baseline, "resolve_identity_tenants")
    bind = op.get_bind()
    execute_script(bind, _SEARCH_PATH)
    execute_script(
        bind,
        f"DROP FUNCTION {_SYNC_SIGNATURE};\n"
        "REVOKE UPDATE (preferred_language) ON risk_management.users "
        "FROM risk_identity_definer;\n"
        "DROP FUNCTION risk_management.resolve_identity_tenants(uuid, uuid);\n"
        + as_create_or_replace(resolver, "risk_management")
        + _RESOLVER_GRANTS,
    )
    execute_script(bind, "RESET search_path")
