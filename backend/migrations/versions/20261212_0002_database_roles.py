"""Rolle-bootstrap fra docs/02b-database-roles.sql (REV-007).

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-12

Kører den frosne, byte-identiske kopi `migrations/sql/0002_database_roles.sql`.
Opretter (idempotent) NOLOGIN-rollerne risk_identity_definer (BYPASSRLS),
risk_identity_resolver og risk_app samt grants og ejerskab af resolve_identity_tenants.
Kræver en migrationsrolle med CREATEROLE og ret til at tildele BYPASSRLS (F2-02).
Login-roller for runtime/resolver er deploy-konfiguration og oprettes ikke her.
"""

from collections.abc import Sequence

from alembic import op

from app.infrastructure.db.migration_sql import execute_script, load_frozen_sql

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SQL_FILE = "0002_database_roles.sql"
SQL_SHA256 = "8824097aa2d74a8ec634ed0678672ce2a8717e028f30dcd431597bf5e05fd030"


def upgrade() -> None:
    execute_script(op.get_bind(), load_frozen_sql(SQL_FILE, SQL_SHA256))


def downgrade() -> None:
    # Rollerne er klyngeglobale og kan deles af flere databaser; de fjernes ikke automatisk.
    raise RuntimeError("Revision 0002 (rolle-bootstrap) kan ikke nedgraderes automatisk")
