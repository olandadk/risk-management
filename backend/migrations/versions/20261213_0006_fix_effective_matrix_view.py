"""F6-10: lokal matrix prioriteres i v_effective_matrix_versions.

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-13

CR-2026-12-12-fase6-risks (godkendt af produktejer 2026-12-13). Viewet havde samme fejl som
F5-13: `ORDER BY (mc.unit_id = u.id) DESC` sorterede tenantkonfigurationen (NULL) først, så en
enheds lokale matrix aldrig blev valgt, og `is_local` blev NULL. Fejlen ramte også
`v_current_risk_assessment_values.current_zone`. Kører den frosne kopi
`migrations/sql/0006_fix_effective_matrix_view.sql` (CREATE OR REPLACE VIEW + security_invoker),
identisk med viewet i docs/02-database-schema.sql. 0001–0005 er uændrede.
"""

from collections.abc import Sequence

from alembic import op

from app.infrastructure.db.migration_sql import (
    as_create_or_replace_view,
    execute_script,
    extract_view,
    load_frozen_sql,
)

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SQL_FILE = "0006_fix_effective_matrix_view.sql"
SQL_SHA256 = "d0b833b021f3e0aedb657fcddb82b699d8e80bdd0f6ef246b79bd4e07da2a7c3"
VIEW = "v_effective_matrix_versions"

_SEARCH_PATH = "SET LOCAL search_path TO risk_management, public"

# Til downgrade: baseline-viewet fra den frosne, hash-låste 0001-kopi.
_BASELINE_FILE = "0001_risk_management_schema.sql"
_BASELINE_SHA256 = "4a93a7f098f13b05fdaff179ece2436c25e763d1cb925b3b4ed234835ae68a44"
_SECURITY_INVOKER = f"ALTER VIEW risk_management.{VIEW} SET (security_invoker = true);"


def upgrade() -> None:
    bind = op.get_bind()
    execute_script(bind, _SEARCH_PATH)
    execute_script(bind, load_frozen_sql(SQL_FILE, SQL_SHA256))
    execute_script(bind, "RESET search_path")


def downgrade() -> None:
    # Gendanner den tidligere (defekte) viewdefinition fra baseline, jf. CR'ens rollback-afsnit.
    baseline = load_frozen_sql(_BASELINE_FILE, _BASELINE_SHA256)
    bind = op.get_bind()
    execute_script(bind, _SEARCH_PATH)
    execute_script(bind, as_create_or_replace_view(extract_view(baseline, VIEW), "risk_management"))
    execute_script(bind, _SECURITY_INVOKER)
    execute_script(bind, "RESET search_path")
