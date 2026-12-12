# 07 – Konsistenskontrol efter samlet kontraktrettelse

**Dato:** 3. december 2026  
**Baseline:** Seks specifikationsfiler i samme ZIP.  
**Vurdering:** **READY FOR IMPLEMENTATION** (produktejerbeslutning 2026-12-12, `CR-2026-12-12-fase0-closure`). Statisk kontraktrevision gennemført. Databaseeksekvering og runtime-sikkerhed er endnu ikke valideret og er flyttet til fasernes kvalitetsporte (se nedenfor).

## Fundstatus

| Fund | Status | Evidens og resterende arbejde |
|---|---|---|
| F-001 | PARTIAL | Documented dedicated BYPASSRLS definer-role prerequisite; PostgreSQL 15+ execution and privilege test outstanding. |
| F-002 | CLOSED STATIC | Replaced six generic business payloads with typed schemas; draft partial values explicitly modeled. |
| F-003 | CLOSED STATIC | Draft If-Match and linked assessment idempotency headers added; CAS implementation untested. |
| F-004 | CLOSED STATIC | import_batches.expires_at persisted; confirm must reject expired batch. |
| F-005 | CLOSED STATIC | Linked-unit save standardized to POST/201 and immutable Assessment payload. |
| F-006 | CLOSED STATIC | Idempotency-Key required on POST operations; server-side persistence/replay semantics untested. |
| F-007 | CLOSED STATIC | lastAssessedAt exposed as derived field from latest saved assessment. |
| F-008 | CLOSED STATIC | Removed stale job/blob instructions and updated manifest. |
| F-009 | CLOSED STATIC | Corrected architecture filename and immutable unit code in UX. |
| F-010 | CLOSED STATIC | UX reopening always sets Open. |
| F-011 | PARTIAL | Non-close reason passed transaction-locally to trigger; must test connection pooling, SQL trigger and status audit. |
| F-012 | CLOSED STATIC | Dashboard riskType defaults to RESIDUAL. |
| F-013 | PARTIAL | Audit unit_id added; audit is company-admin only; outcome removed pending defined persistence. |
| F-014 | CLOSED STATIC | Corrected Categorys operationIds in pre-code revision. |
| F-015 | OPEN TEST | Matrix trigger ordering must be verified on PostgreSQL 15+. |

## Tværgående statiske kontroller

- Alle seks filer findes; OpenAPI parses med YAML.
- OpenAPI-skema- og path-parameterreferencer kontrolleret; ingen uopløste referencer fundet.
- `02-database-schema.sql` indeholder 37 tabeller inklusive `import_staging_rows`, `expires_at`, audit `unit_id`, RLS og `row_version`.
- Den autoritative arkitektur anvender React/TypeScript, FastAPI, PostgreSQL, Entra Bearer/PKCE og synkron import/eksport uden worker/outbox.
- Kildehashes for fem dokumenter genberegnet i `06-implementation-guide.md`.

## Åbne stopkriterier

1. Kør hele SQL-scriptet på ren PostgreSQL 15+ med fejlstop, herunder triggers og matrix-seed.
2. Opret separat NOLOGIN `risk_identity_definer` med BYPASSRLS, begrænsede SELECT-rettigheder, funktionsejerskab og kun resolver-EXECUTE. Test `GET /me` med 0/1/flere tenants, deaktiverede brugere og forfalskede identiteter. **Dette er ikke udført.**
3. Test RLS fail-closed og cross-tenant read/write med almindelig runtime-rolle, inklusive SECURITY DEFINER og security_invoker views.
4. Implementer og test atomisk `If-Match` compare-and-swap, idempotency replay, import expiry og rollback.
5. Afklar audit `outcome`: UX må ikke vise et ikke-persisteret felt. Enten fjern det fra visningen eller specificér og implementér et særskilt felt i en senere ændring.
6. Afprøv OpenAPI med en fuld validator/linter og test faktisk Pydantic-DTO-generering. YAML-parsing alene er ikke nok.

**Samlet konklusion: NOT READY FOR IMPLEMENTATION**, indtil sikkerhedskritiske runtime-tests og de åbne kontraktpunkter er lukket.

## Lukning af Fase 0 – 2026-12-12 (`CR-2026-12-12-fase0-closure`)

Produktejer har lukket alle åbne Fase 0-kontraktpunkter:

| Punkt | Beslutning |
|---|---|
| `CP-02` | Ejer: Produktejer / Tech Lead. Frist: før Fase 12 (Release og drift). |
| `CP-03` | `ADR-0001` (optimistisk samtidighed) godkendt. |
| `CP-04` | Udgået; historisk løst i revisionen 2026-12-03. |
| `F0-01` | Dubleret `CatalogUpdate` fjernet fra `04-api-spec.yaml`. |
| `F0-02` / `F0-03` | Kontroltal opdateret til 78 OpenAPI-operationer og 189 krav-ID'er. |
| `F0-04` | `412` tilføjet på `upsertAssessmentDraft` og `deleteAssessmentDraft`; `CLAUDE.md` §3 præciseret. |
| `F0-05` | `02b-database-roles.sql` optaget i kildemanifestet; afvigende rodkopi slettet. |
| `F0-07` | `CLAUDE.md` §2 nævner tenant-rollen `MEMBER`. |

**Samlet konklusion: READY FOR IMPLEMENTATION.** Følgende runtime-stopkriterier er **ikke udført**, men flyttet til de faser, hvor koden findes, og blokerer stadig de pågældende faser:

| Stopkriterie ovenfor | Flyttet til |
|---|---|
| 1. SQL på ren PostgreSQL 15+ inkl. triggers og matrix-seed (F-015) | Fase 2, Gate B |
| 2. `risk_identity_definer`/`risk_identity_resolver` og `GET /me`-tests (F-001) | Fase 2 (roller) og Fase 3 (`getMe`) |
| 3. RLS fail-closed og cross-tenant-tests | Fase 2/3, Gate B og E; endelig lukning af `CP-02` før Fase 12 |
| 4. CAS, idempotency replay, import expiry og rollback (F-003, F-006, F-011) | Fase 3+ (CAS jf. `ADR-0001`), Fase 9 (import) |
| 5. Audit `outcome` (F-013) | Skal afklares før Fase 8 (auditvisning) |
| 6. Fuld OpenAPI-lint og DTO-generering | Lint: Fase 0/CI (`scripts/verify-contracts.sh`); DTO-generering: Fase 1 |
