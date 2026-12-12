"""F5-13: lokal matrix prioriteres i effective_matrix_version_id().

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-12

CR-2026-12-12-fase5-catalogs-matrix (godkendt af produktejer 2026-12-12). `ORDER BY
(mc.unit_id = p_unit) DESC` sorterede tenantkonfigurationen (NULL) først, så en enheds lokale
matrix aldrig blev valgt (MAT-013/MAT-014; rammer også validate_assessment_scope). Kører den
frosne kopi `migrations/sql/0005_fix_effective_matrix_version.sql` (CREATE OR REPLACE
FUNCTION), identisk med funktionen i docs/02-database-schema.sql. 0001–0004 er uændrede.
"""

from collections.abc import Sequence

from alembic import op

from app.infrastructure.db.migration_sql import (
    as_create_or_replace,
    execute_script,
    extract_function,
    load_frozen_sql,
)

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SQL_FILE = "0005_fix_effective_matrix_version.sql"
SQL_SHA256 = "72f6f742637740a76bf2c25774b892bd421876b522fe7d47dd847ed3a73c97ab"
FUNCTION = "effective_matrix_version_id"

_SEARCH_PATH = "SET LOCAL search_path TO risk_management, public"

# Til downgrade: baseline-kroppen fra den frosne, hash-låste 0001-kopi.
_BASELINE_FILE = "0001_risk_management_schema.sql"
_BASELINE_SHA256 = "4a93a7f098f13b05fdaff179ece2436c25e763d1cb925b3b4ed234835ae68a44"


def upgrade() -> None:
    bind = op.get_bind()
    execute_script(bind, _SEARCH_PATH)
    execute_script(bind, load_frozen_sql(SQL_FILE, SQL_SHA256))
    execute_script(bind, "RESET search_path")


def downgrade() -> None:
    # Gendanner den tidligere (defekte) funktionskrop fra baseline, jf. CR'ens rollback-afsnit.
    baseline = load_frozen_sql(_BASELINE_FILE, _BASELINE_SHA256)
    bind = op.get_bind()
    execute_script(bind, _SEARCH_PATH)
    execute_script(
        bind, as_create_or_replace(extract_function(baseline, FUNCTION), "risk_management")
    )
    execute_script(bind, "RESET search_path")
