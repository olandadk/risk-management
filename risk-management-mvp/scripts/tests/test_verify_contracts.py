"""Negative og positive tests for scripts/verify-contracts.py (Gate A)."""

from __future__ import annotations

import hashlib
import importlib.util
import sys
import textwrap
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parents[2]
DOCS = ROOT / "docs"
LOCK = ROOT / "scripts" / "contract-lock.sha256"


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "verify_contracts", ROOT / "scripts" / "verify-contracts.py"
    )
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


vc = _load()

MINI_SPEC = textwrap.dedent(
    """\
    openapi: 3.0.3
    info: {title: t, version: '1'}
    paths:
      /risks/{riskId}:
        get:
          operationId: getRisk
          parameters:
          - $ref: '#/components/parameters/RiskId'
          responses:
            '200':
              description: ok
              content:
                application/json:
                  schema: {$ref: '#/components/schemas/Risk'}
    components:
      parameters:
        RiskId: {name: riskId, in: path, required: true, schema: {type: string}}
      schemas:
        Risk: {type: object}
    """
)

REGISTER = (
    textwrap.dedent(
        """\
    | ID | Titel | Status | Ejer | Blokerer | Frist | Note |
    |---|---|---|---|---|---|---|
    """
    )
    + "".join(f"| `CP-0{i}` | t | ÅBEN | PO | Intet | 2027-01-01 | n |\n" for i in range(1, 6))
)


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


@pytest.fixture()
def synthetic(tmp_path: Path) -> tuple[Path, Path]:
    """Lille, selvkonsistent docs-mappe, så hver test kan manipulere én ting."""
    docs = tmp_path / "docs"
    docs.mkdir()
    contents = {name: f"content of {name}\n" for name in vc.MANIFEST_DOCS}
    contents["04-api-spec.yaml"] = MINI_SPEC
    for name, text in contents.items():
        (docs / name).write_text(text, encoding="utf-8")
    rows = "".join(f"| `{n}` | x | `{_sha(t)}` |\n" for n, t in contents.items())
    (docs / "06-implementation-guide.md").write_text(
        f"## 2\n\n### 2.1 Kildemanifest\n\n| Fil | Ans | Hash |\n|---|---|---|\n{rows}\n### 2.2 Næste\n",
        encoding="utf-8",
    )
    (docs / "07-consistency-review.md").write_text("review\n", encoding="utf-8")
    (docs / "contract-register.md").write_text(REGISTER, encoding="utf-8")
    lock = tmp_path / "lock.sha256"
    lock.write_text(f"# c\n{_sha('review' + chr(10))}  07-consistency-review.md\n", encoding="utf-8")
    return docs, lock


def test_synthetic_baseline_passes(synthetic: tuple[Path, Path]) -> None:
    report = vc.run(*synthetic)
    assert report.errors == []


def test_hash_drift_in_manifest_doc_fails(synthetic: tuple[Path, Path]) -> None:
    docs, lock = synthetic
    with (docs / "01-requirements.md").open("a", encoding="utf-8") as fh:
        fh.write("tamper\n")
    errors = vc.run(docs, lock).errors
    assert any("SHA-256 drift for docs/01-requirements.md" in e for e in errors)


def test_hash_drift_in_locked_supplementary_doc_fails(synthetic: tuple[Path, Path]) -> None:
    docs, lock = synthetic
    (docs / "07-consistency-review.md").write_text("READY\n", encoding="utf-8")
    errors = vc.run(docs, lock).errors
    assert any("supplerende docs/07-consistency-review.md" in e for e in errors)


def test_hash_drift_in_roles_manifest_doc_fails(synthetic: tuple[Path, Path]) -> None:
    docs, lock = synthetic
    (docs / "02b-database-roles.sql").write_text("GRANT ALL TO PUBLIC;\n", encoding="utf-8")
    errors = vc.run(docs, lock).errors
    assert any("SHA-256 drift for docs/02b-database-roles.sql" in e for e in errors)


def test_missing_document_fails(synthetic: tuple[Path, Path]) -> None:
    docs, lock = synthetic
    (docs / "05-ux-spec.md").unlink()
    assert any("Mangler kontraktdokument: docs/05-ux-spec.md" in e for e in vc.run(docs, lock).errors)


def test_manifest_entry_removed_from_guide_fails(synthetic: tuple[Path, Path]) -> None:
    docs, lock = synthetic
    guide = docs / "06-implementation-guide.md"
    guide.write_text(
        "\n".join(l for l in guide.read_text().splitlines() if "03-architecture.md" not in l),
        encoding="utf-8",
    )
    assert any("manifestet" in e and "03-architecture.md" in e for e in vc.run(docs, lock).errors)


def _rewrite_spec(docs: Path, new_spec: str) -> None:
    """Skriv ny spec og opdatér manifesthash, så kun spec-kontrollen testes."""
    old_hash = vc.sha256(docs / "04-api-spec.yaml")
    (docs / "04-api-spec.yaml").write_text(new_spec, encoding="utf-8")
    guide = docs / "06-implementation-guide.md"
    guide.write_text(guide.read_text().replace(old_hash, _sha(new_spec)), encoding="utf-8")


def test_duplicate_operation_id_fails(synthetic: tuple[Path, Path]) -> None:
    docs, lock = synthetic
    spec = MINI_SPEC.replace(
        "components:",
        "  /risks:\n    get:\n      operationId: getRisk\n      responses: {'200': {description: ok}}\ncomponents:",
    )
    _rewrite_spec(docs, spec)
    assert any("Dubleret operationId 'getRisk'" in e for e in vc.run(docs, lock).errors)


def test_missing_operation_id_fails(synthetic: tuple[Path, Path]) -> None:
    docs, lock = synthetic
    _rewrite_spec(docs, MINI_SPEC.replace("      operationId: getRisk\n", ""))
    assert any("uden operationId" in e for e in vc.run(docs, lock).errors)


def test_unresolved_ref_fails(synthetic: tuple[Path, Path]) -> None:
    docs, lock = synthetic
    _rewrite_spec(docs, MINI_SPEC.replace("schemas/Risk'}", "schemas/Ghost'}"))
    assert any("Uopløst $ref: #/components/schemas/Ghost" in e for e in vc.run(docs, lock).errors)


def test_duplicate_yaml_key_fails(synthetic: tuple[Path, Path]) -> None:
    docs, lock = synthetic
    _rewrite_spec(
        docs, MINI_SPEC.replace("Risk: {type: object}", "Risk: {type: object}\n    Risk: {type: object}")
    )
    errors = vc.run(docs, lock).errors
    assert any("dubleret YAML-nøgle" in e and "'Risk'" in e for e in errors)


def test_path_parameter_mismatch_fails(synthetic: tuple[Path, Path]) -> None:
    docs, lock = synthetic
    _rewrite_spec(docs, MINI_SPEC.replace("/risks/{riskId}:", "/risks/{riskUuid}:"))
    assert any("Path-parametre stemmer ikke" in e for e in vc.run(docs, lock).errors)


def test_register_missing_cp_fails(synthetic: tuple[Path, Path]) -> None:
    docs, lock = synthetic
    reg = docs / "contract-register.md"
    reg.write_text("\n".join(l for l in reg.read_text().splitlines() if "CP-04" not in l), encoding="utf-8")
    assert any("mangler CP-04" in e for e in vc.run(docs, lock).errors)


def test_register_cp_without_owner_fails(synthetic: tuple[Path, Path]) -> None:
    docs, lock = synthetic
    reg = docs / "contract-register.md"
    reg.write_text(
        reg.read_text().replace("| `CP-02` | t | ÅBEN | PO |", "| `CP-02` | t | ÅBEN |  |"), encoding="utf-8"
    )
    assert any("CP-02 mangler status, ejer" in e for e in vc.run(docs, lock).errors)


def test_real_baseline_hashes_match_manifest() -> None:
    """Den rigtige baseline: alle manifest- og låste hashes stemmer."""
    report = vc.run(DOCS, LOCK)
    assert not [e for e in report.errors if e.startswith(("[A1]", "[A2]"))]


def test_real_baseline_passes_gate_a() -> None:
    """Efter CR-2026-12-12-fase0-closure skal hele baseline bestå Gate A uden fejl."""
    report = vc.run(DOCS, LOCK)
    assert report.errors == [], report.errors


def test_real_baseline_is_read_only() -> None:
    before = {p.name: vc.sha256(p) for p in DOCS.iterdir() if p.is_file()}
    vc.run(DOCS, LOCK)
    after = {p.name: vc.sha256(p) for p in DOCS.iterdir() if p.is_file()}
    assert before == after
