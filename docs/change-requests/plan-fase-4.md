# Implementeringsplan – Fase 4: Organisation, medlemmer og administration

**Dato:** 2026-12-12
**Fase:** 4 (jf. `docs/06-implementation-guide.md` §6 »Fase 4«, §7, §9 Gate A–E)
**Status:** Plan – skrevet før kodeændringer (jf. §7.2 og §8, sidste afsnit)
**Godkendte ADR/CR ved start:** `CR-2026-12-12-fase0-closure`, `-fase1-closure`, `-fase2-matrix-trigger`, `-fase3-identity`, `ADR-0001` samt **`CR-2026-12-12-fase4-organization`** (produktejerbeslutninger F4-01, F4-03, F4-05, F4-07, godkendt 2026-12-12 før kodeændringer).
**Visuel reference:** `docs/ui-reference/` – kun visuelt hierarki, typografi, farvepalette, spacing, kort- og tabellayout (CLAUDE.md §4). Ingen felter, kolonner, statusser eller funktioner hentes derfra.

> Filnavn: Skill-skabelonen ville give et filnavn med hele promptteksten; planen er gemt som `plan-fase-4.md`.

---

## 1. Sporbarhed

| Type | ID'er | Omfang i Fase 4 |
|---|---|---|
| OpenAPI `operationId` | `listTenantMembers`, `createTenantMember`, `updateTenantMember`, `listPrograms`, `createProgram`, `getProgram`, `updateProgram`, `listProjects`, `createProject`, `getProject`, `updateProject`, `listUnitMembers`, `createUnitMember`, `updateUnitMember` (14) | Fuldt implementeret på de uændrede stier. |
| OpenAPI komponenter | `TenantMember` (+`version`, CR), `TenantMemberCreate/Update`, `UnitRef`, `Program`, `ProgramCreate/Update`, `Project`, `ProjectCreate/Update`, `UnitMember` (+`version`, CR), `UnitMemberCreate/Update`, `UnitType`, `UnitRole`, `TenantRole`, `UserSummary`, `PageMeta`, parametre `Limit`, `Cursor`, `MemberId`, `UnitType`, `UnitId`, `ProgramId`, `ProjectId`, `IdempotencyKey`, `IfMatch`, `TenantHeader` | Pydantic-DTO'er og regenereret typed klient. |
| Krav (`01`) | `ORG-005`, `ORG-006`, `ORG-007`, `ORG-010`, `ORG-011`, `ORG-012`, `ORG-013`, `IAM-002`, `IAM-003`, `IAM-004`, `IAM-005`, `IAM-006`, `IAM-009`, `IAM-010`, `IAM-011`, `IAM-013`, §21.2/§26 (én `organizational_units`-tabel), Kontraktbeslutning 2026-12-03 (unit code uforanderlig; POST kræver idempotency key) | `ORG-014` (Risk ID af enhedskode) er Fase 6. `IAM-014` (anonymisering) er allokeret til Fase 12 (F4-06). |
| UX (`05`) | `UX-003` (enhedsvalg), `UX-017` (programmer og projekter), `UX-018` (medlemmer og roller, tenant- og enhedsniveau), §3.2, §3.3, §4.1 (aktiv enhed i shell), §4.2 pkt. 6 »Medlemmer«, §4.3 pkt. 1–2, §4.4 (`/select-unit`, `/u/:unitId/dashboard`, `/u/:unitId/settings/members`, `/admin/units`, `/admin/users`), §6.1–6.6, §8.1 trin 5–6, §11.2 (`UnitSwitcher`, `PageHeader`, `PermissionGate`, `PersonPicker`, `ConfirmDialog`, `FormErrorSummary`, `UnsavedChangesGuard`), §12, §13.1–13.3 | Dashboard (UX-004) er Fase 8: `/u/:unitId/dashboard` viser kun enhedskontekst og en tom tilstand. Opsætningsguiden (UX-022) har ingen enhedstrin. |
| UX-accept | `UX-A01` (aktiv tenant **og** enhed), `UX-A02`, `UX-A03`, `UX-A04`, `UX-A35`, `UX-A36`, `UX-A39` | |
| `06` | §6 Fase 4 (regler + exit-kriterier), §7, §9 Gate A–E, §10 »Policy-tests«, »OpenAPI contract«, »Frontendkomponenter« | |
| `ADR-0001` | pkt. 1–7 | `updateTenantMember`, `updateProgram`, `updateProject`, `updateUnitMember`. |

## 2. Tabeller, constraints, triggers og migrationer

| Objekt | Brug |
|---|---|
| `users` | Tenantmedlem = profil. `status` `active`/`deactivated` (`ck_user_lifecycle`: `deactivated_at`), `anonymized` er read-only (409). `uq_users_entra_identity` → 409 ved dublet. `row_version` = `TenantMember.version`. |
| `tenant_user_roles` | Præcis én rollerække pr. medlem (`tenant_admin` eller `member`), skiftes i samme transaktion. `granted_by` = aktør. |
| `organizational_units` | Program/projekt (CP-01). `uq_unit_code` → 409. `ck_unit_parent_shape`, `validate_organizational_unit` (programrelation), deferred `trg_units_primary_admin`. `code` aldrig i UPDATE. `row_version` = `version`. |
| `unit_memberships` | PK (`tenant_id`, `unit_id`, `user_id`); `is_active`; `row_version` = `UnitMember.version`. |
| `audit_events` | Append-only, samme transaktion (IAM-010). `unit_id` sat ved enhedsoperationer. |
| `idempotency_keys` | Første brug (F4-08): 2xx-svar for POST-operationerne. |
| Migrationer | **Ingen.** Ingen ændring af 02/02b. |

Kontraktfiler: `04-api-spec.yaml` (+`version` på `TenantMember`/`UnitMember`) ved CR'en; SHA-256 genberegnes i 06 §2.1 og 06's hash i `scripts/contract-lock.sha256`; `docs/contract-register.md` §2d.

## 3. Filer

### Backend
| Fil | Formål |
|---|---|
| `app/domain/policy.py` | Nye permissions (`TENANT_MEMBERS_READ/MANAGE`, `UNIT_CREATE/UPDATE`, `UNIT_READ`, `UNIT_MEMBERS_READ/MANAGE`) med enhedsbevidst `is_allowed_for_unit`. |
| `app/domain/organization.py` | Rene regler: rolle-mapping, sidste-admin-værn, primær-admin-værn, kodevalidering. |
| `app/domain/errors.py` | + `IdempotencyKeyReusedError` (409). |
| `app/infrastructure/db/repositories/{members,units,unit_members,idempotency}.py` | Tenant-scopede repositories (kræver `TenantSession`), keyset-pagination, CAS. |
| `app/application/{pagination,idempotency,members,units,unit_members}.py` | Use cases, policy, CAS, idempotency, audit i samme transaktion. |
| `app/application/audit.py` | + handlingstyper. |
| `app/api/v1/{members,units,unit_members}.py`, `schemas.py`, `router.py`, `dependencies.py`, `main.py` | Tynde routere og DTO'er. |
| Tests | Se §5. |

### Frontend
| Fil | Formål |
|---|---|
| `src/api/generated/schema.d.ts` | Regenereret. |
| `src/styles/tokens.css`, `src/styles/global.css` | Tokens og komponentstil efter `docs/ui-reference/` (lys grå baggrund, hvide kort med 12 px radius, navy overskrifter, dæmpet skifer-tekst, tabelheader på grå flade, pill-badges). Ingen risikofarver. |
| `src/contexts/{session.ts,SessionProvider.tsx}` | Query keys for enheder/medlemmer under tenantgrenen; aktiv enhed (hint i `sessionStorage`, aldrig autoritativ). |
| `src/components/{AppShell,SideNav,UnitSwitcher,ConfirmDialog,FormErrorSummary,PersonPicker,Badge,DataTable}.tsx` | Shell med venstre navigation efter rolle (UX-A04) og aktiv enhed (UX-A01); genbrugelige komponenter. |
| `src/features/units/*` | `SelectUnitPage` (UX-003), `UnitHomePage`, `UnitsAdminPage` + formularer (UX-017), hooks. |
| `src/features/members/*` | `TenantMembersPage`, `UnitMembersPage` (UX-018), hooks. |
| `src/app/routes.tsx`, `src/i18n/{da,en}/common.json` | Routes og tekster (paritet). |
| Tests | Se §5. |

## 4. Transaktions- og autorisationsgrænser

1. **Tenantkontekst:** Alle 14 operationer bruger `TenantContextFactory` (Fase 3): én transaktion, `SET LOCAL app.tenant_id`, aktiv profil → `Principal`; use case, policy, CAS, idempotency og audit i **samme** transaktion. Fjernet/deaktiveret medlemskab afskærer straks.
2. **Policy (CR F4-05):** se CR pkt. 3. Rækkefølge: enhed findes og er synlig for kalderen (ellers 404) → tilladelse (ellers 403). `unitType` i path skal matche enhedens type (ellers 404).
3. **CAS (ADR-0001):** `UPDATE … WHERE tenant_id AND id AND row_version = :expected RETURNING row_version`; 0 rækker → 404/412 via tenant-scopet opslag. Audit skrives ikke ved 412.
4. **Idempotency (F4-08):** advisory lock → opslag → replay/409 → mutation → gem 2xx-svar, alt i samme transaktion.
5. **Værn (F4-07):** sidste aktive `TENANT_ADMIN` og primær enhedsadministrator → 409; låst med `SELECT … FOR UPDATE` på de berørte rækker for at undgå samtidighedshuller.
6. **Validering:** 04-schemaer (422); `administratorUserId`/`userId` skal være aktiv bruger i tenanten (422); `programId` skal være et program i tenanten (422); blank navn (422).

## 5. Planlagte tests

| Familie | Test |
|---|---|
| Unit | Policy-matrix pr. rolle/enhedsrolle/manglende medlemskab; organisationsregler (sidste admin, primær admin); idempotency-hash (stabil, følsom over for body/aktør); cursor-kodning. |
| Contract | Route-inventar = Fase 1–4 (20 operationer); 04 har `version` på `TenantMember`/`UnitMember`; 401 på alle nye operationer. |
| Integration (PostgreSQL) | Alle 14 operationer svar valideret mod 04; CRUD-flow; kode-dublet 409; kode uforanderlig; projekt med/uden program; programrelation til projekt → 422; roller pr. enhed (IAM-006); fjernet medlemskab afskærer straks; audit for rolle-/medlemskabsændringer (IAM-010) og ingen audit ved 403/412/422; 412 og samtidig CAS; idempotency replay/409/ny nøgle; pagination; sidste admin/primær admin 409. |
| Security | Cross-tenant via header, path og UUID'er (programmer, projekter, medlemmer) → 404 uden data; MEMBER/USER → 403 på mutationer; ikke-medlem → 404; enhedsadmin kan ikke administrere en anden enhed. |
| Frontend | UX-003 (søgning, sektioner, programtilknytning, opret-knap kun for tenantadmin, valg → enhedskontekst i shell); UX-017 (liste, opret med validering, kode-hjælpetekst, 409-feltfejl, redigér med If-Match, 412-konflikt); UX-018 (tilføj tenantbruger, skift rolle, deaktiver med bekræftelse, tilføj eksisterende bruger til enhed, fjern adgang med bekræftelse); menupunkter efter rolle; tenantskift rydder enhedscache; i18n-paritet; tokens uden hardkodede farver. |

## 6. Konflikter og TODO-CONTRACT

Se `CR-2026-12-12-fase4-organization.md`: F4-01/F4-03/F4-05/F4-07 **godkendt**; F4-02, F4-08–F4-11 fortolkninger; **F4-04** lukket som accepteret MVP-adfærd; **F4-06** allokeret til Fase 12 (produktejer 2026-12-12).

---

## 7. Afslutningsrapport (06 §7.4) – 2026-12-12

### 7.1 Ændrede filer

**Kontrakt og dokumentation (under `CR-2026-12-12-fase4-organization`)**
- Ændret: `docs/04-api-spec.yaml` (påkrævet `version` på `TenantMember` og `UnitMember`), `docs/06-implementation-guide.md` (§2.1 hash for 04 + provenans; §6 Fase 12 + `anonymizeTenantUser`), `scripts/contract-lock.sha256` (hash for 06), `docs/contract-register.md` (§2d, F4-01–F4-12).
- Nye: `docs/change-requests/CR-2026-12-12-fase4-organization.md`, `docs/change-requests/plan-fase-4.md`.

**Backend**
- Ændret: `backend/app/api/dependencies.py`, `backend/app/api/v1/router.py`, `backend/app/api/v1/schemas.py`, `backend/app/application/audit.py`, `backend/app/domain/errors.py`, `backend/app/domain/policy.py`, `backend/app/main.py`, `backend/tests/contract/test_openapi_contract.py`.
- Nye: `backend/app/api/v1/{common,members,units,unit_members}.py`, `backend/app/application/{idempotency,pagination,members,units,unit_members}.py`, `backend/app/domain/organization.py`, `backend/app/infrastructure/db/repositories/{idempotency,members,units,unit_members}.py`, `backend/tests/integration/test_phase4_api.py`, `backend/tests/unit/test_phase4_rules.py`.

**Frontend**
- Ændret: `frontend/package.json`, `frontend/package-lock.json`, `frontend/src/api/generated/schema.d.ts` (regenereret), `frontend/src/app/routes.tsx`, `frontend/src/components/{AppShell,PageHeader}.tsx`, `frontend/src/contexts/{session.ts,SessionProvider.tsx}`, `frontend/src/features/auth/session.test.tsx`, `frontend/src/i18n/{da,en}/common.json`, `frontend/src/styles/{tokens,global}.css`.
- Nye: `frontend/src/api/forms.ts`, `frontend/src/components/{Badge,ConfirmDialog,FeedbackRegion,Field,FormErrorSummary,Modal,MutationError,PersonPicker,QueryState,SideNav,UnitSwitcher}.tsx`, `frontend/src/components/{feedback,formHelpers}.ts`, `frontend/src/features/auth/RequireTenantAdmin.tsx`, `frontend/src/features/members/{api.ts,permissions.ts,RoleDialog.tsx,TenantMembersPage.tsx,UnitMembersPage.tsx}`, `frontend/src/features/units/{api.ts,useActiveUnit.ts,SelectUnitPage.tsx,StartRedirect.tsx,UnitLayout.tsx,UnitHomePage.tsx,UnitsAdminPage.tsx,UnitFormDialogs.tsx,organization.test.tsx}`.
- Slettet: `frontend/src/features/tenants/TenantHomePage.tsx` (erstattet af `StartRedirect` → UX-003).

### 7.2 Migrations- og kontraktændringer
- Ingen migration og ingen SQL-ændring. Alembic head er uændret `0004`.
- 04: `TenantMember.version` og `UnitMember.version` (påkrævet, integer) = `row_version` (F4-01). Den genererede klient er regenereret, og `api:check` er OK.
- Nye frontendafhængigheder (låst i 06 §3.1, eksakte versioner): `react-hook-form` 7.93.0, `zod` 4.6.7, `@hookform/resolvers` 7.0.15.

### 7.3 Testresultater
| Gate | Resultat |
|---|---|
| Gate A `verify-contracts.py` | BESTÅET (alle hashes, 78 operationId, `$ref`, path-parametre, CP-01–05) |
| Redocly lint `04-api-spec.yaml` | Gyldig; 25 advarsler = samme antal som baseline før Fase 4 |
| `alembic upgrade head` på tom database | OK (0001 → 0004) |
| `ruff check` / `black --check` / `mypy backend/app` | OK / OK / ingen fejl (70 filer) |
| `pytest backend/tests` uden DB | 227 passed, 120 skipped (DB-tests) |
| `pytest backend/tests` med PostgreSQL 16 | 347 passed (heraf 18 Fase 4-integrationstests) |
| `npm run lint` | OK (0 advarsler) |
| `npm run test` | 81 passed (heraf 19 nye Fase 4-tests i `organization.test.tsx`) |
| `npm run build` | OK. Vite advarer om en chunk > 500 kB (ingen code-splitting endnu); ikke en gate-fejl |
| `npm run api:check` | OK |

Ikke kørt: E2E-/browsertests (Playwright er ikke sat op i projektet), automatiseret a11y-scanning (axe) og manuel test mod rigtig Entra ID.

### 7.4 Afvigelser fra planen
- Planfilen hedder `plan-fase-4.md` og ikke skabelonens navn, som byggede på prompt-teksten.
- `TenantHomePage` er fjernet. `/` sender nu videre til senest gyldige enhed eller til `/select-unit` (UX-001 pkt. 5). Fase 3-testene er opdateret tilsvarende.
- Enhedens startside (`/u/:unitId/dashboard`) er en minimal side med tom tilstand. Dashboardet (UX-004) hører til Fase 8.
- UX-018 tenantniveau: anonymisering er udeladt (F4-06).

### 7.5 Åbne TODO-CONTRACT / åbne punkter
Ingen åbne `TODO-CONTRACT` efter produktejerens afgørelse 2026-12-12:
- **F4-04 (lukket):** accepteret MVP-adfærd uden ændring af 04. Administrator, medlemsantal og egen enhedsrolle vises ikke, og backend håndhæver autorisation med 403.
- **F4-06 (lukket):** `anonymizeTenantUser` er allokeret til Fase 12. 06 §6 og lock-hashen for 06 er opdateret.

### 7.6 Hashbeskyttede dokumenter
01, 02, 02b, 03, 05 og 07 er uændrede, og Gate A bekræfter deres hashes. 04 og 06 er ændret udelukkende under `CR-2026-12-12-fase4-organization`, og de nye hashes er registreret i 06 §2.1 hhv. `scripts/contract-lock.sha256`.

### 7.7 Rollback / recovery
- Ingen databaseændring: rollback = revert af fasens commit og derefter `npm --prefix frontend ci`. Data skrevet af Fase 4 (brugere, roller, enheder, medlemskaber, `idempotency_keys`, `audit_events`) er gyldige under den eksisterende skemaversion 0004 og kræver ingen oprydning.
- Revert genskaber 04/06/lock-hashes konsistent. Kør `scripts/verify-contracts.sh` efter en revert.
