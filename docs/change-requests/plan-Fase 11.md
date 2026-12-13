# Plan – Fase 11: UX-komplettering, lokalisering og tilgængelighed

Status: **Plan** (skrevet før kodeændringer, jf. 06 §7.2 og §8) · Dato: 2026-12-13 · Gren: `phase-11-onboarding-hardening` (fra `main` `fa377c4`).

Kilder:
- 01 §20 (ONB-001–ONB-008), §19 (I18N), CR-2026-12-03 (»Tenant onboarding completion or skipping is an administrator-only explicit operation«).
- 02 `tenants.onboarding_completed_at`, `audit_events`, `idempotency_keys`.
- 03 »Optional onboarding wizard can be completed/skipped«.
- 04 `completeTenantOnboarding` (`POST /tenants/{tenantId}/onboarding/complete`, `OnboardingCompletion`, `OperationResult`), `updateTenant`, `createTenantMatrixVersion`, `createTenantCategory`, `createTenantObjective`.
- 05 §4.3 pkt. 7, §4.4 (`/onboarding`), §6.2–§6.5, §7.22 (UX-022), §8.1 pkt. 8, §10, §11.2 (`UnsavedChangesGuard`), §11.4, §12, §13.2, §16 (UX-A01–UX-A40, især UX-A40), »Contract revision: required UI flows«.
- 06 §6 Fase 11, §9 Gate D, §10 (»Frontendkomponenter«).
- `CR-2026-12-12-fase5-catalogs-matrix` (F5-11: UX-022 og `completeTenantOnboarding` allokeret til Fase 11; Fase 5 leverer de genbrugelige editorer).

## 1. Sporbarhed

| Krav / UX | Leverance |
|---|---|
| ONB-002, ONB-003, ONB-004, UX-A40, 05 »required UI flows« | `/onboarding`: guide med 7 trin, synlig fremdrift (»Trin n af 7«), »Spring guiden over« på alle trin og »Afslut guide« på sidste trin. Guiden kan altid genåbnes via menupunktet »Opsætningsguide«. |
| ONB-005, 05 §7.22 trin 1 | Tenantoplysninger (navn) via `updateTenant` med `If-Match`. |
| ONB-005, 05 §7.22 trin 2–4 | Probability-labels, Impact-labels og de 25 farver via Fase 5's `MatrixEditor` (nyt valgfrit `sections`-filter) → `createTenantMatrixVersion`. |
| ONB-005, 05 §7.22 trin 5–6 | Fælles kategorier og Risk Objectives via Fase 5's katalogvisning (indlejret variant) → `createTenantCategory` / `createTenantObjective` / `updateCategory` / `updateObjective`. |
| 05 §7.22 trin 7, 04 `completeTenantOnboarding` | Opsummering og afslutning: `POST …/onboarding/complete` med `{ skipped: false }`; »Spring over« sender `{ skipped: true }`. |
| CR-2026-12-03, 01 §5.3 | Backend: kun virksomhedsadministrator (`Permission.TENANT_UPDATE`), `Idempotency-Key`, audit i samme transaktion. |
| 05 §4.3 pkt. 7, UX-A04 | Menupunkt »Opsætningsguide« kun for TENANT_ADMIN; ruten ligger under `RequireTenantAdmin`. |
| 05 §6.3, §11.2 | Ny fælles `UnsavedChangesGuard`: advarsel ved navigation væk fra ændrede, ikke-gemte data (router-blokering og `beforeunload`). Den bruges i risikooverblik, opret kladde, rapportbranding, matrixeditor og guidens tenanttrin. |
| 05 §11.4 | Venstre navigation kollapser til drawer på smalle skærme. Knappen bruger `aria-expanded`/`aria-controls`, Escape lukker, og navigation lukker draweren. |
| 06 §6 Fase 11 exit, Gate D, 05 §10.2 | Automatiseret test: ingen hardkodet JSX-tekst eller hardkodede `aria-label`/`title`/`placeholder`/`alt` i komponenter (AST-scan med TypeScript-compileren), og alle statiske `t('…')`-nøgler findes på dansk og engelsk. |
| UX-A39 | Uændret princip: kun systemtekster lokaliseres. Testen kontrollerer, at brugerindhold (tenantnavn, katalognavne) ikke sendes gennem `t()`. |
| 05 §13.2 | Cache: tenantnavn → `tenantConfig` + `me` (topbjælkens tenantnavn). Afslutning af guiden → `tenantConfig` (row_version øges). Matrix- og katalogtrin genbruger Fase 5's invalidation. |

## 2. Tabeller og migration

- **Skriver:** `tenants.onboarding_completed_at` sættes til `now()` ved både afslutning og overspringning, og `row_version` øges af den eksisterende trigger. Desuden skrives `audit_events` og `idempotency_keys`.
- **Ingen ny migration** (head forbliver `0006`). Ingen ændring af 01–05.

## 3. Filer

- **Backend:**
  - `api/v1/tenants.py`: route `completeTenantOnboarding`.
  - `api/v1/schemas.py`: `OnboardingCompletionIn`.
  - `application/tenants.py`: `complete_onboarding`.
  - `application/audit.py`: konstanterne `tenant.onboarding_completed` og `tenant.onboarding_skipped`.
  - `infrastructure/db/repositories/tenants.py`: `mark_onboarding_completed`.
- **Backend-tests:**
  - `tests/contract/test_openapi_contract.py`: `PHASE11_OPERATIONS` og header-kontrakt.
  - `tests/integration/test_phase11_api.py`
  - `tests/unit/test_phase11_rules.py` (policy).
- **Frontend:**
  - `features/onboarding/` (`OnboardingPage.tsx`, `api.ts`, test).
  - `components/UnsavedChangesGuard.tsx`
  - `MatrixEditor.tsx` (`sections`).
  - `CatalogPage.tsx` (eksporteret indlejret variant).
  - `SideNav.tsx`, `AppShell.tsx` (drawer), `routes.tsx`.
  - `RiskDetailPage.tsx`, `CreateRiskPage.tsx`, `BrandingPage.tsx` (guard).
  - `i18n/{da,en}/common.json`, `styles/global.css`
  - `i18n/hardcoded.test.ts` (ny).
- **Docs:** denne plan, `CR-2026-12-13-fase11-ux-completion.md` og `contract-register.md` §2k.

## 4. Transaktions- og autorisationsgrænser

- `completeTenantOnboarding`:
  - Kører i én tenanttransaktion (`SET LOCAL app.tenant_id`, FORCE RLS).
  - Path-`tenantId` ≠ valgt tenant giver 404. Uden TENANT_ADMIN giver kaldet 403 (`Permission.TENANT_UPDATE`).
  - `run_idempotent` sørger for, at samme nøgle og payload returnerer det gemte svar uden ny audit. Samme nøgle med anden payload giver 409.
  - Audit skrives i samme transaktion.
- Guidens trin bruger de eksisterende endpoints og deres autorisation uændret. Frontend-gaten (`RequireTenantAdmin`, menupunkt) er kun UX.

## 5. Fortolkninger (uden kontraktændring)

- **F11-02 Afslut/spring over:**
  - Begge sætter `onboarding_completed_at = now()`; 02 har ingen separat kolonne for »sprunget over«. Forskellen fremgår af audit (`tenant.onboarding_completed` / `tenant.onboarding_skipped` med `{ "skipped": bool }`).
  - Gentagne kald (guiden er genåbnet) overskriver tidspunktet med det seneste, så »senest afsluttet« altid er korrekt.
  - Svar: `200 { "success": true }`.
- **F11-03 Trinvis gemning:**
  - Hvert trin gemmes eksplicit med sin egen knap mod sit domæne-endpoint (05 §7.22). »Næste« og »Forrige« navigerer uden at gemme.
  - Ugemte ændringer udløser `UnsavedChangesGuard`.
  - Matrixtrin 2–4 publicerer hver en ny matrixversion, når de gemmes (publiceringsdialogen fra UX-021 genbruges).
- **F11-04 Trin i URL:** `?step=1..7`, så guiden kan genåbnes på et bestemt trin. URL'en giver aldrig adgang; adgangen kontrolleres stadig af API'et.
- **F11-05 Tenantoplysninger:** kun `name` fra `TenantUpdate`. Branding har egen skærm (UX-023) og indgår ikke i ONB-005's minimum.

## 6. TODO-CONTRACT

- **F11-01 (TODO-CONTRACT): »Tilbydes ved første login« (ONB-002, 05 §7.22, §8.1 pkt. 8) kan ikke afgøres af frontend.**
  - 04 eksponerer ikke `onboarding_completed_at` eller tilsvarende: `Tenant`, `TenantSummary` og `MeContext` har intet felt, og der er ingen GET-operation for onboardingstatus.
  - Det er derfor ikke muligt at vide, om guiden allerede er afsluttet eller sprunget over.
  - **Konsekvens:** Den automatiske visning ved første login implementeres ikke. Guiden er tilgængelig via menupunktet og kan springes over og genåbnes (ONB-003/004, UX-A40).
  - **Forslag til CR:** tilføj `onboardingCompletedAt: date-time|null` (readOnly) til 04 `Tenant`.
  - **Ejer:** Produktejer.

## 7. Planlagte tests

- **Backend integration (PostgreSQL):**
  - admin → 200 `OperationResult`, valideret mod 04, `onboarding_completed_at` sat og audit `tenant.onboarding_completed`;
  - `skipped: true` → audit `tenant.onboarding_skipped`;
  - genåbnet guide → nyt tidspunkt;
  - MEMBER → 403 uden ændring;
  - fremmed tenant via path → 404;
  - manglende `Idempotency-Key` → 422;
  - ugyldig body → 422;
  - idempotent gentagelse uden ny audit, og samme nøgle med anden payload → 409;
  - `Tenant.version` øges.
- **Backend contract:** operationen er registreret med korrekt `operationId` og deklarerer `TenantHeader` og `IdempotencyKey`. Der er ingen ukendte routes.
- **Frontend:**
  - guide: fremdrift, trinnavigation og tastatur;
  - tenanttrin `PATCH` med `If-Match`, og 412 giver konfliktbesked;
  - matrixtrin viser kun den relevante sektion og publicerer;
  - katalogtrin indlejret (h2);
  - afslut/spring over sender korrekt body og `Idempotency-Key`, navigerer væk og viser toast;
  - menupunktet kun for TENANT_ADMIN;
  - ruten giver forbidden for MEMBER;
  - `UnsavedChangesGuard` blokerer navigation og tillader »Bliv« og »Forlad«;
  - drawer: `aria-expanded`, Escape og luk ved navigation;
  - hardkodede labels;
  - i18n-nøgler findes.

## 8. Kvalitetsporte

- Gate A, C og D, samt Gate E for den nye operation (cross-tenant og rolle).
- Gate B: ingen migration.
- Kommandoer jf. CLAUDE.md §5.

---

## 9. Verifikation (2026-12-13)

- **Gate A:** `scripts/verify-contracts.sh` er BESTÅET.
  - `[A2] OK` for 01–07 og lockfilen.
  - 78 entydige `operationId`.
  - Redocly 2.91.0: gyldig, 0 fejl og 25 kendte advarsler.
- **Gate B:** ingen ny migration. Head er `0006`. Integrationstestene migrerer en tom PostgreSQL 16-database via Alembic.
- **Backend:**
  - `ruff check backend`, `black --check backend` og `mypy backend/app` er rene (119 filer).
  - `pytest backend/tests` mod PostgreSQL: **831 passed**. Heraf er 9 nye integrationstests for `completeTenantOnboarding` og 2 nye contract-tilfælde (401-problem og operationsmængde/headers).
- **Frontend** (node:22-alpine via `scripts/npm-docker.sh`):
  - `lint`, `build` og `api:check` er grønne.
  - `test`: **198 passed**, før 173. De nye tests er 21 for guiden, guard og drawer samt 4 for i18n og hardkodede labels.
- **Ikke kørt:**
  - End-to-end i rigtig browser;
  - automatiseret WCAG-scanning (axe), fordi værktøjet ikke er en projektafhængighed;
  - manuel skærmlæsertest;
  - PostgreSQL 15 (kun 16);
  - GitHub Actions, fordi der ikke er nogen remote.

## 10. Afslutningsrapport (06 §7.4)

### 10.1 Ændrede filer

- **Backend (ændret):**
  - `app/api/v1/schemas.py` (`OnboardingCompletionIn`);
  - `app/api/v1/tenants.py` (route `completeTenantOnboarding`);
  - `app/application/audit.py` (2 konstanter);
  - `app/application/tenants.py` (`complete_onboarding`);
  - `app/infrastructure/db/repositories/tenants.py` (`mark_onboarding_completed`);
  - `tests/contract/test_openapi_contract.py` (`PHASE11_OPERATIONS` og 401-tilfælde).
- **Backend (ny):** `tests/integration/test_phase11_api.py`.
- **Frontend (ændret):**
  - `app/routes.tsx` (`/onboarding` under `RequireTenantAdmin`);
  - `components/AppShell.tsx` (drawer-knap);
  - `components/SideNav.tsx` (»Opsætningsguide«, drawer-props og Escape);
  - `features/catalogs/CatalogPage.tsx` (`TenantCatalogSection` og indlejret variant);
  - `features/matrix/MatrixEditor.tsx` (`sections`, `headingLevel` og guard);
  - `features/risks/CreateRiskPage.tsx`, `features/risks/RiskDetailPage.tsx` og `features/tenants/BrandingPage.tsx` (guard);
  - `i18n/da/common.json` og `i18n/en/common.json`;
  - `styles/global.css`.
- **Frontend (ny):**
  - `components/UnsavedChangesGuard.tsx`;
  - `features/onboarding/{api.ts, OnboardingPage.tsx, onboarding.test.tsx}`;
  - `i18n/hardcoded.test.ts`.
- **Docs:** denne plan, `CR-2026-12-13-fase11-ux-completion.md` (ny) og `contract-register.md` (§2k og indledning).

### 10.2 Migrations- og kontraktændringer

Der er ingen. 01–07, `CLAUDE.md` og `scripts/contract-lock.sha256` er uændrede (Gate A `[A2] OK`; tom `git diff` for kontraktdokumenterne). Den genererede klient er uændret og matcher 04 (`api:check`).

### 10.3 Afvigelser fra planen

- **Unit-test for policy:** `tests/unit/test_phase11_rules.py` er ikke oprettet. Operationen genbruger `Permission.TENANT_UPDATE`, som allerede er policy-testet i `test_policy_and_headers.py`. Rollegrænsen (403 for MEMBER) er dækket af integrationstesten.
- **Katalogtrin:** den indlejrede katalogvisning viser kun hjælpetekst og opret-knap under trinoverskriften (H2). Listeoverskriften er H3, så der ikke er nogen dobbelt titel og intet niveauspring.
- **Matrixeditor:** `headingLevel` er tilføjet (H3 i guiden) af samme grund (05 §12).

### 10.4 Åbne TODO-CONTRACT

- **`F11-01`:** automatisk tilbud ved første login (ONB-002) kræver, at 04 eksponerer onboardingstatus. Se CR-filen. Guiden er ellers fuldt leveret og kan springes over og genåbnes.
- Uændret åbne fra tidligere faser: `CP-02`, `F2-02`, `F2-03` og `F3-07` (alle Fase 12).
- Fase 12 har stadig `anonymizeTenantUser` (F4-06).

### 10.5 Hashbeskyttede dokumenter

De er uændrede, bekræftet af Gate A og `git diff`.

### 10.6 Rollback/recovery

- **Kode:** revertér fase-commit'en.
- **Database:** der er ingen migration. Allerede skrevne `audit_events` af typen `tenant.onboarding_*` er append-only og bliver stående. `tenants.onboarding_completed_at` kan blive stående, fordi intet læser den.
- **Frontend:** revert fjerner ruten og menupunktet. Der er ingen persisteret klienttilstand.

---

## 11. Tillæg: F11-01 godkendt af produktejer (2026-12-13)

- **04:** valgfrit `onboardingCompletedAt` (`date-time`, nullable, readOnly) på `Tenant`.
  - Hashen er opdateret i 06 §2.1 med provenansnote, og 06's nye hash er opdateret i `scripts/contract-lock.sha256`.
  - `TenantSummary`/`MeContext` er uændrede (se CR-filen).
- **Backend:** `TenantRecord`, `TenantConfigRepository.get` og `TenantOut` returnerer feltet. Integrationstesten validerer `getTenant` mod 04 før og efter afslutning.
- **Frontend:**
  - Klienten er regenereret (`api:generate`).
  - Ny `features/onboarding/OnboardingOffer.tsx` i `AppShell` (ONB-002).
  - `TODO-CONTRACT: F11-01` er fjernet fra `OnboardingPage.tsx`, og der er nye i18n-nøgler `onboarding.offer.*` (da/en).
  - 4 nye tests: tilbud vist og start; spring over; skjult, når guiden er afsluttet; skjult for medlem. Frontend i alt 202 passed, backend 831 passed.
- **Register og CR:** F11-01 er LØST. Der er ingen åbne TODO-CONTRACT-punkter fra Fase 11.
