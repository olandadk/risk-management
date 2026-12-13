# Plan – Fase 6: Risikokladde, kernefelter, vurdering og livscyklus

Dato: 2026-12-12 · Fase: 06 §6 Fase 6 · Grundlag: 01, 02, 02b, 03, 04, 05, 06, ADR-0001 og Fase 3–5-CR'erne. Fund og fortolkninger i denne fase registreres i `CR-2026-12-12-fase6-risks.md` (status: **Foreslået**; F6-10 og F6-11 kræver produktejerens beslutning).

Visuelle referencer (`docs/ui-reference/`) bruges kun til layout af register, detaljeheader, vurderingskort og 5×5-matrix. Felter, statusser og handlinger følger udelukkende 04 og 05.

## 1. Sporbarhed

| Kilde | ID'er i Fase 6 | Bevidst uden for fasen |
|---|---|---|
| Krav (`01`) | `RSK-001`–`RSK-005`, `RSK-010`–`RSK-012`, `RSK-020`–`RSK-026`, `RSK-028`–`RSK-033`, `ASM-001`–`ASM-011`, `OBJ-001`, `OBJ-005`, `CAT-005`, `MAT-005`, `MAT-021`, `MAT-023`, `FOL-001`, `FOL-002` (seneste vurdering, næste revurdering, overskredet), `REG-001`–`REG-007`, `REG-009`, `DEL-001`–`DEL-008`, `IAM-007`, `IAM-009`, 01 §12.3 (audit), §21.2, §22.1, §22.2, §22.4, accepttest 3, 4, 5, 10, 16, 17, 18, 25 | `RSK-027` og ejerskifte (Fase 7), `IAM-008`/tilknyttede risici (Fase 7), `REG-008` fanen »Tilknyttede risici« (Fase 7: kun fanen vises, indholdet kommer i Fase 7), `FOL-003` (dashboard, Fase 8) |
| UX (`05`) | `UX-005`, `UX-007`, `UX-008` (ejerkontekst, aktiveringspanel, statusændring, luk/genåbn, papirkurv), `UX-009` (ejerkontekst), `UX-013` (vurderingshistorik), `UX-016`, flow 8.2, 8.3, 8.5, 8.6, §6.2–§6.5, §9, §13.2, `UX-A05`–`UX-A09`, `UX-A11`–`UX-A16` | UX-008 »Tilknyttede enheder« og »Overfør ejerskab« samt UX-006/UX-009 tilknyttet kontekst (Fase 7); UX-013 opfølgningslog/auditspor (Fase 7/8); UX-008-sektionerne Handlinger/Opfølgning/Dokumenter (Fase 7) vises som faner uden indhold |
| API (`04`) | `listOwnedRisks`, `createRiskDraft`, `listDeletedRisks`, `getRisk`, `updateRisk`, `softDeleteRisk`, `activateRisk`, `changeRiskStatus`, `closeRisk`, `reopenRisk`, `restoreRisk`, `listRiskAssessments`, `saveRiskAssessment`, `getCurrentRiskAssessment`, `getAssessmentDraft`, `upsertAssessmentDraft`, `deleteAssessmentDraft` (17 operationer) | `listLinkedRisks`, `transferRiskOwnership`, links, handlinger, opfølgning, dokumenter, `getLinkedUnitAssessment`/`saveLinkedUnitAssessment` (Fase 7) |

## 2. Tabeller, constraints, triggers og migrationer

- Tabeller: `risks`, `unit_risk_counters`, `risk_status_history`, `risk_ownership_history`, `assessment_drafts`, `risk_assessments`, `risk_assessment_values` og `assessment_target_actions`. Læses desuden: `risk_unit_links`, `mitigating_actions` (kun til Target-referencer), kataloger, matrix, `users`, `unit_memberships`, `audit_events` og `idempotency_keys`.
- DB-regler, der håndhæves og testes:
  - `assign_risk_business_id` (Risk ID, concurrency);
  - `validate_risk_write` (immutabelt Risk ID og oprindelse, lukket→kun Open, ansvarlig = medlem, aktiv Objective/kategori);
  - `validate_risk_catalog_scope` og `validate_risk_activation_assessment` (deferred);
  - `ck_risk_activation_fields`, `ck_risk_closed_fields`, `ck_risk_soft_delete_fields`;
  - `record_risk_history` (`app.status_reason`);
  - `validate_assessment_scope`, `assign_assessment_version`, `set_assessment_zone`, `validate_assessment_completeness`, `validate_assessment_target_action`;
  - immutabilitetstriggere på vurderinger og historik;
  - `ck_draft_target_pair`;
  - `effective_matrix_version_id()`.
- **Ingen migration og ingen kontraktændring.** ORM-modellerne fra Fase 2 genbruges uændret. Viewet `v_effective_matrix_versions` (og dermed `v_current_risk_assessment_values.current_zone`) har samme NULL-sortering som F5-13. Fase 6 bruger derfor den rettede funktion `effective_matrix_version_id()` direkte; se F6-10.

## 3. Filer

### Backend
- `app/domain/risks.py` (ny): statusovergange, aktiveringstjekliste, lukkedato, reviewoverskridelse, Target-regler og sorteringsnøgler (rene funktioner).
- `app/domain/errors.py`: `RequestValidationFailedError` kan bære flere feltfejl (aktiveringstjekliste). `app/api/problem.py` mapper dem.
- `app/domain/policy.py`: `can_access_unit`/`require_risk_write` (F6-01, F6-02).
- `app/infrastructure/db/repositories/risks.py` og `assessments.py` (nye): risikolæsning med katalog/bruger/residual, register (søgning, sortering, keyset), papirkurv, CAS-opdateringer og `reportable_risk_criteria()` (exit-kriterium). Vurderinger, aktuelle værdier med aktuel farve via `effective_matrix_version_id()`, historik og kladder.
- `app/application/risks.py` og `assessments.py` (nye): use cases, transaktioner, If-Match/CAS, Idempotency-Key, `app.status_reason` og audit.
- `app/application/audit.py`: nye handlingstyper (F6-14).
- `app/api/headers.py`: `parse_if_match_or_star` (kun `upsertAssessmentDraft`).
- `app/api/v1/risks.py` og `assessments.py` (nye), `schemas.py`, `router.py`, `dependencies.py`, `main.py`.
- Tests: `tests/unit/test_phase6_rules.py`, `tests/integration/test_phase6_api.py` og udvidelse af `tests/contract/test_openapi_contract.py` (implementerede operationer = Fase 1–6, headers, 401).

### Frontend
- `src/features/risks/`:
  - `api.ts`: hooks over den typed klient;
  - `RiskRegisterPage.tsx` (UX-005, med faner; tilknyttet-fanen viser en Fase 7-pladsholder);
  - `CreateRiskPage.tsx` (UX-007);
  - `RiskDetailPage.tsx` (UX-008: header, faner, overbliksformular, aktiveringspanel);
  - `RiskDialogs.tsx` (status, luk, genåbn, papirkurv, 412-konflikt);
  - `TrashPage.tsx` (UX-016);
  - `helpers.ts`;
  - tests.
- `src/features/assessments/`:
  - `api.ts`;
  - `AssessmentSection.tsx` (UX-009: aktuel vurdering, ny vurdering med kladde, live score og farve fra matrixcellen);
  - `RatingCard.tsx`;
  - `AssessmentHistory.tsx` (UX-013 vurderingshistorik);
  - tests.
- Routes `/u/:unitId/risks`, `/u/:unitId/risks/new`, `/u/:unitId/risks/:riskUuid/:section?` og `/u/:unitId/trash`. Desuden `SideNav`, query keys (05 §13.2) og i18n da/en.

## 4. Transaktions- og autorisationsgrænser

- Hver operation kører i én tenanttransaktion via `TenantContextFactory` (`SET LOCAL app.tenant_id`, FORCE RLS). Repositories modtager altid `TenantSession`.
- **Læsning af en risiko (F6-01):** kalderen skal kunne se ejerenheden (F4-05) eller en tilknyttet enhed. Ellers 404, også for fremmede tenants.
- **Skrivning af fælles data og livscyklus (F6-01):** TENANT_ADMIN eller aktivt medlem (UNIT_ADMIN/USER) af ejerenheden (IAM-007, 05 §3.3). En synlig risiko uden skriveret giver 403.
- **Vurdering og kladde (F6-02):** vurderingsenheden skal være ejer- eller tilknyttet enhed (ellers 404), og kalderen skal være TENANT_ADMIN eller aktivt medlem af vurderingsenheden (ellers 403).
- **Concurrency og idempotens:**
  - Alle POST-mutationer bruger `Idempotency-Key` (F4-08).
  - PATCH/DELETE og livscyklus-POST bruger `If-Match` med atomisk CAS på `row_version` (ADR-0001). Ved replay returneres det gemte svar uden versionskontrol; 412 gemmes ikke.
- **Audit og fejl:** audit skrives i samme transaktion. Deferred triggere fejler ved COMMIT og oversættes til 409/422 uden SQL-detaljer.

## 5. Planlagte tests

- **Unit:**
  - statusovergangsmatrix;
  - aktiveringstjekliste med flere feltfejl;
  - lukkedato (fremtid → 422);
  - reviewoverskridelse;
  - Target-/handlingsregler;
  - If-Match `*`-parser;
  - policy for ejer, tilknyttet, tenantadmin og ikke-medlem;
  - cursor-/sorteringsnøgler.
- **Integration (PostgreSQL 16, runtime-rolle `risk_app`):**
  - Kladde:
    - kladde med Risk ID `<KODE>-001…`;
    - 20 samtidige `createRiskDraft` giver 20 forskellige Risk ID'er (exit).
  - Opdatering:
    - `updateRisk` med 412;
    - inaktivt eller fremmed katalog → 422;
    - ansvarlig uden for enheden → 422;
    - nulstilling af obligatoriske felter på en aktiv risiko → 422.
  - Aktivering:
    - manglende felter eller vurdering giver 422 med alle feltfejl;
    - succes giver OPEN, audit og statushistorik.
  - Status:
    - status, luk, genåbn og 409-grene;
    - `app.status_reason` i historikken.
  - Papirkurv:
    - soft delete med begrundelse i audit;
    - papirkurv, gendannelse med bevaret status og relationer, og 409-grene.
  - Vurdering:
    - ny version 1, 2 …;
    - Target uden handling → 422;
    - Target med handling;
    - zone og score fra matrixcellen;
    - savedColor bevaret og currentColor ændret efter ny matrix;
    - en lokal matrix bruges som aktuel farve (F6-10).
  - Immutabilitet:
    - UPDATE/DELETE på vurderinger og historik afvises (exit).
  - Kladder:
    - GET 404, PUT `*`, PUT version, 412 og DELETE;
    - forældet `matrixVersionId` → 422.
  - Register:
    - søgning, statusfilter, alle sorteringer og pagination;
    - kladder og lukkede vises, slettede gør ikke.
  - Exit:
    - `reportable_risk_criteria()` udelukker kladder og slettede.
  - Adgang:
    - 403/404-matrix inkl. cross-tenant på path, header og body-UUID'er;
    - alle svar valideres mod 04.
- **Contract:** implementerede operationer = Fase 1–6; kontraktheaders og 401 for alle nye operationer.
- **Frontend (Vitest):**
  - register (kladde- og lukket-badge, sortering og søgning via API);
  - opret kladde;
  - aktiveringstjekliste;
  - status-, luk- og genåbn-dialoger;
  - papirkurv og gendan;
  - vurderingsformular: live P×I, farve fra matrixdata (ændret celle ændrer badge), Target-toggle og kladdegem;
  - historik med historisk og aktuel farve;
  - 412-konflikt;
  - i18n-nøgler da/en.

## 6. Konflikter og afklaringer

Se `CR-2026-12-12-fase6-risks.md`.
- **F6-10 (FORESLÅET):** `v_effective_matrix_versions` sorterer lokal matrix forkert. Fase 6 undgår viewet; rettelse af 02 kræver CR før Fase 8.
- **F6-11 (TODO-CONTRACT):** UX-016 kræver »slettet af« og »slettet tidspunkt«, men `listDeletedRisks` returnerer `RiskSummary` uden disse felter. Kolonnerne udelades, indtil produktejeren beslutter.
- Øvrige punkter er fortolkninger uden kontraktændring.

## 7. Afslutningsrapport (06 §7.4) – 2026-12-13

### 7.1 Ændrede filer

**Kontrakt og dokumentation**
- Ændret: `docs/contract-register.md` (headerlinje og ny §2f med F6-01–F6-18).
- Nye: `docs/change-requests/CR-2026-12-12-fase6-risks.md` (status Foreslået, ingen kontraktændring) og `docs/change-requests/plan-Fase 6.md`.

**Backend**
- Ændret: `backend/app/api/{dependencies,headers,problem}.py`, `backend/app/api/v1/{router,schemas}.py`, `backend/app/application/audit.py`, `backend/app/domain/{errors,policy}.py`, `backend/app/main.py`, `backend/tests/contract/test_openapi_contract.py`.
- Nye: `backend/app/api/v1/{risks,assessments}.py`, `backend/app/application/{risks,assessments}.py`, `backend/app/domain/risks.py`, `backend/app/infrastructure/db/repositories/{risks,assessments}.py`, `backend/tests/integration/test_phase6_api.py`, `backend/tests/unit/test_phase6_rules.py`.

**Frontend**
- Ændret: `frontend/src/app/routes.tsx`, `frontend/src/app/routes.test.tsx` (eksemplet på en ukendt route er ændret fra `/u/…/risks` til `/u/…/reports`, fordi risici nu er en rigtig route), `frontend/src/components/SideNav.tsx` (Risici, Papirkurv), `frontend/src/contexts/session.ts` (query keys under `['tenant', id, 'risks', …]`), `frontend/src/i18n/{da,en}/common.json`, `frontend/src/styles/global.css` (faner, zonebadge, checkliste, segmenteret valg, detaljeliste; ingen risikofarver).
- Nye: `frontend/src/features/risks/{api.ts,helpers.ts,RiskBadges.tsx,RiskRegisterPage.tsx,CreateRiskPage.tsx,RiskDetailPage.tsx,RiskDialogs.tsx,TrashPage.tsx,risks.test.tsx}`, `frontend/src/features/assessments/{api.ts,helpers.ts,RatingCard.tsx,AssessmentSection.tsx,AssessmentHistory.tsx,assessments.test.tsx}`, `frontend/src/test/riskFixtures.ts`.

### 7.2 Migrations- og kontraktændringer
- Ingen ny Alembic-revision; head er fortsat `0005`. Ingen tabeller, kolonner, triggere eller views er ændret.
- 01, 02, 02b, 03, 04, 05 og 06 er uændrede. Den genererede klient er uændret, og `api:check` er OK.
- Ingen nye backend- eller frontendafhængigheder.

### 7.3 Testresultater
| Gate | Resultat |
|---|---|
| Gate A `verify-contracts.sh` (med `PYTHON=backend/.venv/bin/python`) | BESTÅET: alle hashes, 78 operationId, `$ref`, path-parametre, CP-01–05 |
| Redocly lint `04-api-spec.yaml` | Gyldig; 25 advarsler = baseline |
| `alembic upgrade head` på tom database | OK (0001 → 0005) på en ny database, der blev slettet bagefter |
| `ruff check backend` / `black --check backend` / `mypy backend/app` | OK / OK (128 filer) / ingen fejl (87 filer) |
| `pytest backend/tests` med PostgreSQL 16 | 586 passed. Heraf 14 Fase 6-API-tests og 45 Fase 6-unit-tests; kontrakttesten er udvidet til Fase 1–6 |
| `npm run lint` | OK (0 advarsler) |
| `npm run test` | 119 passed. Heraf 24 nye: 16 risici og 8 vurderinger |
| `npm run build` | OK. Vite advarer fortsat om en chunk > 500 kB (uændret fra Fase 5) |
| `npm run api:check` | OK |

Fase 6-integrationstestene dækker:
- Risk ID fra databasen, også ved 20 samtidige kladder, samt idempotent oprettelse;
- validering og 412;
- aktiveringstjekliste (422) og replay;
- statushistorik med begrundelse;
- luk og genåbn;
- soft delete, papirkurv og gendan med uændret status;
- registerets søgning, filter, sortering og pagination;
- `reportable_risk_criteria()`;
- vurderingsversioner, uforanderlighed og historik;
- `savedColor` vs. `currentColor` efter ny og lokal matrix (F6-10 dokumenteret);
- kladde-CRUD med `If-Match`/`*`;
- adgangspolitik (tilknyttet enhed er read-only) og cross-tenant 404.

Alle svar valideres mod 04.

Frontendtestene dækker:
- register: badges, Residual-farve fra `currentColor`, og søgning, filter, sortering og cursor som API-parametre;
- tilknyttet-fanen;
- opret kladde: validering, body, `Idempotency-Key` og serverens Risk ID;
- aktivering: tjekliste, `If-Match` og 422-meddelelser;
- PATCH med kun ændrede felter, `If-Match` og 412-konflikt med bevaret tekst;
- luk-dialog;
- skrivebeskyttet tilknyttet kontekst og neutral 404 / senere sektion;
- papirkurv og gendan;
- vurdering:
  - live P×I med farve fra matrixcellen (testmatricen har farver uafhængigt af score);
  - gem ny version og kassér kladden bagefter;
  - kladde med `If-Match: *` og 412;
  - Target-toggle;
- historik med gemt farve og mærket »Aktuel risikoappetit«.

Ikke kørt:
- E2E-/browsertests (Playwright er ikke sat op);
- automatiseret a11y-scanning (axe);
- visuel kontrol i browser mod rigtig Entra ID.

Status- og genåbn-dialogerne er implementeret og bruger samme livscyklus-hook som den testede luk-dialog. De har ikke en separat UI-test; backendens overgange er testet.

### 7.4 Afvigelser fra planen
- Delte hjælpere er lagt i `helpers.ts` i begge features, fordi ESLint-reglen `react-refresh/only-export-components` kræver det. `RiskBadges.tsx` er tilføjet til status- og zonebadges.
- UX-007 opretter kun med titel, foreløbig Risk Event og låst enhed (som 05 §7.7). Øvrige kernefelter udfyldes i overbliksformularen (UX-008).
- **F6-18 (ny fortolkning):** Target Risk kan kun gemmes i kladden, indtil handlingsvælgeren kommer i Fase 7. Årsagen er, at Target kræver mindst én handling (F6-13).
- Risikodetaljens faner Handlinger, Opfølgning og Dokumenter samt tilknyttet-fanen i registret viser »kommer i fase 7« (F6-16).

### 7.5 Åbne TODO-CONTRACT / åbne punkter
- **F6-11 (TODO-CONTRACT):** UX-016 kræver »slettet af« og »slettet tidspunkt«, men `RiskSummary` har ikke felterne. Kolonnerne er udeladt i `TrashPage.tsx` (kommentar `TODO-CONTRACT`). Det kræver produktejerens beslutning (forslag i CR).
- **F6-10 (FORESLÅET):** `v_effective_matrix_versions` har NULL-først-fejlen. Viewet bruges ikke i Fase 6. Det skal rettes via CR før Fase 8, hvis viewet skal bruges dér.

### 7.6 Hashbeskyttede dokumenter
01, 02, 02b, 03, 04, 05, 06 og 07 er uændrede, og Gate A bekræfter alle hashes.

### 7.7 Rollback / recovery
Fasen har ingen migration. Rollback sker ved at revertere fasens commit; kør `scripts/verify-contracts.sh` bagefter.

Data skrevet af Fase 6 er gyldige under samme skema og kræver ingen oprydning: risici, statushistorik, vurderinger, kladder, `audit_events` og `idempotency_keys`. Uden Fase 6-koden er dataene blot utilgængelige via API'et. Gemte vurderinger er uforanderlige og må ikke slettes manuelt.

## 8. Tillæg: produktejerens godkendelse af F6-10 og F6-11 – 2026-12-13

Produktejeren har godkendt F6-10 og F6-11 før fast-forward til `main` (`CR-2026-12-12-fase6-risks` har status Godkendt).

### 8.1 Ændrede filer
- **Kontrakt:**
  - `docs/02-database-schema.sql` (`v_effective_matrix_versions`);
  - `docs/04-api-spec.yaml` (`RiskSummary.deletedAt`/`deletedBy`; `deletedAt` er flyttet fra `RiskDetail`, som arver feltet);
  - `docs/06-implementation-guide.md` (§2.1: hashes for 02/04 + provenans);
  - `scripts/contract-lock.sha256` (06);
  - `docs/contract-register.md` (F6-10/F6-11 LØST);
  - CR'en.
- **Backend:**
  - nye: `backend/migrations/versions/20261213_0006_fix_effective_matrix_view.py` og `backend/migrations/sql/0006_fix_effective_matrix_view.sql`;
  - `backend/app/infrastructure/db/migration_sql.py` (`extract_view`, `as_create_or_replace_view`);
  - `backend/app/infrastructure/db/repositories/risks.py` (joiner `deleted_by`-brugeren);
  - `backend/app/api/v1/{schemas,risks}.py`;
  - tests: `backend/tests/contract/test_migration_contract.py`, `backend/tests/integration/{test_migration_baseline,test_phase6_api}.py`.
- **Frontend:** `frontend/src/api/generated/schema.d.ts` (regenereret med `api:generate`, ikke håndredigeret), `TrashPage.tsx` (kolonnerne »Slettet af« og »Slettet tidspunkt«), i18n da/en, `test/riskFixtures.ts` og `risks.test.tsx`.

### 8.2 Migration og kontrakt
- Alembic `0006` (`down_revision 0005`) kører `CREATE OR REPLACE VIEW` fra en frosset SQL-fil med SHA-256-kontrol og sætter `security_invoker = true` igen.
  - Kolonnenavne og -typer er uændrede, så `v_current_risk_assessment_values` består.
  - Downgrade gendanner baseline-viewet fra `0001`.
- Kontrakttesten bekræfter, at 02 = baseline + 0003–0006.
- 04 er ændret under CR'en; den genererede klient er regenereret, og `api:check` er OK.
- **Afvigelse:** 04 har ingen `includeDeleted`-parameter, og ingen er opfundet. Felterne leveres af `listDeletedRisks` og `getRisk`.

### 8.3 Testresultater
| Gate | Resultat |
|---|---|
| Gate A (`verify-contracts.sh`) | BESTÅET med de nye hashes for 02, 04 og 06 |
| Redocly lint | Gyldig; 25 advarsler = baseline |
| `alembic upgrade head` på tom database | OK (0001 → 0006) |
| ruff / black / mypy | OK / OK / ingen fejl |
| `pytest backend/tests` med PostgreSQL 16 | 587 passed (+1: 0005 → 0006 → 0005-roundtrip). F6-10-testen bekræfter nu, at viewet vælger den lokale matrix og `is_local = true`. Papirkurvstesten kontrollerer `deletedAt`/`deletedBy` og null efter gendannelse |
| Frontend lint / test / build / api:check | OK / 119 passed / OK (chunk-advarsel uændret) / OK |

### 8.4 Åbne punkter
Ingen åbne `TODO-CONTRACT` fra Fase 6.

### 8.5 Rollback
1. Kør først `alembic -c backend/alembic.ini downgrade 0005`. Det gendanner det tidligere view; ingen data ændres.
2. Revert derefter rettelsescommit'en. Revert genskaber 02/04/06/lock-hashes konsistent.
3. Kør `scripts/verify-contracts.sh` bagefter.
