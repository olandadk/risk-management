# Implementeringsplan – Fase 0: Kontraktfrysning og afklaringer

**Dato:** 2026-12-12
**Fase:** 0 (jf. `docs/06-implementation-guide.md` §6 »Fase 0«)
**Status:** Plan – skrevet før kodeændringer (jf. §7.2 og §8, sidste afsnit)
**Godkendte ADR/CR ved start:** Ingen i `docs/adr/` eller `docs/change-requests/`. Indlejrede revisioner »CR-2026-12-03« og »Kontraktremediering 2026-12-03« findes kun som afsnit i 06/07 og ikke som formelle CR-filer.

---

## 1. Sporbarhed

| Type | Berørte ID'er | Bemærkning |
|---|---|---|
| Krav-ID'er (`01-requirements.md`) | Ingen funktionelle krav implementeres. Kun optælling/kontrol af ID-baseline (§2.2: 183 ID'er). | Fase 0 leverer kontrolværktøj, ikke forretningsadfærd. |
| UX-ID'er (`05-ux-spec.md`) | Ingen implementeres. Kun optælling: `UX-001`–`UX-024`, `UX-A01`–`UX-A40`. | |
| OpenAPI `operationId` | Ingen implementeres. Alle operationer kontrolleres for entydighed og tilstedeværelse. | §14 angiver 72 operationer; skal kontrolleres. |
| Kontraktpunkter | `CP-01`, `CP-02`, `CP-03`, `CP-04`, `CP-05` (§4) | Registreres med ejer, status og blokering. |
| Kvalitetsport | Gate A (§9) | Fasens primære port. |

## 2. Berørte tabeller, constraints, triggers og migrationer

Ingen. Fase 0 opretter ingen migrationer, ORM-modeller eller SQL-objekter. `02-database-schema.sql` og `02b-database-roles.sql` læses kun (hash og krydsreferencer for `row_version` ifm. CP-03).

## 3. Filer, der forventes oprettet

| Fil | Formål |
|---|---|
| `docs/change-requests/plan-Fase 0.md` | Denne plan. |
| `docs/contract-register.md` | Kontraktregister med `CP-01`–`CP-05` samt nye observationer fra Fase 0 (ejer, status, blokering, frist). |
| `docs/adr/ADR-0001-optimistic-concurrency.md` | **Forslag** til løsning af `CP-03` (afledt udelukkende af eksisterende kontrakter). Status: *Foreslået – afventer produktejer*. |
| `scripts/verify-contracts.py` | Automatisk Gate A-kontrol: filer findes, SHA-256 mod manifest i 06 §2.1, låste supplerende filer, OpenAPI parse (inkl. dublerede YAML-nøgler), entydige `operationId`, `$ref`-opløsning, path-parametre, kontraktregister CP-01–CP-05. |
| `scripts/contract-lock.sha256` | Observeret SHA-256 for dokumenter, som ikke står i manifestet (06, 02b, 07), så drift også her opdages. |
| `scripts/verify-contracts.sh` | Wrapper: kører Python-kontrollen og `npx @redocly/cli lint` (lokalt eller via Docker, når Node mangler). |
| `scripts/requirements-contracts.txt` | Pinned afhængighed (PyYAML) til kontrolscriptet. |
| `scripts/tests/test_verify_contracts.py` | Pytest-negativtests: manipuleret hash, dubleret `operationId`, uopløst `$ref`, manglende CP, dublerede YAML-nøgler, manglende path-parameter. |

**Ingen ændring** af de seks hashbeskyttede dokumenter, `02b-database-roles.sql`, `07-consistency-review.md` eller `CLAUDE.md`.
Ingen kode i `backend/`, `frontend/` eller `infra/` (Fase 1+).

## 4. Transaktions- og autorisationsgrænser

Ikke relevant: ingen runtime-kode. Kontrolscriptet læser kun filer (read-only) og har ingen netværks- eller databaseadgang.

## 5. Planlagte tests og kontroller

1. `python scripts/verify-contracts.py` – skal bestå på den aktuelle baseline.
2. `pytest scripts/tests` – negative tests beviser, at kontrollen fejler ved drift.
3. `npx @redocly/cli lint docs/04-api-spec.yaml` (CLAUDE.md §5).
4. CLAUDE.md-kommandoer for Alembic, backend og frontend er **ikke anvendelige** i Fase 0 (ingen `backend/`/`frontend/`-kode endnu) og rapporteres som ikke kørt med begrundelse.

## 6. Kendte konflikter og TODO-CONTRACT ved planlægning

Foreløbige fund (detaljeres i kontraktregisteret):

- `CP-04` er ikke defineret i 06 §4 (tabellen springer fra CP-03 til CP-05), men §6 Fase 0, §9 Gate A og §14 kræver status for `CP-01`–`CP-05`.
- `CP-02` kræver ejer og beslutningsfrist – kan kun fastsættes af produktejer.
- `CP-03` kræver *godkendt* løsning før muterende endpoints – kun et forslag kan leveres i Fase 0.
- Antal `operationId` og krav-ID'er afviger fra tallene i 06 §2.2/§14 (skal forklares af CR).
- `02b-database-roles.sql` er autoritativ ifølge `CLAUDE.md`, men står ikke i kildemanifestet; en afvigende kopi ligger i repo-roden.
- `07-consistency-review.md` konkluderer »NOT READY FOR IMPLEMENTATION«.

Ingen af disse løses i kode. De registreres som `TODO-CONTRACT` med ejer = produktejer.

---

## 7. Afslutningsrapport (06 §7.4) – 2026-12-12

### 7.1 Ændrede/oprettede filer
- `docs/change-requests/plan-Fase 0.md` (denne fil)
- `docs/contract-register.md`
- `docs/adr/ADR-0001-optimistic-concurrency.md`
- `scripts/verify-contracts.py`, `scripts/verify-contracts.sh`, `scripts/contract-lock.sha256`, `scripts/requirements-contracts.txt`
- `scripts/tests/test_verify_contracts.py`

### 7.2 Migrations- og kontraktændringer
Ingen. Ingen SQL, OpenAPI, krav, arkitektur eller UX ændret.

### 7.3 Testresultater
| Kontrol | Resultat |
|---|---|
| `scripts/verify-contracts.py` | **FEJLET (1 fejl):** `F0-01` dubleret `CatalogUpdate`. Alle øvrige delkontroller bestået: 8/8 hashes, 78/78 entydige `operationId`, alle `$ref` opløst, path-parametre matcher, CP-01–CP-05 registreret. |
| `pytest scripts/tests` | 15 bestået (Python 3.9.6 lokalt). |
| `ruff` / `black --check` / `mypy --strict` (target py312) på `scripts/` | Bestået. |
| `openapi-spec-validator` (OpenAPI 3.0-skema) | OK (tolerant parser; skjuler F0-01). |
| `npx @redocly/cli lint` | **Ikke kørt:** Node/npx findes ikke på maskinen, og Docker-containere starter ikke (hænger). |
| Python 3.12-kørsel | **Ikke kørt:** kun Python 3.9 lokalt; Docker utilgængelig. |
| Alembic, backend- og frontend-kommandoer (CLAUDE.md §5) | Ikke relevante i Fase 0 (ingen `backend/`/`frontend/`-kode). |

### 7.4 Afvigelser fra planen
- Tilføjet kontrol af dublerede YAML-nøgler (fandt `F0-01`).
- Redocly-lint og Python 3.12-kørsel kunne ikke gennemføres (miljø).

### 7.5 Åbne TODO-CONTRACT
`CP-04`, `F0-01`, `F0-02`, `F0-03`, `F0-04`, `F0-05`; desuden ÅBEN: `CP-02` (ejer/frist), `CP-03` (ADR-0001 afventer godkendelse), `F0-06`, `F0-07`. Se `docs/contract-register.md`.

### 7.6 Hashbeskyttede dokumenter
De fem manifestdokumenter matcher SHA-256 i 06 §2.1; 06, 02b og 07 matcher `scripts/contract-lock.sha256`. Ingen er ændret.

### 7.7 Rollback/recovery
Fasen tilføjer kun nye filer. Rollback: slet filerne i 7.1 (`git clean` af `scripts/`, `docs/adr/ADR-0001-*`, `docs/contract-register.md`, `docs/change-requests/plan-Fase 0.md`). Ingen database- eller runtimetilstand påvirket.

### 7.8 Exit-kriterier
**Ikke opfyldt.** Fase 0 kan først godkendes, når produktejer har (1) besluttet `CP-04`, (2) godkendt eller afvist ADR-0001 inkl. `F0-04`, (3) sat ejer og frist for `CP-02`, (4) godkendt en CR for `F0-01` (og forklaret `F0-02`/`F0-03`), og Redocly-lint er kørt.

---

## 8. Opdateret afslutningsrapport – efter `CR-2026-12-12-fase0-closure` (2026-12-12)

### 8.1 Ændrede filer
- Ændret: `docs/04-api-spec.yaml`, `docs/06-implementation-guide.md`, `docs/07-consistency-review.md`, `CLAUDE.md`, `docs/adr/ADR-0001-optimistic-concurrency.md`, `docs/contract-register.md`, `scripts/verify-contracts.py`, `scripts/verify-contracts.sh`, `scripts/contract-lock.sha256`, `scripts/tests/test_verify_contracts.py`, denne fil.
- Oprettet: `docs/change-requests/CR-2026-12-12-fase0-closure.md`.
- Slettet: `./02b-database-roles.sql` (rodkopi).

### 8.2 Kontraktændringer
Se CR'en. 04: dubleret `CatalogUpdate` fjernet; `412` på to draft-operationer. 06: manifest (inkl. 02b) og hashes, kontroltal 189/78, CP-04 udgået, CP-02 ejer/frist. Ingen SQL- eller migrationsændring.

### 8.3 Testresultater
| Kontrol | Resultat |
|---|---|
| `scripts/verify-contracts.py` | **BESTÅET**: 6/6 manifesthashes, 2/2 låste, 78/78 entydige `operationId`, `$ref`, path-parametre, CP-01–CP-05 |
| `pytest scripts/tests` | 16 bestået |
| ruff / black / mypy `--strict` | Bestået |
| `openapi-spec-validator` | OK |
| `redocly/cli` 2.91.0 lint (Docker) | **FEJLET: 20 fejl** (`nullable-type-sibling`) og 25 advarsler → `F0-08` |
| Python 3.12, Alembic, backend/frontend | Ikke kørt (Python 3.12 findes ikke lokalt; ingen backend-/frontend-kode i Fase 0) |

### 8.4 Afvigelser
- `CP-03`/ADR-0001 er markeret godkendt ud fra »lukning af alle åbne Fase 0-punkter«.
- 07 er sat til READY FOR IMPLEMENTATION efter beslutning, men runtime-stopkriterierne er **ikke udført**; de er flyttet til de faser, hvor de hører hjemme.

### 8.5 Åbne TODO-CONTRACT
`F0-08` (Redocly-lint). `CP-02` er åben med ejer og frist (før Fase 12).

### 8.6 Hashbeskyttede dokumenter
Ændret udelukkende ved godkendt CR; manifest og lockfil er genberegnet og verificeret.

### 8.7 Rollback
`git checkout -- .` på de ændrede filer, gendan `02b-database-roles.sql` fra commit `639fe98`, og slet de nye filer.

### 8.8 Exit-kriterier
**Delvist opfyldt.** Alle punkter i CR'en er gennemført, og Gate A består bortset fra Redocly-lint. Fase 0 er først fuldt afsluttet, når produktejer har besluttet `F0-08`.

---

## 9. Afslutningsrapport – tillæg F0-08 og ADR-0001 (2026-12-12)

### 9.1 Ændringer
- `docs/04-api-spec.yaml`: `type: object` tilføjet ved 19 af 20 `allOf` + `nullable: true`-felter (liste i CR-tillægget).
- `docs/06-implementation-guide.md` §2.1: ny hash for 04 (`151b0dbd…cb440`). `scripts/contract-lock.sha256`: ny hash for 06.
- `docs/change-requests/CR-2026-12-12-fase0-closure.md`: tillæg F0-08; ADR-0001 eksplicit godkendt.
- `docs/contract-register.md`: F0-08 → DELVIST LØST; F0-08b registreret.

### 9.2 Testresultater
| Kontrol | Resultat |
|---|---|
| `scripts/verify-contracts.py` | BESTÅET |
| `pytest scripts/tests` | 16 bestået |
| ruff / black / mypy `--strict` | Bestået |
| `openapi-spec-validator` | OK |
| `scripts/verify-contracts.sh` inkl. `redocly/cli:2.91.0` | **FEJLET: 1 fejl, 25 advarsler** – `MitigatingActionInput.localUnitType` (F0-08b) |

### 9.3 Afvigelse fra godkendelsen
`type: object` er **ikke** tilføjet på `MitigatingActionInput.localUnitType`, fordi målet `UnitType` er en string-enum. Med `type: object` ville ingen værdi være gyldig. Stoppet jf. STOP-reglen og registreret som `TODO-CONTRACT F0-08b`.

### 9.4 Exit-kriterier
**Ikke fuldt opfyldt.** Fase 0 lukkes, når F0-08b er besluttet (anbefaling: `type: string` på feltet), hashes er genberegnet, og `scripts/verify-contracts.sh` giver 0 fejl.

---

## 10. Endelig afslutningsrapport – Fase 0 LUKKET (2026-12-12)

### 10.1 Ændringer i dette trin
- `docs/04-api-spec.yaml`: `type: string` ved `MitigatingActionInput.localUnitType` (F0-08b).
- `docs/06-implementation-guide.md` §2.1: hash for 04 = `42656940ea043b6fcd1f5b20cde579748fe15441baa1257e7fff697e5a770b54`.
- `scripts/contract-lock.sha256`: hash for 06 = `08b42d1f62bd16e0c095ab8a5d131b11dc047f6228a16eff1551b2a00e1e5a3f`.
- CR-tillæg F0-08b; kontraktregister F0-08 → LØST.

### 10.2 Testresultater
| Kontrol | Resultat |
|---|---|
| `scripts/verify-contracts.sh` (exit 0) | BESTÅET |
| – `verify-contracts.py` (hashes, operationId, `$ref`, path-parametre, register) | BESTÅET |
| – `redocly/cli:2.91.0` lint | **0 fejl**, 25 advarsler (ikke-blokerende: tag-beskrivelser, ubrugte komponenter, licens, example.com-servere m.m.) |
| `pytest scripts/tests` | 16 bestået |
| ruff / black / mypy `--strict` | Bestået |
| `openapi-spec-validator` | OK |
| Ikke kørt | Python 3.12 (kun 3.9 lokalt), Alembic og backend/frontend (ingen kode i Fase 0) |

### 10.3 Åbne punkter
Ingen åbne TODO-CONTRACT. `CP-02` er åben med ejer (Produktejer / Tech Lead) og frist (før Fase 12). Runtime-stopkriterierne fra 07 er flyttet til fasernes porte.

### 10.4 Exit-kriterier
**Opfyldt.** Ingen ukendt kontraktkonflikt; alle kendte punkter har ejer, status og blokering; Gate A består med 0 fejl. Ingen produktionskode er genereret.
