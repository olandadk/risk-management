"""Gate B: Alembic-kæden er den godkendte SQL-kontrakt.

- 0001/0002 er frosne, byte-identiske kopier af baseline (06 §2.1 ved CR-2026-12-12-fase0-closure)
  og må aldrig redigeres (06 §7.3).
- docs/02-database-schema.sql (nuværende manifest-hash) = 0001 med funktionen fra 0003
  (CR-2026-12-12-fase2-matrix-trigger) og identitetsblokken fra 0004
  (CR-2026-12-12-fase3-identity), effective_matrix_version_id fra 0005
  (CR-2026-12-12-fase5-catalogs-matrix, F5-13) og v_effective_matrix_versions fra 0006
  (CR-2026-12-12-fase6-risks, F6-10) samt assign_risk_business_id fra 0007
  (CR-2026-12-13-fase12-security-release, F12-11). Enhver anden afvigelse kræver en ny migration.
- docs/02b-database-roles.sql = 0002 med grantblokken fra 0004 indsat før COMMIT.
"""

import importlib.util
import re
from pathlib import Path
from types import ModuleType

from app.infrastructure.db.migration_sql import (
    SQL_DIR,
    as_create_or_replace,
    as_create_or_replace_view,
    extract_function,
    extract_view,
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
    "20261212_0004_identity_profile_resolution",
    "20261212_0005_fix_effective_matrix_version",
    "20261213_0006_fix_effective_matrix_view",
    "20261213_0007_fix_risk_business_id",
]
BASELINE_02_SHA256 = "4a93a7f098f13b05fdaff179ece2436c25e763d1cb925b3b4ed234835ae68a44"
FIXED_FUNCTION = "prevent_published_matrix_component_change"
EFFECTIVE_FUNCTION = "effective_matrix_version_id"
EFFECTIVE_VIEW = "v_effective_matrix_versions"
BUSINESS_ID_FUNCTION = "assign_risk_business_id"
IDENTITY_START = "CREATE FUNCTION resolve_identity_tenants("
OLD_IDENTITY_END = "REVOKE ALL ON FUNCTION resolve_identity_tenants(uuid,uuid) FROM PUBLIC;\n"
NEW_IDENTITY_END = (
    "REVOKE ALL ON FUNCTION update_identity_preferred_language(uuid,uuid,preferred_language) "
    "FROM PUBLIC;\n"
)
GRANT_START = "-- CR-2026-12-12-fase3-identity (F3-02)"


def _block(text: str, start: str, end: str) -> str:
    begin = text.index(start)
    return text[begin : text.index(end, begin) + len(end)]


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


def test_roles_contract_is_0002_plus_revision_0004_grants() -> None:
    frozen = (SQL_DIR / _load_revision(REVISIONS[1]).SQL_FILE).read_text(encoding="utf-8")
    contract_bytes = (DOCS / "02b-database-roles.sql").read_bytes()
    assert sha256_hex(contract_bytes) == _manifest_hashes()["02b-database-roles.sql"]
    contract = contract_bytes.decode("utf-8")

    grants = contract[contract.index(GRANT_START) : contract.rindex("\nCOMMIT;")]
    assert frozen.replace("\nCOMMIT;", "\n" + grants + "\nCOMMIT;") == contract
    rev4 = _load_revision(REVISIONS[3])
    assert grants.rstrip("\n") in load_frozen_sql(rev4.SQL_FILE, rev4.SQL_SHA256)


def test_contract_02_equals_baseline_plus_revisions_0003_to_0007() -> None:
    contract = (DOCS / "02-database-schema.sql").read_text(encoding="utf-8")
    assert sha256_hex(contract.encode()) == _manifest_hashes()["02-database-schema.sql"]
    baseline = (SQL_DIR / _load_revision(REVISIONS[0]).SQL_FILE).read_text(encoding="utf-8")

    fixed = extract_function(contract, FIXED_FUNCTION)
    old = extract_function(baseline, FIXED_FUNCTION)
    new_identity = _block(contract, IDENTITY_START, NEW_IDENTITY_END)
    old_identity = _block(baseline, IDENTITY_START, OLD_IDENTITY_END)
    effective = extract_function(contract, EFFECTIVE_FUNCTION)
    old_effective = extract_function(baseline, EFFECTIVE_FUNCTION)
    view = extract_view(contract, EFFECTIVE_VIEW)
    old_view = extract_view(baseline, EFFECTIVE_VIEW)
    business_id = extract_function(contract, BUSINESS_ID_FUNCTION)
    old_business_id = extract_function(baseline, BUSINESS_ID_FUNCTION)
    # Kun matrixfunktionen (0003), identitetsblokken (0004), effektiv matrix (0005), viewet
    # over effektiv matrix (0006) og Risk ID-funktionen (0007) afviger.
    assert (
        baseline.replace(old, fixed)
        .replace(old_identity, new_identity)
        .replace(old_effective, effective)
        .replace(old_view, view)
        .replace(old_business_id, business_id)
        == contract
    )

    rev7 = _load_revision(REVISIONS[6])
    body7 = load_frozen_sql(rev7.SQL_FILE, rev7.SQL_SHA256)
    assert as_create_or_replace(business_id, "risk_management") in body7
    assert "GREATEST(3, length(allocated::text))" in business_id
    assert "lpad(allocated::text, 3, '0')" in old_business_id

    rev6 = _load_revision(REVISIONS[5])
    body6 = load_frozen_sql(rev6.SQL_FILE, rev6.SQL_SHA256)
    assert as_create_or_replace_view(view, "risk_management") in body6
    assert f"ALTER VIEW risk_management.{EFFECTIVE_VIEW} SET (security_invoker = true);" in body6
    assert "(mc.unit_id IS NOT NULL) DESC" in view
    assert "(mc.unit_id IS NOT NULL) AS is_local" in view
    assert "(mc.unit_id = u.id) DESC" in old_view

    rev5 = _load_revision(REVISIONS[4])
    body5 = load_frozen_sql(rev5.SQL_FILE, rev5.SQL_SHA256)
    assert as_create_or_replace(effective, "risk_management") in body5
    assert "(mc.unit_id IS NOT NULL) DESC" in effective
    assert "(mc.unit_id = p_unit) DESC" in old_effective

    rev3 = _load_revision(REVISIONS[2])
    body = load_frozen_sql(rev3.SQL_FILE, rev3.SQL_SHA256)
    assert as_create_or_replace(fixed, "risk_management") in body
    assert "v_row_version" in fixed and "v_row_version" not in old

    rev4 = _load_revision(REVISIONS[3])
    body4 = load_frozen_sql(rev4.SQL_FILE, rev4.SQL_SHA256)
    assert new_identity in body4
    assert "DROP FUNCTION risk_management.resolve_identity_tenants(uuid, uuid);" in body4
    resolver = extract_function(contract, "resolve_identity_tenants")
    assert "u.display_name, u.email, u.preferred_language" in resolver
    assert "SECURITY DEFINER" in extract_function(contract, "update_identity_preferred_language")


def test_revision_chain_is_linear() -> None:
    chain = [(m.revision, m.down_revision) for m in map(_load_revision, REVISIONS)]
    assert chain == [
        ("0001", None),
        ("0002", "0001"),
        ("0003", "0002"),
        ("0004", "0003"),
        ("0005", "0004"),
        ("0006", "0005"),
        ("0007", "0006"),
    ]


def test_no_worker_queue_or_job_tables_in_schema() -> None:
    """SYNC-002: ingen job-, kø- eller outbox-tabeller."""
    schema = (DOCS / "02-database-schema.sql").read_text(encoding="utf-8").lower()
    tables = re.findall(r"create table (\w+)", schema)
    assert len(tables) == 38
    assert not [t for t in tables if re.search(r"job|queue|outbox|worker", t)]
