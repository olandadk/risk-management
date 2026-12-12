"""F2-05: ret tvetydig variabel i prevent_published_matrix_component_change() (Løsning A).

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-12

CR-2026-12-12-fase2-matrix-trigger (godkendt af produktejer 2026-12-12). Kører den frosne kopi
`migrations/sql/0003_fix_matrix_component_trigger.sql` (CREATE OR REPLACE FUNCTION), som er
identisk med funktionen i docs/02-database-schema.sql (SHA-256 c4c5f8c3…e997). Rammer både nye
og eksisterende databaser; revision 0001 er uændret. Ejerskab, triggere og grants bevares af
CREATE OR REPLACE.
"""

from collections.abc import Sequence

from alembic import op

from app.infrastructure.db.migration_sql import (
    as_create_or_replace,
    execute_script,
    extract_function,
    load_frozen_sql,
)

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SQL_FILE = "0003_fix_matrix_component_trigger.sql"
SQL_SHA256 = "0627374889785f0333eb7b1d22f42dbc635ae1bacf722bc6415208d0c8f77850"
FUNCTION = "prevent_published_matrix_component_change"

# Funktionen bruger ukvalificerede typer/tabeller ligesom resten af 02 (F2-01).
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
