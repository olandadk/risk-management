# Plan – Fase 8: Register, dashboard, historik og auditvisning

**Dato:** 2026-12-13 · **Gren:** `phase-8-dashboard-matrix-audit` · **Grundlag:** 06 §6 Fase 8, §7.2, §9. Øvrige kilder:
- 01: §12 (FOL-002/003), §11 (ACT-007), §12.3 (auditlog) og §14 (DSH-001–DSH-011);
- 02: `risks`, `risk_assessments`, `risk_assessment_values`, `matrix_cells`, `effective_matrix_version_id()`, `mitigating_actions` (`ix_actions_dashboard`) og `audit_events`;
- 03: auditlog skrives server-side og observability;
- 04: tags Dashboard og Audit;
- 05: §7.4 (UX-004), §7.5, §7.6, §7.13, §7.16, §7.24, §13.2, §14 og kontraktpræciseringer 2026-12-03.

Kontraktændringer: **ingen**. Ingen ændring af 01–06 og ingen ny migration; read models bygges som forespørgsler på eksisterende tabeller. Fortolkninger registreres som F8-01–F8-12 i `CR-2026-12-13-fase8-dashboard-audit.md` og i `contract-register.md` §2h.

## 1. Sporbarhed

| Område | I scope | Uden for scope |
|---|---|---|
| Krav (`01`) | `DSH-001`–`DSH-011`, `FOL-002`, `FOL-003`, `ACT-007`, 01 §12.3 (auditlogindhold), `IAM-010`/`RSK-011`/`DEL-006`/`DOC-005` (synliggørelse af eksisterende auditposter), 01 §23.4 (måling) | Notifikationer (`FOL-004`: ingen i MVP), rapport (Fase 10), import (Fase 9), anonymisering (Fase 12) |
| UX (`05`) | `UX-004`, `UX-013` (visning 3 Auditspor), `UX-024`. Færdiggørelse af `UX-005`, `UX-006` og `UX-016` (verifikation af register, tilknyttede risici og papirkurv, der blev leveret i Fase 6/7) | UX-005-knapperne »Importér Excel« (Fase 9) og »Generér rapport« (Fase 10) |
| OpenAPI (`04`) | `getDashboardSummary`, `getDashboardMatrix`, `listDashboardActionsDue`, `listDashboardReviewsDue`, `listAuditEvents` | `previewRiskImport`, `getImportPreview`, `confirmRiskImport`, `downloadImportTemplate`, `createRiskReport`, `completeTenantOnboarding`, `anonymizeTenantUser` |

Registerqueries (`listOwnedRisks`, `listLinkedRisks`, `listDeletedRisks`) blev leveret i Fase 6/7 med serversidepagination, søgning og allowlistet sortering (F6-08, F7-10). Fase 8 verificerer dem. Browseren henter aldrig hele registret.

## 2. Tabeller (kun læsning)

- `risks`: ejer, status, `deleted_at`, `next_review_date` og `business_id`.
- `risk_assessments` + `risk_assessment_values`: seneste vurdering pr. (risiko, ejerenhed).
- `matrix_cells` via `effective_matrix_version_id(tenant, unit)` (F5-13): aktuel farve; det historiske snapshot (`zone`) overskrives ikke.
- `mitigating_actions` (`ix_actions_dashboard`): status, deadline, scope og `unit_id`.
- `audit_events`: `source_ip` og `user_agent` eksponeres aldrig.
- `users`: aktør og ansvarlig.

## 3. Filer

**Backend (nye):**
- `domain/dashboard.py`: rene regler for scope, forfald og sortering.
- `infrastructure/db/repositories/dashboard.py`: aggregeringer i SQL.
- `infrastructure/db/repositories/audit.py`: listeforespørgsel ud over den eksisterende append.
- `application/dashboard.py`, `application/audit_log.py`.
- `api/v1/dashboard.py`, `api/v1/audit.py`.
- `core/request_timing.py`: varighedslog pr. request, så p95 kan måles.

**Backend (ændrede):** `api/v1/schemas.py`, `api/v1/router.py`, `api/dependencies.py`, `main.py`.

**Frontend (nye):**
- `features/dashboard/*`: `DashboardPage`, `DashboardMatrix`, `DueLists`, `api.ts`.
- `features/audit/*`: `AuditLogPage` (UX-024), `RiskAuditTrail` (UX-013) og `api.ts`.

**Frontend (ændrede):**
- `app/routes.tsx`: `/u/:unitId/dashboard` → dashboard og `/admin/audit` → auditlog.
- `SideNav` (menupunkt for administrator).
- `MatrixGrid` (valgfrit celleindhold).
- `RiskDetailPage` (Historik → Auditspor).
- query keys (`session.ts`), invalidering efter mutationer, i18n da/en og CSS.

**Docs:** denne plan, `CR-2026-12-13-fase8-dashboard-audit.md` og `contract-register.md` §2h.

## 4. Autorisationsgrænser

| Operation | Læs | Afvisning |
|---|---|---|
| Dashboard (4 operationer) | Enheden skal være synlig for kalderen (F4-05: administrator alle; øvrige aktive medlemsenheder) | Usynlig/ukendt/fremmed enhed → 404 (UX-A03) |
| `listAuditEvents` | Kun `TENANT_ADMIN` (04-beskrivelsen, 01 §27) | Ikke-administrator → 403; `tenantId` ≠ valgt tenant → 404 |
| UX-013 Auditspor | Vises kun for `TENANT_ADMIN` via `listAuditEvents?objectType=risk&objectId=…` | Skjules for øvrige (05 §7.13 »hvis rollen og API tillader«) |

Alle forespørgsler kører i tenanttransaktion med `SET LOCAL app.tenant_id` (FORCE RLS). Repositories modtager valideret tenant.

## 5. Fortolkninger (F8-01–F8-12)

- **F8-01** Dashboardadgang: samme synlighed som registret (F4-05/F6-01); ellers 404. 04's `403` anvendes ikke for dashboard, fordi synlighed er afgørende (UX-A03).
- **F8-02** Datagrundlag: ejede, aktiverede, ikke-slettede risici (`reportable_risk_criteria()`, DSH-002/003).
  - Matrix og farvefordeling udelader desuden `CLOSED` (DSH-011).
  - Risikostatusfordelingen indeholder altid `OPEN`, `MITIGATING`, `ACCEPTED` og `CLOSED` (også ved 0).
  - Tilknyttede risici tælles aldrig (UX-A20).
- **F8-03** `riskType`:
  - Værdien kommer fra ejerenhedens seneste gemte vurdering. Farven er den **aktuelle** zone i enhedens gældende matrix (MAT-021); det historiske snapshot overskrives ikke.
  - Risici uden den valgte type udelades. Det gælder især Target (DSH-006), og UI'et forklarer det.
  - `colorDistribution` indeholder altid `GREEN`, `YELLOW`, `ORANGE` og `RED`.
  - `getDashboardSummary` har standard `RESIDUAL` (04); `getDashboardMatrix` kræver parameteren.
  - `matrixVersionId` er enhedens gældende matrix. Den findes altid efter F5-01; mangler den, giver det 409 `NoEffectiveMatrix` (samme som F6-13).
- **F8-04** Handlinger i scope:
  - Fælles handlinger samt lokale handlinger for den valgte enhed, på risici i F8-02's grundlag.
  - Andre enheders lokale handlinger hører til deres egen kontekst (ACT-004).
  - `actionStatusDistribution` indeholder altid alle fire handlingsstatusser.
- **F8-05** Forfald:
  - Kun åbne handlinger (`NOT_STARTED`/`IN_PROGRESS`) på aktive, ikke-lukkede risici.
  - Revurderinger: aktive, ikke-lukkede risici med `nextReviewDate` (samme regel som `isReviewOverdue`, F6-08).
  - Overskredet: dato < i dag (UTC). Kommende: dato ≥ i dag.
- **F8-06** **»Kommende« = alle fremtidige datoer (dato ≥ i dag)**, uden øvre grænse. 01–05 definerer intet vindue; beslutningen er truffet af produktejer 2026-12-13.
- **F8-07** Dato-lister (`listDashboardActionsDue`/`listDashboardReviewsDue`):
  - overskredne først, derefter nærmeste dato, derefter Risk ID og id (05 §7.4);
  - ingen pagination, fordi 04 ikke definerer det; omfanget er begrænset af MVP-kapaciteten;
  - `responsible` er handlingens ansvarlige; `lastAssessedAt` er ejerens seneste vurdering.
- **F8-08** `listAuditEvents`:
  - Rækkefølge: nyeste først (`occurred_at`, `id`) med keyset-cursor.
  - Filtre: `objectType` præcist, `objectId`, `from` inklusiv, `to` eksklusiv. `from` > `to` → 422.
  - `id` returneres som streng (bigserial). `actor` er null, hvis aktør mangler. `correlationId` er `correlation_id`, med `request_id` som reserve og `""` som sidste udvej.
  - Poster uden `object_id` udelades, fordi 04 kræver `objectId` (applikationen skriver altid objekt-ID).
- **F8-09** Auditvisning uden secrets (06 Fase 8 exit):
  - `source_ip`, `user_agent` og `request_id` eksponeres ikke.
  - Nøgler i `before`/`after`, hvis navn indeholder `token`, `secret`, `password`, `authorization`, `credential` eller `api_key`, maskeres rekursivt som `"***"`. Det er forsvar i dybden; ingen nuværende auditsnapshots indeholder sådanne felter.
  - Opfølgningsposternes fritekst er allerede udeladt (F7-14).
- **F8-10** UX-013 Auditspor: auditposter med `objectType=risk` og `objectId=risikoens UUID`, kun for `TENANT_ADMIN`. Andre objekttyper (vurderinger, handlinger m.fl.) kan ses i UX-024.
- **F8-11** UX-005: »Importér Excel« og »Generér rapport« leveres i Fase 9/10 og vises ikke før da.
  - Søgningen sender ét kald pr. eksplicit søgning (formularsubmit), ikke pr. tastetryk. Det opfylder 05 §14's hensigt om debounce.
- **F8-12** Måling (06 Fase 8 exit »p95 kan måles«):
  - En ASGI-middleware logger pr. request: metode, rute-*template* (ingen ID'er), status og `durationMs` (struktureret JSON med korrelations-ID).
  - p95 beregnes fra logs. Selve p95-verifikationen med realistiske data hører til Fase 12.

## 6. Planlagte tests

- **Unit:** forfaldsklassifikation og sortering, fordelingernes nul-udfyldning, maskering af følsomme nøgler, validering af auditfiltre.
- **Integration (PostgreSQL 16, RLS):**
  - grundlag: kladder, slettede, tilknyttede og lukkede risici tælles korrekt, uden dobbelttælling;
  - farver: farve fra gældende lokal matrix vs. gemt snapshot, efter publicering af ny matrix (DSH-010);
  - Target udelader risici uden Target;
  - handlings-scope: andre enheders lokale handlinger udelades; forfald, overskredet og sortering;
  - auditlog: kun administrator (403 for medlem), tenant-mismatch 404, filtre, cursor, maskering og ingen `source_ip`/`user_agent`;
  - cross-tenant 404;
  - svar valideret mod 04 (Gate C).
- **Kontrakt:** `PHASE8_OPERATIONS` i den implementerede mængde og 401 for beskyttede operationer.
- **Frontend (Vitest):**
  - dashboard: KPI'er, matrixtoggle (Residual standard), Target-note, celle med Risk ID-links og antal + liste ved mange risici, farvefordeling og statusfordeling inkl. Closed;
  - dato-lister med links og overskredet-markering;
  - auditlog: read-only tabel, detaljevisning og filtre;
  - Auditspor kun for administrator;
  - invalidering af dashboard efter mutationer.

## 7. Kvalitetsporte (06 §9)

Gate A (uændrede hashes), Gate B (ingen ny migration; `alembic upgrade head` på tom DB), Gate C (svar valideret mod 04; 401/403/404), Gate D (lint/test/build, `api:check`, tilgængelige tilstande), Gate E (RLS og cross-tenant, auditadgang).

## 8. Blokeringer

Ingen. Hullet om »kommende« (F8-06) er afgjort af produktejer 2026-12-13.

## 9. Verifikation (udført 2026-12-13)

| Kontrol | Kommando | Resultat |
|---|---|---|
| Gate A + Redocly | `PYTHON=backend/.venv/bin/python bash scripts/verify-contracts.sh` | OK; alle hashes uændrede; 0 fejl, 25 advarsler (uændret) |
| Gate B | `alembic -c backend/alembic.ini upgrade head` på tom DB | OK til `0006`; ingen ny migration |
| Backend | `ruff check backend && black --check backend && mypy backend/app && pytest backend/tests` | OK; 719 passed (heraf 6 nye integrationstests og 2 timingtests) |
| Frontend | `npm run lint && npm run test && npm run build && npm run api:check` | OK; 149 passed (12 nye) |
