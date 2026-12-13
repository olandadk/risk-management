"""Indlæsning af frosne SQL-kontraktkopier til Alembic-revisioner.

Kopierne i `backend/migrations/sql/` er byte-identiske med de hashlåste kontraktfiler
(`docs/02-database-schema.sql`, `docs/02b-database-roles.sql`) på det tidspunkt, hvor
revisionen blev skrevet. En anvendt migration må aldrig ændres (06 §7.3); derfor
verificeres hver kopi mod en SHA-256, som revisionen selv fastlåser.

Filernes yderste `BEGIN;`/`COMMIT;` fjernes, så Alembics egen transaktion gør hele
upgrade atomisk. Intet andet i scriptet ændres.
"""

import hashlib
from pathlib import Path

from sqlalchemy import Connection

SQL_DIR = Path(__file__).resolve().parents[3] / "migrations" / "sql"

_BEGIN = "BEGIN;"
_COMMIT = "COMMIT;"


class MigrationSqlError(RuntimeError):
    """Den frosne SQL-kopi afviger fra det forventede indhold."""


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def strip_outer_transaction(script: str) -> str:
    """Fjern præcis én yderste `BEGIN;`-linje og én afsluttende `COMMIT;`-linje.

    Kun hele linjer tæller. `BEGIN` i plpgsql-kroppe (uden semikolon) berøres ikke.
    """
    lines = script.splitlines()
    begin_idx = [i for i, line in enumerate(lines) if line.strip() == _BEGIN]
    commit_idx = [i for i, line in enumerate(lines) if line.strip() == _COMMIT]
    if len(begin_idx) != 1 or len(commit_idx) != 1:
        raise MigrationSqlError("Scriptet skal have præcis én BEGIN;- og én COMMIT;-linje")
    begin, commit = begin_idx[0], commit_idx[0]
    if begin > commit:
        raise MigrationSqlError("BEGIN; skal komme før COMMIT;")
    if any(line.strip() and not line.lstrip().startswith("--") for line in lines[:begin]):
        raise MigrationSqlError("Der må kun være kommentarer før BEGIN;")
    if any(line.strip() for line in lines[commit + 1 :]):
        raise MigrationSqlError("Der må ikke være indhold efter COMMIT;")
    return "\n".join(lines[begin + 1 : commit]) + "\n"


def load_frozen_sql(filename: str, expected_sha256: str, directory: Path = SQL_DIR) -> str:
    """Læs en frosset kopi, verificér hash og returnér kroppen uden yderste transaktion."""
    data = (directory / filename).read_bytes()
    actual = sha256_hex(data)
    if actual != expected_sha256:
        raise MigrationSqlError(
            f"{filename}: SHA-256 {actual} matcher ikke den låste værdi {expected_sha256}"
        )
    return strip_outer_transaction(data.decode("utf-8"))


def execute_script(connection: Connection, script: str) -> None:
    """Kør et SQL-script med flere sætninger på Alembic-forbindelsen.

    Kører direkte på DBAPI-cursoren *uden* parametre, så `%` i fx `RAISE EXCEPTION '… %'`
    ikke tolkes som placeholder. Forbindelsens igangværende transaktion genbruges.
    """
    cursor = connection.connection.cursor()
    try:
        cursor.execute(script)
    finally:
        cursor.close()


def extract_function(script: str, name: str) -> str:
    """Returnér `CREATE FUNCTION <name>(…) … $$;`-blokken for én funktion i et SQL-script.

    Bruges til at verificere, at en `CREATE OR REPLACE`-migration er identisk med funktionen i
    SQL-kontrakten, og til at gendanne en tidligere funktionskrop ved downgrade.
    """
    lines = script.splitlines()
    starts = [i for i, line in enumerate(lines) if line.startswith(f"CREATE FUNCTION {name}(")]
    if len(starts) != 1:
        raise MigrationSqlError(f"Fandt {len(starts)} definitioner af {name}")
    for end in range(starts[0] + 1, len(lines)):
        if lines[end].strip() == "$$;":
            return "\n".join(lines[starts[0] : end + 1]) + "\n"
    raise MigrationSqlError(f"{name}: afsluttende $$; mangler")


def as_create_or_replace(function_sql: str, schema: str) -> str:
    """`CREATE FUNCTION f(` → `CREATE OR REPLACE FUNCTION <schema>.f(`."""
    if not function_sql.startswith("CREATE FUNCTION "):
        raise MigrationSqlError("Forventede CREATE FUNCTION")
    return f"CREATE OR REPLACE FUNCTION {schema}." + function_sql[len("CREATE FUNCTION ") :]


def extract_view(script: str, name: str) -> str:
    """Returnér `CREATE VIEW <name> AS … ;`-blokken (til og med første linje, der ender på `;`)."""
    lines = script.splitlines()
    starts = [i for i, line in enumerate(lines) if line == f"CREATE VIEW {name} AS"]
    if len(starts) != 1:
        raise MigrationSqlError(f"Fandt {len(starts)} definitioner af view {name}")
    for end in range(starts[0] + 1, len(lines)):
        if lines[end].rstrip().endswith(";"):
            return "\n".join(lines[starts[0] : end + 1]) + "\n"
    raise MigrationSqlError(f"{name}: afsluttende ; mangler")


def as_create_or_replace_view(view_sql: str, schema: str) -> str:
    """`CREATE VIEW v AS` → `CREATE OR REPLACE VIEW <schema>.v AS`."""
    if not view_sql.startswith("CREATE VIEW "):
        raise MigrationSqlError("Forventede CREATE VIEW")
    return f"CREATE OR REPLACE VIEW {schema}." + view_sql[len("CREATE VIEW ") :]
