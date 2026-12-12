#!/usr/bin/env python3
"""Gate A – dokument- og kontraktintegritet (docs/06-implementation-guide.md §9).

Read-only kontrol af den godkendte kontraktbaseline:

1. De forventede kontraktdokumenter findes.
2. SHA-256 matcher kildemanifestet i 06-implementation-guide.md §2.1.
3. SHA-256 for supplerende, ikke-manifesterede dokumenter matcher scripts/contract-lock.sha256.
4. OpenAPI kan parses (inkl. afvisning af dublerede YAML-nøgler).
5. Alle operationer har et entydigt operationId.
6. Alle interne $ref-referencer kan opløses.
7. Path-template-parametre og deklarerede path-parametre stemmer overens.
8. Kontraktregisteret indeholder CP-01–CP-05 med ejer, status og blokering.

Scriptet ændrer ingen filer. Exit-kode 0 = bestået, 1 = mindst én fejl.
"""

from __future__ import annotations

import argparse
import hashlib
import re
import sys
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

MANIFEST_DOCS = (
    "01-requirements.md",
    "02-database-schema.sql",
    "02b-database-roles.sql",
    "03-architecture.md",
    "04-api-spec.yaml",
    "05-ux-spec.md",
)
REQUIRED_DOCS = MANIFEST_DOCS + ("06-implementation-guide.md", "07-consistency-review.md")
GUIDE = "06-implementation-guide.md"
OPENAPI = "04-api-spec.yaml"
REGISTER = "contract-register.md"
REQUIRED_CP = tuple(f"CP-0{i}" for i in range(1, 6))
HTTP_METHODS = {"get", "put", "post", "patch", "delete", "head", "options", "trace"}

_MANIFEST_ROW = re.compile(r"^\|\s*`([^`]+)`\s*\|[^|]*\|\s*`([0-9A-Fa-f]{64})`\s*\|\s*$")
_PATH_PARAM = re.compile(r"\{([^}]+)\}")


@dataclass
class Report:
    errors: list[str] = field(default_factory=list)
    info: list[str] = field(default_factory=list)

    def fail(self, msg: str) -> None:
        self.errors.append(msg)

    def note(self, msg: str) -> None:
        self.info.append(msg)


# --------------------------------------------------------------------------- hashes


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def parse_manifest(guide_text: str) -> dict[str, str]:
    """Læs `| \\`fil\\` | ... | \\`sha256\\` |`-rækkerne fra §2.1 i implementeringsvejledningen."""
    manifest: dict[str, str] = {}
    in_section = False
    for line in guide_text.splitlines():
        if line.startswith("### 2.1"):
            in_section = True
            continue
        if in_section and line.startswith("#"):
            break
        if in_section:
            m = _MANIFEST_ROW.match(line.strip())
            if m:
                manifest[m.group(1)] = m.group(2).lower()
    return manifest


def parse_lockfile(text: str) -> dict[str, str]:
    lock: dict[str, str] = {}
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        digest, _, name = line.partition("  ")
        if len(digest) != 64 or not name:
            raise ValueError(f"Ugyldig linje i lockfil: {raw!r}")
        lock[name.strip()] = digest.lower()
    return lock


def check_files_exist(docs: Path, report: Report) -> None:
    for name in REQUIRED_DOCS:
        if not (docs / name).is_file():
            report.fail(f"[A1] Mangler kontraktdokument: docs/{name}")


def check_manifest_hashes(docs: Path, report: Report) -> None:
    guide = docs / GUIDE
    if not guide.is_file():
        return
    manifest = parse_manifest(guide.read_text(encoding="utf-8"))
    missing = [d for d in MANIFEST_DOCS if d not in manifest]
    if missing:
        report.fail(f"[A2] Kildemanifestet i {GUIDE} §2.1 mangler: {', '.join(missing)}")
    for name, expected in sorted(manifest.items()):
        path = docs / name
        if not path.is_file():
            continue
        actual = sha256(path)
        if actual != expected:
            report.fail(f"[A2] SHA-256 drift for docs/{name}: forventet {expected}, faktisk {actual}")
        else:
            report.note(f"[A2] OK docs/{name}")


def check_lockfile(docs: Path, lockfile: Path, report: Report) -> None:
    if not lockfile.is_file():
        report.fail(f"[A2] Mangler lockfil for supplerende dokumenter: {lockfile}")
        return
    try:
        lock = parse_lockfile(lockfile.read_text(encoding="utf-8"))
    except ValueError as exc:
        report.fail(f"[A2] {exc}")
        return
    for name, expected in sorted(lock.items()):
        path = docs / name
        if not path.is_file():
            report.fail(f"[A2] Låst dokument findes ikke: docs/{name}")
            continue
        actual = sha256(path)
        if actual != expected:
            report.fail(
                f"[A2] SHA-256 drift for supplerende docs/{name}: forventet {expected}, faktisk {actual}"
            )
        else:
            report.note(f"[A2] OK docs/{name} (lockfil)")


# --------------------------------------------------------------------------- OpenAPI


class _UniqueKeyLoader(yaml.SafeLoader):
    """SafeLoader, der afviser dublerede mapping-nøgler (PyYAML overskriver dem ellers stille)."""


def _construct_unique_mapping(
    loader: _UniqueKeyLoader, node: yaml.MappingNode, deep: bool = False
) -> dict[Any, Any]:
    loader.flatten_mapping(node)
    seen: set[Any] = set()
    for key_node, _ in node.value:
        key = loader.construct_object(key_node, deep=deep)  # type: ignore[no-untyped-call]
        if key in seen:
            raise yaml.constructor.ConstructorError(
                None, None, f"dubleret nøgle {key!r}", key_node.start_mark
            )
        seen.add(key)
    return loader.construct_mapping(node, deep=deep)


_UniqueKeyLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _construct_unique_mapping)


def load_openapi(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as fh:
        return yaml.load(fh, Loader=_UniqueKeyLoader)  # SafeLoader-subklasse: ingen vilkårlige objekter


def iter_operations(spec: dict[str, Any]) -> Iterator[tuple[str, str, dict[str, Any], dict[str, Any]]]:
    for path, item in (spec.get("paths") or {}).items():
        if not isinstance(item, dict):
            continue
        for method, op in item.items():
            if method in HTTP_METHODS and isinstance(op, dict):
                yield path, method, op, item


def iter_refs(node: Any, where: str = "#") -> Iterator[tuple[str, str]]:
    if isinstance(node, dict):
        for key, value in node.items():
            if key == "$ref" and isinstance(value, str):
                yield where, value
            else:
                yield from iter_refs(value, f"{where}/{key}")
    elif isinstance(node, list):
        for idx, value in enumerate(node):
            yield from iter_refs(value, f"{where}/{idx}")


def resolve_pointer(spec: Any, ref: str) -> Any | None:
    if not ref.startswith("#/"):
        return None
    node = spec
    for raw in ref[2:].split("/"):
        token = raw.replace("~1", "/").replace("~0", "~")
        if isinstance(node, dict) and token in node:
            node = node[token]
        elif isinstance(node, list) and token.isdigit() and int(token) < len(node):
            node = node[int(token)]
        else:
            return None
    return node


def _deref(spec: Any, obj: Any) -> Any:
    seen = 0
    while isinstance(obj, dict) and "$ref" in obj and seen < 20:
        obj = resolve_pointer(spec, obj["$ref"])
        seen += 1
    return obj


def check_openapi(docs: Path, report: Report) -> dict[str, Any] | None:
    path = docs / OPENAPI
    if not path.is_file():
        return None
    try:
        spec = load_openapi(path)
    except yaml.constructor.ConstructorError as exc:
        # Dublerede nøgler er ugyldig YAML/OpenAPI og fejler Gate A, men de øvrige
        # kontroller køres stadig på den tolerante parse, så alle fund rapporteres samlet.
        report.fail(f"[A3] OpenAPI indeholder dubleret YAML-nøgle: {' '.join(str(exc).split())}")
        try:
            with path.open("r", encoding="utf-8") as fh:
                spec = yaml.safe_load(fh)
        except yaml.YAMLError as exc2:
            report.fail(f"[A3] OpenAPI kan ikke parses: {exc2}")
            return None
    except yaml.YAMLError as exc:
        report.fail(f"[A3] OpenAPI kan ikke parses: {exc}")
        return None
    if not isinstance(spec, dict) or not str(spec.get("openapi", "")).startswith("3."):
        report.fail("[A3] OpenAPI-dokumentet mangler 'openapi: 3.x'")
        return None
    report.note(f"[A3] OpenAPI {spec['openapi']} parset")

    # operationId
    seen: dict[str, str] = {}
    count = 0
    for p, method, op, _ in iter_operations(spec):
        count += 1
        op_id = op.get("operationId")
        label = f"{method.upper()} {p}"
        if not op_id:
            report.fail(f"[A4] Operation uden operationId: {label}")
            continue
        if op_id in seen:
            report.fail(f"[A4] Dubleret operationId '{op_id}': {seen[op_id]} og {label}")
        else:
            seen[op_id] = label
    report.note(f"[A4] {count} operationer, {len(seen)} entydige operationId")

    # $ref
    unresolved = 0
    for where, ref in iter_refs(spec):
        if not ref.startswith("#/"):
            report.fail(f"[A5] Ekstern $ref understøttes ikke i baseline: {ref} ({where})")
            unresolved += 1
        elif resolve_pointer(spec, ref) is None:
            report.fail(f"[A5] Uopløst $ref: {ref} ({where})")
            unresolved += 1
    if not unresolved:
        report.note("[A5] OK alle $ref kan opløses")

    # path-parametre
    mismatches = 0
    for p, method, op, item in iter_operations(spec):
        template = set(_PATH_PARAM.findall(p))
        declared: set[str] = set()
        for param in list(item.get("parameters") or []) + list(op.get("parameters") or []):
            resolved = _deref(spec, param)
            if isinstance(resolved, dict) and resolved.get("in") == "path":
                declared.add(str(resolved.get("name")))
        if template != declared:
            mismatches += 1
            report.fail(
                f"[A5] Path-parametre stemmer ikke for {method.upper()} {p}: "
                f"template={sorted(template)} deklareret={sorted(declared)}"
            )
    if not mismatches:
        report.note("[A5] OK path-parametre matcher alle path-templates")
    return spec


# --------------------------------------------------------------------------- kontraktregister

_CP_ROW = re.compile(r"^\|\s*`?(CP-\d{2})`?\s*\|(.*)\|\s*$")


def check_register(docs: Path, report: Report) -> None:
    path = docs / REGISTER
    if not path.is_file():
        report.fail(f"[A7] Mangler kontraktregister: docs/{REGISTER}")
        return
    rows: dict[str, list[str]] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        m = _CP_ROW.match(line.strip())
        if m:
            rows[m.group(1)] = [c.strip() for c in m.group(2).split("|")]
    for cp in REQUIRED_CP:
        cells = rows.get(cp)
        if cells is None:
            report.fail(f"[A7] Kontraktregisteret mangler {cp}")
            continue
        # Kolonner: Titel | Status | Ejer | Blokerer | Frist | ...
        if len(cells) < 5 or not all(cells[i] for i in range(1, 5)):
            report.fail(f"[A7] {cp} mangler status, ejer, blokering eller frist i registeret")
    if all(cp in rows for cp in REQUIRED_CP):
        report.note(f"[A7] OK registeret indeholder {', '.join(REQUIRED_CP)}")


# --------------------------------------------------------------------------- main


def run(docs: Path, lockfile: Path) -> Report:
    report = Report()
    check_files_exist(docs, report)
    check_manifest_hashes(docs, report)
    check_lockfile(docs, lockfile, report)
    check_openapi(docs, report)
    check_register(docs, report)
    return report


def main(argv: list[str] | None = None) -> int:
    root = Path(__file__).resolve().parent.parent
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--docs", type=Path, default=root / "docs")
    parser.add_argument("--lockfile", type=Path, default=root / "scripts" / "contract-lock.sha256")
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args(argv)

    report = run(args.docs, args.lockfile)
    if args.verbose or not report.errors:
        for msg in report.info:
            print(msg)
    for msg in report.errors:
        print(f"FEJL {msg}", file=sys.stderr)
    status = "BESTÅET" if not report.errors else f"FEJLET ({len(report.errors)} fejl)"
    print(f"Gate A kontraktintegritet: {status}")
    return 0 if not report.errors else 1


if __name__ == "__main__":
    sys.exit(main())
