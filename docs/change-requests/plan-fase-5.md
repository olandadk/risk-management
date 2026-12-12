# Plan – Fase 5: Kataloger og risikomatrice

Dato: 2026-12-12 · Fase: 06 §6 Fase 5 · Grundlag: 01, 02, 02b, 03, 04, 05, 06 og `CR-2026-12-12-fase5-catalogs-matrix`.

Filnavnet er `plan-fase-5.md`. Skabelonens navn ville have indeholdt hele prompt-teksten (samme praksis som i Fase 4).

Visuelle referencer (`docs/ui-reference/02–04, 07`) bruges kun til gitterlayout, akseplacering, typografi og farvetoner for 5×5-matricen. Datafelter, regler og handlinger følger udelukkende 04 og 05. Prototypens risikomarkører, scorekort og appetit-tekster hører til senere faser (dashboard, vurdering) og bygges ikke her.

## 1. Sporbarhed

| Kilde | ID'er i Fase 5 | Bevidst uden for fasen |
|---|---|---|
| Krav (`01`) | `OBJ-002`–`OBJ-004`, `OBJ-006`–`OBJ-008`, `CAT-001`–`CAT-004`, `CAT-006`, `MAT-001`–`MAT-004`, `MAT-006`, `MAT-007`, `MAT-010`–`MAT-016`, `MAT-020`, `MAT-022`, `MAT-023` (DB-niveau), `ONB-001`, `ONB-006`, `ONB-008` | `OBJ-001`/`OBJ-005`/`CAT-005` (risiko-binding, Fase 6), `CAT-007` (rapport, Fase 10), `MAT-005`/`MAT-021`/`MAT-024` (vurderinger/dashboard, Fase 6/8), `ONB-002`–`ONB-005` (guideflow, se F5-11) |
| UX (`05`) | `UX-019`, `UX-020`, `UX-021`, flow 8.9, §3.3 rettighedsmatrix, §4.2/§4.3 navigation, §4.4 routes `/admin/catalogs/:type`, `/admin/matrix`, `/u/:unitId/settings/:section`, §11.3, UX-A14, UX-A18 | UX-022 som samlet guide (F5-11) |
| API (`04`) | `listTenantObjectives`, `createTenantObjective`, `listUnitObjectives`, `createUnitObjective`, `updateObjective`, `listTenantCategories`, `createTenantCategory`, `listUnitCategories`, `createUnitCategory`, `updateCategory`, `getTenantMatrix`, `createTenantMatrixVersion`, `getEffectiveUnitMatrix`, `changeUnitMatrixMode` | `getDashboardMatrix` (Fase 8), `completeTenantOnboarding` (F5-11) |

## 2. Tabeller, constraints, triggers og migrationer

- Tabeller: `risk_objectives`, `risk_categories`, `matrix_configurations`, `matrix_versions`, `matrix_level_labels`, `matrix_cells`. Læses fra skabelonen: `product_template_*` og `tenants.template_version_id`. Desuden `users.preferred_language`, `audit_events` og `idempotency_keys`.
- Eksisterende DB-regler, der håndhæves og testes:
  - `prevent_catalog_delete` (ingen sletning);
  - `validate_category_parent` og `ck_category_parent_scope` (kun lokale kategorier har forælder, og forælderen er en tenantkategori);
  - unikke normaliserede navne pr. scope;
  - `validate_matrix_version_change` (præcis 25 celler og 10 labels ved publicering);
  - immutabilitet af publicerede versioner og deres komponenter;
  - `uq_active_*_matrix_configuration`;
  - `effective_matrix_version_id`;
  - `set_assessment_zone` (historisk farve).
- **Migration `0005` (F5-13):** retter `effective_matrix_version_id()` i 02, så en aktiv lokal matrix prioriteres. Ingen nye tabeller eller kolonner. ORM-modellerne fra Fase 2 genbruges.

## 3. Filer

### Backend
- `app/domain/policy.py`: tilladelser for kataloger og matrix (tenant- og enhedsscope).
- `app/domain/catalogs.py`, `app/domain/matrix.py` (nye): rene regler. Matrixvalidering kræver præcis niveau 1–5 pr. akse og præcis de 25 unikke (P, I)-par; score = P×I udelukkende som visning.
- `app/infrastructure/db/repositories/catalogs.py`, `matrix.py`, `templates.py` (nye).
- `app/application/catalogs.py`, `matrix.py`, `tenant_defaults.py` (nye). `tenant_defaults.py` er den lazy instantiering fra skabelonen (F5-01).
- `app/application/audit.py`: nye handlingstyper.
- `app/api/v1/catalogs.py`, `matrix.py` (nye), `schemas.py`, `router.py`, `dependencies.py`, `main.py`.
- Tests: `tests/unit/test_phase5_rules.py`, `tests/integration/test_phase5_api.py` og en udvidelse af `tests/contract/test_openapi_contract.py`.

### Frontend
- `src/features/catalogs/`: api-hooks, `CatalogPage` (fælles og lokal, UX-019/UX-020) og dialoger.
- `src/features/matrix/`:
  - api-hooks og `MatrixGrid` (read-only 5×5 med akser og `P×I`/score/zonetekst);
  - `MatrixEditor` (labels og beskrivelser + farvevalg pr. celle via select, tastaturbetjent);
  - `PublishMatrixDialog` (05 §7.21) og siderne `TenantMatrixPage`/`UnitMatrixPage` (flow 8.9).
- `src/styles/zones.css` (ny): præsentationsmapping zone → farve (05 §11.3). `tokens.test.ts` justeres (F5-12).
- Routes, `SideNav` (§4.2/§4.3), i18n da/en og tests.

## 4. Transaktions- og autorisationsgrænser

- Alle operationer kører i én tenanttransaktion via `TenantContextFactory` (`SET LOCAL app.tenant_id`, FORCE RLS). Repositories modtager altid valideret tenantkontekst.
- **Læsning (F5-04):**
  - Tenantkataloger og tenantmatrix: alle aktive tenantmedlemmer, da de bruges af risikoformularer (OBJ-003, CAT-002).
  - Enhedslister og effektiv enhedsmatrix: kun synlige enheder efter F4-05; ellers 404.
- **Skrivning (05 §3.3, MAT-016):**
  - Tenantkataloger og standardmatrix: kun TENANT_ADMIN (ellers 403).
  - Lokale kataloger og lokal matrix: TENANT_ADMIN eller enhedens aktive UNIT_ADMIN (ellers 403). Kræver først, at enheden er synlig (ellers 404).
- `updateObjective`/`updateCategory`: elementets scope afgør tilladelsen. Et lokalt element i en usynlig enhed giver 404.
- POST bruger `Idempotency-Key` (F4-08). PATCH bruger `If-Match`/`row_version` CAS (ADR-0001). Audit skrives i samme transaktion. 412 skrives ikke i audit.

## 5. Planlagte tests

- **Unit:** matrixvalidering (manglende, dublerede og ugyldige niveauer og celler, blanke labels); score = P×I for alle 25 celler; policy-matrix; zone ↔ farve-mapping.
- **Integration (PostgreSQL, runtime-rolle):**
  - lazy instantiering af en ny tenant, idempotent og samtidig;
  - alle 25 celler fra skabelonen svarer til 01 §10.1.1;
  - kategorinavne på opretterens sprog;
  - CRUD for kataloger med 409 ved dublet, deaktivering og ingen sletning;
  - lokal kategori med tenantforælder og 422 ved ugyldig forælder;
  - 403/404-matrix inkl. cross-tenant;
  - ny tenantversion med versionsnummer +1, hvor gamle versioner er uændrede;
  - enhed arver dynamisk → lokal kopi → ny lokal version → retur til standard (F5-03, 409-grene);
  - historisk vurdering bevarer zone og matrixversion efter ny publicering (exit-kriterium);
  - If-Match/412 og idempotency-replay;
  - alle svar valideret mod 04.
- **Contract:** implementerede operationer = Fase 1–5; 401 for alle nye operationer.
- **Frontend (Vitest):**
  - matrixgrid viser 25 celler med tekstlabel og score;
  - farven kommer fra data (ændret API-farve ændrer cellen);
  - editor kan betjenes med tastatur;
  - publiceringsdialog med de fire udsagn;
  - lokal kopi og retur;
  - katalog-CRUD, deaktivering og 409;
  - rollegating.

## 6. Konflikter og afklaringer

Se `CR-2026-12-12-fase5-catalogs-matrix.md`: F5-01–F5-03 og F5-13 er godkendt af produktejeren 2026-12-12. Øvrige punkter er fortolkninger.

## 7. Afslutningsrapport (06 §7.4) – 2026-12-12

### 7.1 Ændrede filer

**Kontrakt og dokumentation (under `CR-2026-12-12-fase5-catalogs-matrix`)**
- Ændret: `docs/02-database-schema.sql` (F5-13: `effective_matrix_version_id()` sorterer på `mc.unit_id IS NOT NULL`), `docs/06-implementation-guide.md` (§2.1 hash for 02 + provenans; §6 Fase 11 + UX-022/`completeTenantOnboarding`), `scripts/contract-lock.sha256` (hash for 06), `docs/contract-register.md` (§2e, F5-01–F5-13).
- Nye: `docs/change-requests/CR-2026-12-12-fase5-catalogs-matrix.md`, `docs/change-requests/plan-fase-5.md`.

**Backend**
- Ændret: `backend/app/api/dependencies.py`, `backend/app/api/v1/{router,schemas}.py`, `backend/app/application/audit.py`, `backend/app/domain/policy.py`, `backend/app/main.py`, `backend/tests/contract/{test_migration_contract,test_openapi_contract}.py`, `backend/tests/integration/{conftest,test_migration_baseline,test_phase4_api}.py` (`api`-fixturen er flyttet til `conftest.py`, så Fase 4- og Fase 5-tests deler den).
- Nye: `backend/app/api/v1/{catalogs,matrix}.py`, `backend/app/application/{catalogs,matrix,tenant_defaults}.py`, `backend/app/domain/{catalogs,matrix}.py`, `backend/app/infrastructure/db/repositories/{catalogs,matrix,templates}.py`, `backend/migrations/sql/0005_fix_effective_matrix_version.sql`, `backend/migrations/versions/20261212_0005_fix_effective_matrix_version.py`, `backend/tests/integration/test_phase5_api.py`, `backend/tests/unit/test_phase5_rules.py`.

**Frontend**
- Ændret: `frontend/src/app/routes.tsx`, `frontend/src/components/SideNav.tsx`, `frontend/src/contexts/session.ts` (query keys), `frontend/src/i18n/{da,en}/common.json`, `frontend/src/main.tsx`, `frontend/src/styles/{global.css,tokens.test.ts}`.
- Nye: `frontend/src/features/catalogs/{api.ts,CatalogDialogs.tsx,CatalogPage.tsx,catalogs.test.tsx}`, `frontend/src/features/matrix/{api.ts,helpers.ts,MatrixGrid.tsx,MatrixEditor.tsx,MatrixPages.tsx,matrix.test.tsx}`, `frontend/src/styles/zones.css`.

### 7.2 Migrations- og kontraktændringer
- **Alembic `0005`** (`down_revision 0004`): `CREATE OR REPLACE FUNCTION risk_management.effective_matrix_version_id` fra en frosset SQL-fil med SHA-256-kontrol. Downgrade genskaber baseline-funktionen fra `0001`. Ingen tabeller, kolonner eller data ændres.
- 02 er ændret under CR'en (F5-13), og den nye hash er registreret i 06 §2.1. Kontrakttesten bekræfter, at 02 = baseline + revision 0003–0005.
- 04 er uændret. Den genererede klient er uændret, og `api:check` er OK. Ingen nye frontend- eller backendafhængigheder.

### 7.3 Testresultater
| Gate | Resultat |
|---|---|
| Gate A `verify-contracts.py` | BESTÅET (alle hashes, 78 operationId, `$ref`, path-parametre, CP-01–05) |
| Redocly lint `04-api-spec.yaml` | Gyldig; 25 advarsler = samme antal som baseline |
| `alembic upgrade head` på tom database | OK (0001 → 0005). Desuden `downgrade 0004` → `upgrade head` OK |
| `ruff check` / `black --check` / `mypy backend/app` | OK / OK / ingen fejl (80 filer) |
| `pytest backend/tests` uden DB | 328 passed, 131 skipped (DB-tests) |
| `pytest backend/tests` med PostgreSQL 16 | 459 passed. Heraf 10 Fase 5-API-tests, 45 Fase 5-unit-tests og upgrade/downgrade-test for 0005 |
| `npm run lint` | OK (0 advarsler) |
| `npm run test` | 95 passed (heraf 14 nye: 6 matrix, 6 kataloger, 2 zone/score-regler i `tokens.test.ts`) |
| `npm run build` | OK. Vite advarer fortsat om en chunk > 500 kB; ikke en gate-fejl |
| `npm run api:check` | OK |

Fase 5-integrationstestene dækker:
- lazy instantiering (samtidige kald, 25 skabelonceller, sprog);
- CRUD, 409, 412, 403/404 og cross-tenant 404;
- forælderregler (422);
- ny tenantversion = +1, og ældre versioner er uændrede;
- matrixvalidering (422) og idempotency-replay;
- enhedsflowet arv → kopi → ny lokal version → retur → 409-grene → ny kopi;
- exit-kriteriet: en gemt vurderings zone og matrixversion er uændrede efter ny publicering;
- F5-13: en vurdering i en enhed med lokal matrix bruger den lokale version.

Alle svar valideres mod 04.

Ikke kørt:
- E2E-/browsertests (Playwright er ikke sat op);
- automatiseret a11y-scanning (axe);
- visuel kontrol i browser mod rigtig Entra ID.

Zonefarvernes kontrast er beregnet: tekst mod baggrund 4,83–8,9:1, alle ≥ 4,5:1.

### 7.4 Afvigelser fra planen
- Delte hjælpere er lagt i `features/matrix/helpers.ts`. `PublishMatrixDialog` ligger i `MatrixEditor.tsx`, og siderne ligger samlet i `MatrixPages.tsx`.
- Flow 8.9 pkt. 6 (preview af ændrede aktuelle farver på risici) er udeladt, fordi API'et ikke leverer det (»hvis API'et leverer dette«). Editoren viser i stedet en liste over ændrede celler og niveauer.
- Enhedssiderne viser fælles elementer read-only, også for virksomhedsadministratorer. Fælles elementer redigeres under `/admin/catalogs/:type`.
- Menupunkterne under Enhedsadministration vises kun for administratorer (05 §4.2). Ruterne kan stadig åbnes af alle enhedsmedlemmer read-only, fordi API'et tillader læsning (F5-04). Om brugeren er enhedsadministrator, afgøres med samme F4-04-tilnærmelse som i Fase 4.

### 7.5 Åbne TODO-CONTRACT / åbne punkter
Ingen åbne `TODO-CONTRACT` efter produktejerens afgørelse 2026-12-12:
- **F5-11 (lukket):** UX-022-opsætningsguiden og `completeTenantOnboarding` er allokeret til Fase 11. 06 §6 Fase 11 og lock-hashen for 06 er opdateret under `CR-2026-12-12-fase5-catalogs-matrix`; registret §2e er opdateret.

### 7.6 Hashbeskyttede dokumenter
01, 02b, 03, 04, 05 og 07 er uændrede, og Gate A bekræfter deres hashes. 02 og 06 er ændret udelukkende under `CR-2026-12-12-fase5-catalogs-matrix`, og de nye hashes er registreret i 06 §2.1 hhv. `scripts/contract-lock.sha256`.

### 7.7 Rollback / recovery
1. Kør først `alembic -c backend/alembic.ini downgrade 0004`. Det genskaber baseline-funktionen; ingen data ændres.
2. Revert derefter fasens commit. Revert genskaber 02/06/lock-hashes konsistent; kør `scripts/verify-contracts.sh` bagefter.

Data skrevet af Fase 5 er gyldige under skemaversion 0004 og kræver ingen oprydning: instantierede matricer og kataloger, lokale konfigurationer og versioner, `audit_events` og `idempotency_keys`. Bemærk, at en lokal matrix efter downgrade igen bliver overskygget af tenantmatricen (den oprindelige F5-13-fejl).
