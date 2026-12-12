"""Baseline: risk_management-schema fra docs/02-database-schema.sql (v2.2).

Revision ID: 0001
Revises:
Create Date: 2026-12-12

Kører den frosne, byte-identiske kopi `migrations/sql/0001_risk_management_schema.sql`
(SHA-256 = kildemanifestet i 06 §2.1). Må aldrig redigeres efter anvendelse; en senere
kontraktændring kræver en ny revision (06 §7.3, §11.3).
"""

from collections.abc import Sequence

from alembic import op

from app.infrastructure.db.migration_sql import execute_script, load_frozen_sql

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SQL_FILE = "0001_risk_management_schema.sql"
SQL_SHA256 = "4a93a7f098f13b05fdaff179ece2436c25e763d1cb925b3b4ed234835ae68a44"


def upgrade() -> None:
    execute_script(op.get_bind(), load_frozen_sql(SQL_FILE, SQL_SHA256))
    # Scriptet sætter search_path for sessionen; nulstil så Alembic-forbindelsen er neutral.
    execute_script(op.get_bind(), "RESET search_path")


def downgrade() -> None:
    # Ingen destruktiv downgrade af baseline (06 §6 Fase 2: expand/migrate/contract).
    # Recovery: gendan fra backup eller drop en tom database og kør upgrade igen.
    raise RuntimeError("Baseline-revisionen 0001 kan ikke nedgraderes")
