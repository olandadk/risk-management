"""Gate B: Alembic-kæden er den godkendte SQL-kontrakt.

- 0001/0002 er frosne, byte-identiske kopier af baseline (06 §2.1 ved CR-2026-12-12-fase0-closure)
  og må aldrig redigeres (06 §7.3).
- docs/02-database-schema.sql (nuværende manifest-hash) = 0001 med funktionen fra 0003
  (CR-2026-12-12-fase2-matrix-trigger). Enhver anden afvigelse kræver en ny migration.
"""

import importlib.util
import re
from pathlib import Path
from types import ModuleType

from app.infrastructure.db.migration_sql import (
    SQL_DIR,
    as_create_or_replace,
    extract_function,
    load_frozen_sql,
    sha256_hex,
)

ROOT = Path(__file__).resolve().parents[3]
DOCS = ROOT / "docs"
VERSIONS = ROOT / "backend" / "migrations" / "versions"
REVISIONS = [
    "20261212_0001_baseline_schema",
    "20261212_0002_database_roles",
    "20261212_0003_fix_matrix_component_trigger",
]
BASELINE_02_SHA256 = "4a93a7f098f13b05fdaff179ece2436c25e763d1cb925b3b4ed234835ae68a44"
FIXED_FUNCTION = "prevent_published_matrix_component_change"


def _manifest_hashes() -> dict[str, str]:
    guide = (DOCS / "06-implementation-guide.md").read_text(encoding="utf-8")
    return dict(re.findall(r"\| `([^`]+)` \|[^|]+\| `([0-9a-f]{64})` \|", guide))


def _load_revision(stem: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(stem, VERSIONS / f"{stem}.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_every_revision_pins_the_hash_of_its_frozen_sql() -> None:
    for stem in REVISIONS:
        module = _load_revision(stem)
        assert sha256_hex((SQL_DIR / module.SQL_FILE).read_bytes()) == module.SQL_SHA256, stem


def test_baseline_0001_is_unchanged_historical_baseline() -> None:
    module = _load_revision(REVISIONS[0])
    assert module.SQL_SHA256 == BASELINE_02_SHA256


def test_roles_0002_is_byte_identical_to_contract() -> None:
    module = _load_revision(REVISIONS[1])
    frozen = (SQL_DIR / module.SQL_FILE).read_bytes()
    assert frozen == (DOCS / "02b-database-roles.sql").read_bytes()
    assert sha256_hex(frozen) == _manifest_hashes()["02b-database-roles.sql"]


def test_contract_02_equals_baseline_plus_revision_0003() -> None:
    contract = (DOCS / "02-database-schema.sql").read_text(encoding="utf-8")
    assert sha256_hex(contract.encode()) == _manifest_hashes()["02-database-schema.sql"]
    baseline = (SQL_DIR / _load_revision(REVISIONS[0]).SQL_FILE).read_text(encoding="utf-8")

    fixed = extract_function(contract, FIXED_FUNCTION)
    old = extract_function(baseline, FIXED_FUNCTION)
    # Kun den ene funktion afviger mellem baseline og nuværende kontrakt.
    assert baseline.replace(old, fixed) == contract

    rev3 = _load_revision(REVISIONS[2])
    body = load_frozen_sql(rev3.SQL_FILE, rev3.SQL_SHA256)
    assert as_create_or_replace(fixed, "risk_management") in body
    assert "v_row_version" in fixed and "v_row_version" not in old


def test_revision_chain_is_linear() -> None:
    chain = [(m.revision, m.down_revision) for m in map(_load_revision, REVISIONS)]
    assert chain == [("0001", None), ("0002", "0001"), ("0003", "0002")]


def test_no_worker_queue_or_job_tables_in_schema() -> None:
    """SYNC-002: ingen job-, kø- eller outbox-tabeller."""
    schema = (DOCS / "02-database-schema.sql").read_text(encoding="utf-8").lower()
    tables = re.findall(r"create table (\w+)", schema)
    assert len(tables) == 38
    assert not [t for t in tables if re.search(r"job|queue|outbox|worker", t)]
