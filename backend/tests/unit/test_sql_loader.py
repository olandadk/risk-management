from pathlib import Path

import pytest

from app.infrastructure.db.migration_sql import (
    MigrationSqlError,
    load_frozen_sql,
    sha256_hex,
    strip_outer_transaction,
)

BODY = "CREATE FUNCTION f() RETURNS trigger LANGUAGE plpgsql AS $$\nBEGIN\n  RETURN NEW;\nEND;\n$$;"


def test_strips_only_outer_begin_and_commit() -> None:
    script = f"-- header\n\nBEGIN;\n{BODY}\nCOMMIT;\n"
    stripped = strip_outer_transaction(script)
    assert stripped == f"{BODY}\n"
    assert "BEGIN\n" in stripped  # plpgsql-BEGIN uden semikolon bevares


@pytest.mark.parametrize(
    "script",
    [
        f"{BODY}\n",  # ingen transaktion
        f"BEGIN;\nBEGIN;\n{BODY}\nCOMMIT;\n",  # to BEGIN;
        f"SELECT 1;\nBEGIN;\n{BODY}\nCOMMIT;\n",  # sætning før BEGIN;
        f"BEGIN;\n{BODY}\nCOMMIT;\nSELECT 1;\n",  # indhold efter COMMIT;
        f"COMMIT;\n{BODY}\nBEGIN;\n",  # omvendt rækkefølge
    ],
)
def test_rejects_unexpected_transaction_shape(script: str) -> None:
    with pytest.raises(MigrationSqlError):
        strip_outer_transaction(script)


def test_hash_mismatch_is_rejected(tmp_path: Path) -> None:
    (tmp_path / "x.sql").write_text(f"BEGIN;\n{BODY}\nCOMMIT;\n")
    with pytest.raises(MigrationSqlError, match="SHA-256"):
        load_frozen_sql("x.sql", "0" * 64, directory=tmp_path)


def test_matching_hash_loads(tmp_path: Path) -> None:
    data = f"BEGIN;\n{BODY}\nCOMMIT;\n".encode()
    (tmp_path / "x.sql").write_bytes(data)
    assert load_frozen_sql("x.sql", sha256_hex(data), directory=tmp_path) == f"{BODY}\n"
