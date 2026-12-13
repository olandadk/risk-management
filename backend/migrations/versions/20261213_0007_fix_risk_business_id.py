"""F12-11: Risk ID afkortes ikke ved enhedens risiko nr. 1000+.

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-13

CR-2026-12-13-fase12-security-release (godkendt af produktejer 2026-12-13). Baseline-
funktionen `assign_risk_business_id()` brugte `lpad(allocated::text, 3, '0')`. PostgreSQL's
`lpad` afkorter længere strenge, så enhedens risiko nr. 1000 fik `<kode>-100` og INSERT
fejlede på `uq_risk_business_id` (RSK-020/RSK-022/RSK-024). Den nye krop bruger
`lpad(…, GREATEST(3, length(…)), '0')`: 001–999 er uændrede, og 1000+ bevares uafkortet.
Kører den frosne kopi `migrations/sql/0007_fix_risk_business_id.sql` (CREATE OR REPLACE
FUNCTION), som er identisk med funktionen i docs/02-database-schema.sql. Eksisterende Risk
ID'er ændres ikke (RSK-022). 0001–0006 er uændrede.
"""

from collections.abc import Sequence

from alembic import op

from app.infrastructure.db.migration_sql import (
    as_create_or_replace,
    execute_script,
    extract_function,
    load_frozen_sql,
)

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SQL_FILE = "0007_fix_risk_business_id.sql"
SQL_SHA256 = "c83fd30f8279c1472bb5f925ed92e4aab528f4ef6190ee1581ef81cc61a24873"
FUNCTION = "assign_risk_business_id"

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
    # Gendanner baseline-kroppen (3 cifre, afkorter fra nr. 1000), jf. CR'ens rollback-afsnit.
    # Allerede tildelte 4-cifrede Risk ID'er bevares (RSK-022: genbruges aldrig).
    baseline = load_frozen_sql(_BASELINE_FILE, _BASELINE_SHA256)
    bind = op.get_bind()
    execute_script(bind, _SEARCH_PATH)
    execute_script(
        bind, as_create_or_replace(extract_function(baseline, FUNCTION), "risk_management")
    )
    execute_script(bind, "RESET search_path")
