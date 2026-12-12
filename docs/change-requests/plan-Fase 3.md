# Implementeringsplan – Fase 3: Identitet, tenantkontekst og autorisationskerne

**Dato:** 2026-12-12
**Fase:** 3 (jf. `docs/06-implementation-guide.md` §6 »Fase 3«, §7, §9 Gate C/D/E)
**Status:** Plan – skrevet før kodeændringer (jf. §7.2 og §8, sidste afsnit)
**Godkendte ADR/CR ved start:** `CR-2026-12-12-fase0-closure`, `CR-2026-12-12-fase1-closure`, `CR-2026-12-12-fase2-matrix-trigger`, `ADR-0001` (CP-03), samt **`CR-2026-12-12-fase3-identity`** (produktejerbeslutninger F3-01–F3-04, godkendt 2026-12-12 før planen; se §6).
**Flyttede runtime-stopkriterier (07):** F-001 `GET /me`-delen (0/1/flere tenants, deaktiverede brugere, forfalskede identiteter), cross-tenant på API-niveau (Gate E), CAS via HTTP (`ADR-0001` pkt. 5–7).

---

## 1. Sporbarhed

| Type | ID'er | Omfang i Fase 3 |
|---|---|---|
| OpenAPI `operationId` | `getMe`, `updateMyPreferences`, `getTenant`, `updateTenant` | Fuldt implementeret på de uændrede stier `/me`, `/me/preferences`, `/tenants/{tenantId}` (GET/PATCH). Produktejerens »`GET /tenant`/`PATCH /tenant`« læses som `getTenant`/`updateTenant` på kontraktstien. |
| OpenAPI komponenter | `MeContext`, `UserSummary`, `TenantSummary`, `UserPreferencesUpdate`, `Tenant`, `TenantUpdate`, `Branding`, `TenantRole`, `Language`, `parameters.TenantHeader`, `TenantId`, `IfMatch`, `securitySchemes.entraBearer`, `responses.*` | Request-/response-DTO'er (Pydantic) og typed klient. |
| Krav (`01`) | `ORG-004`, `ORG-005`, `ORG-006`, `ORG-007`, `IAM-001`, `IAM-002`, `IAM-009`, `IAM-011`, `IAM-012`, `IAM-013` (deaktiveret profil afskæres), `IAM-015` (konfigurerbar app-registrering), `I18N-002`, `I18N-003`, `ONB-005` (tenantoplysninger – kun API), §23.1, §25 (branding: logo + primærfarve) | `IAM-010` (audit af rolle-/medlemskabsændringer) hører til Fase 4; Fase 3 auditlogger `updateTenant`. |
| Arkitektur (`03`) | »Binding decisions« (Entra PKCE, Bearer, `X-Tenant-ID` som selector), »Initial identity resolution« 1–5, »Domain and data« (`tenants.row_version` CAS), »Security and operations« | |
| UX (`05`) | `UX-001`, `UX-002`, §4.1 global app-shell (aktiv tenant, brugermenu med log ud, sprogskifter), §3.2, §6.2, §6.5 (412-tekst), §10.2 (gem sprog i profil), §12 pkt. 1, 2, 10, §13.1–13.3, §15, flow 8.1 trin 1–4 | `UX-003` (enhedsvalg) er Fase 4: efter tenantvalg vises tenantens startside med tom tilstand »Intet program eller projekt valgt«. `UX-022`/`UX-023` (UI for `updateTenant`) er senere faser. |
| UX-accept | `UX-A01` (aktiv tenant synlig; enhed fra Fase 4), `UX-A02`, `UX-A03`, `UX-A39` (+ gemt i profil) | |
| `06` | §3.2, §6 Fase 3, §9 Gate C, D, E, §10 »Policy-tests« og »OpenAPI contract« | |
| `ADR-0001` | pkt. 1–7 | `updateTenant` er første `If-Match`-operation. |

## 2. Tabeller, funktioner, triggers og migrationer

| Objekt | Ændring |
|---|---|
| `resolve_identity_tenants(uuid, uuid)` | **F3-01:** Returnerer desuden `display_name`, `email`, `preferred_language`. Returtypen ændres → `DROP FUNCTION` + `CREATE FUNCTION` i ny revision; ejer `risk_identity_definer`, `EXECUTE` kun til `risk_identity_resolver` (gen-tildeles). Stadig kun aktive profiler i aktive tenants. |
| `update_identity_preferred_language(uuid, uuid, preferred_language)` | **F3-02 (ny):** `SECURITY DEFINER`, `SET search_path = risk_management, pg_temp`, ejet af `risk_identity_definer`, `EXECUTE` kun til `risk_identity_resolver`. Sætter `preferred_language` på alle aktive `users`-rækker i aktive tenants for samme `(entra_tenant_id, entra_object_id)`; returnerer antal ændrede rækker. |
| Grants | `risk_identity_definer` får kolonneprivilegiet `UPDATE (preferred_language) ON users` (intet andet). `risk_identity_resolver` får fortsat **ingen** tabelprivilegier. `EXECUTE` på begge funktioner tilbagekaldes fra `PUBLIC` og `risk_app`. |
| Alembic | Ny revision **`0004`** (`20261212_0004_identity_profile_resolution.py`) kører frosset `migrations/sql/0004_identity_profile_resolution.sql` (hash-låst). `0001`–`0003` er uændrede. Downgrade `0004 → 0003` gendanner den gamle resolver fra frosset `0001` og grants fra `0002` og dropper den nye funktion. |
| Brugte tabeller (uændrede) | `tenants` (`row_version` CAS, `name`, `status`, `entra_directory_id`), `tenant_branding` (upsert), `users`, `tenant_user_roles`, `unit_memberships` (aktive medlemskaber i request-kontekst), `audit_events` (append-only). Triggers `bump_row_version`, `set_updated_at`, `prevent_row_mutation` (audit) og RLS uændrede. |

Kontraktfiler: `02-database-schema.sql` (resolverblokken), `02b-database-roles.sql` (grants for den nye funktion) og `04-api-spec.yaml` (`403` på `getMe`) opdateres ved CR'en; SHA-256 genberegnes i 06 §2.1, og 06's egen hash i `scripts/contract-lock.sha256`.

## 3. Filer

### Backend
| Fil | Formål |
|---|---|
| `pyproject.toml`, `uv.lock` | + `pyjwt[crypto]` (RS256-validering, JWKS). |
| `app/core/config.py` | Entra-indstillinger (audience, JWKS-URL, issuer-skabelon, påkrævet scope, valgfri tid-allowlist, leeway) og `identity_resolver_database_url`. |
| `app/infrastructure/auth/entra.py` | `EntraTokenValidator`: kun RS256, signatur via JWKS (`kid`), `exp`/`nbf`/`iat`, `aud`, `iss` = skabelon med tokenets `tid`, `tid`/`oid` som UUID, scope `access_as_user`. JWKS-opslag i tråd (ikke-blokerende), cache. |
| `app/domain/identity.py` | `EntraIdentity` (tid, oid). Ingen e-mail/UPN som nøgle. |
| `app/domain/policy.py` | Central policy: `Principal` (bruger, tenant, tenantroller, aktive enhedsroller) og `Permission` (`TENANT_READ`, `TENANT_UPDATE`); `require()` → `AccessDeniedError`. |
| `app/domain/errors.py` | + `AccessDeniedError`, `NoActiveProfileError`. |
| `app/infrastructure/db/identity.py` | Udvidet resolver-DTO + `update_identity_preferred_language`. Sortering `tenant_name, user_id` (F3-02). |
| `app/infrastructure/db/tenant_session.py` | + `selected_tenant_transaction`: transaktion med kandidat-tenant; `TenantSession` udleveres først efter valideret medlemskab. |
| `app/infrastructure/db/repositories/{membership,tenants,audit}.py` | Medlemskabsopslag (profil + roller + aktive enhedsmedlemskaber), tenant + branding (læs, CAS, upsert), audit-insert. Alle kræver `TenantSession`. |
| `app/application/identity.py` | `IdentityService`: `get_me`, `update_my_preferences` (kun resolver-engine). |
| `app/application/tenant_context.py` | `TenantContextFactory`: validerer `X-Tenant-ID` mod medlemskab i samme transaktion som use casen → `RequestContext`. |
| `app/application/tenants.py` | `TenantService.get_tenant` / `update_tenant` (policy, CAS jf. ADR-0001, branding, audit i samme transaktion). |
| `app/application/audit.py` | Fælles audit-skriver (korrelations-ID). |
| `app/api/auth.py` | Bearer-dependency → 401 med `WWW-Authenticate: Bearer`; token logges aldrig. |
| `app/api/headers.py` | `If-Match`- og `X-Tenant-ID`-parsing (ADR-0001 pkt. 3). |
| `app/api/problem.py` | `ProblemError` med headers; `DomainError` → Problem (404/403/409/412/422); kode `NO_ACTIVE_PROFILE` (CR). |
| `app/api/v1/{identity,tenants,schemas}.py`, `router.py`, `dependencies.py`, `main.py` | Tynde routere og DTO'er (camelCase), wiring af engines/services. |
| `migrations/versions/20261212_0004_identity_profile_resolution.py`, `migrations/sql/0004_identity_profile_resolution.sql` | Se §2. |
| `.env.example` | Nye variabler uden secrets. |

### Frontend
| Fil | Formål |
|---|---|
| `package.json`, `package-lock.json` | + `@azure/msal-browser`. |
| `src/api/generated/schema.d.ts` | Regenereret (403 på `getMe`). |
| `src/api/client.ts` | Middleware: `Authorization: Bearer`, `Idempotency-Key` (UUID v4) på POST hvis ikke sat, `ifMatch(version)`-hjælper. |
| `src/auth/{authService,msalAuthService}.ts` | Auth-abstraktion; MSAL (Authorization Code + PKCE, `sessionStorage`-cache, redirect `/auth/callback`); konfiguration via `VITE_ENTRA_*`. |
| `src/app/services.tsx` | Context for API-klient og auth (injicerbar i tests). |
| `src/contexts/session.tsx` | `getMe`, aktiv tenant (kun selector), tenantskift/logout rydder tenantfølsom cache, profilsprog. |
| `src/features/auth/{LoginPage,AuthCallbackPage,NoProfileState}.tsx` | `UX-001`. |
| `src/features/tenants/{SelectTenantPage,TenantHomePage}.tsx` | `UX-002` + tenantstartside (`getTenant`). |
| `src/app/{routes,RequireSession}.tsx`, `src/components/{AppShell,LanguageSwitcher,UserMenu}.tsx` | Guards, shell med aktiv tenant, brugermenu (log ud, skift virksomhed), sprogskift gemt via `updateMyPreferences`. |
| `src/i18n/{da,en}/common.json` | Nye tekster (paritet). |
| Tests (`*.test.ts(x)`) | Se §5. |

### Dokumentation
`docs/change-requests/CR-2026-12-12-fase3-identity.md`, `docs/contract-register.md` (§2c: F3-01–F3-05), `docs/02-database-schema.sql`, `docs/02b-database-roles.sql`, `docs/04-api-spec.yaml`, `docs/06-implementation-guide.md` (§2.1 hashes + provenance), `scripts/contract-lock.sha256`.

## 4. Transaktions- og autorisationsgrænser

1. **Token:** Hvert ikke-health-endpoint kræver gyldigt Entra access token (Gate E). Mangler/ugyldigt → `401` + `WWW-Authenticate: Bearer`. Mangler auth-konfiguration → fejler lukket (`401`). Identitetsnøgle = (`tid`, `oid`); e-mail/UPN bruges aldrig.
2. **Tenantless (`getMe`, `updateMyPreferences`):** Udelukkende resolver-engine (`risk_identity_resolver`), én transaktion. `updateMyPreferences` kalder opdateringsfunktionen og resolveren i samme transaktion. 0 aktive profiler → `403 NO_ACTIVE_PROFILE` (`getMe`, F3-03).
3. **Tenant-scoped (`getTenant`, `updateTenant`):** Runtime-engine (`risk_app`). Én eksplicit transaktion: `set_config('app.tenant_id', <X-Tenant-ID>, true)` → opslag af aktiv profil for (tid, oid) i aktiv tenant + roller + aktive enhedsmedlemskaber → ingen profil ⇒ `404` (rollback). Path-`tenantId` ≠ valideret tenant ⇒ `404`. Først derefter konstrueres `TenantScope`/`RequestContext`, policy kontrolleres, og use casen kører i **samme** transaktion (fjernet/deaktiveret medlemskab afskærer straks).
4. **Policy (F3-04):** `getTenant` = alle aktive medlemmer; `updateTenant` = kun `TENANT_ADMIN`, ellers `403`.
5. **CAS (ADR-0001):** `UPDATE tenants … WHERE id = :tenant AND row_version = :expected RETURNING row_version`; 0 rækker → tenant-scopet opslag skelner `404`/`412`. Branding upsertes i samme transaktion; `version` = `tenants.row_version`. Audit (`tenant.updated`, før/efter) i samme transaktion; ingen audit ved `412`.
6. **Validering:** `If-Match` heltal ≥ 1, evt. citeret; andet → `422`. `branding.primaryColor: null` → `422` (F3-04). `logoUrl` skal være `https://` (02 `ck_branding_logo_url`) → `422`. `name` kun whitespace → `422`.

## 5. Planlagte tests

| Familie | Test |
|---|---|
| Unit (backend) | Tokenvalidator: gyldigt token; `alg` none/HS256; forkert signatur/ukendt `kid`; udløbet; fremtidig `nbf`; forkert `aud`; `iss` ≠ `tid`; manglende/ikke-UUID `tid`/`oid`; manglende scope; tid-allowlist. `If-Match`-parsing. Policy-matrix (admin/member, ukendt). `MeContext`-mapping (sortering, rollemapping). Domænefejl → Problem. |
| Contract | Route-inventar = 6 operationer med korrekt metode/path/`operationId`; svar (`MeContext`, `Tenant`, `Problem`) valideres mod 04-schemas; alle returnerede statuskoder er deklareret for operationen (dokumenterede undtagelser: §6 F3-05/F3-06). |
| Security | 401 uden/forkert Bearer; token og `Authorization` optræder ikke i logs; e-mail-claim ignoreres som nøgle; manipuleret `X-Tenant-ID`, path-`tenantId` og tilfældige UUID'er giver `404` uden data; `MEMBER` → `403` på `updateTenant`; resolver-rollen kan ikke læse tabeller og `risk_app` kan ikke kalde identitetsfunktionerne. |
| Integration (PostgreSQL) | `getMe` med 0/1/flere tenants, deaktiveret profil, suspenderet tenant, forfalsket identitet (andet `tid`); `updateMyPreferences` synkroniserer alle aktive profiler og intet andet; `getTenant`/`updateTenant` (version+1, branding-upsert, audit i samme transaktion, `412` uden audit, cross-tenant `404` ikke `412`, to samtidige opdateringer → én `200`, én `412`); migration `0003 → 0004` på eksisterende database; funktionsdefinitioner i databasen = 02; ejerskab/grants. |
| Contract (migration) | `0001`–`0003` uændrede; `02` = baseline + `0003`-funktion + `0004`-resolverblok; `02b` = frosset `0002` + `0004`-grantblok; lineær kæde `0001→0004`. |
| Frontend | Klient: Bearer, `Idempotency-Key` kun på POST, `ifMatch`. Login-side uden passwordfelter; callback; `403 NO_ACTIVE_PROFILE` → kontakt administrator; én profil → automatisk valg; flere → tenantvalg med rolle; tenantskift og logout rydder tenantcache; profilsprog anvendes ved indlæsning; sprogskift kalder `updateMyPreferences` og opdaterer `<html lang>`; aktiv tenant vises i shell; i18n-paritet. |

## 6. Konflikter og TODO-CONTRACT

| ID | Observation | Håndtering |
|---|---|---|
| `F3-01` | `MeContext` kræver `displayName`/`preferredLanguage`, som `resolve_identity_tenants` ikke returnerede. | **Godkendt** (CR-2026-12-12-fase3-identity pkt. 1): resolveren udvides (migration 0004). |
| `F3-02` | Én `MeContext.user` vs. én profil pr. tenant; `updateMyPreferences` er tenantless. | **Godkendt** (pkt. 2): primær profil = første efter `tenant_name ASC, user_id ASC`; sprog synkroniseres via ny SECURITY DEFINER-funktion. |
| `F3-03` | Ingen aktiv profil kan ikke udtrykkes i `MeContext`. | **Godkendt** (pkt. 3): `403` på `getMe`, `code: NO_ACTIVE_PROFILE`. |
| `F3-04` | Læseadgang til tenant og `primaryColor: null` mod `NOT NULL`. | **Godkendt** (pkt. 4). |
| `F3-05` | `updateMyPreferences` deklarerer ikke `403`, men identiteten kan have mistet sin sidste profil mellem `getMe` og opdateringen. | **TODO-CONTRACT (ikke-blokerende):** returnerer samme `403 NO_ACTIVE_PROFILE` som `getMe` (markeret i koden). Produktejer bedes bekræfte og tilføje `403` i 04. |
| `F3-06` | `getTenant` deklarerer ikke `422`, men et manglende eller syntaktisk ugyldigt `X-Tenant-ID` (påkrævet, `format: uuid`) er en request-valideringsfejl. | Observation: fælles framework-validering giver `422` (som i Fase 1). Velformet, men fremmed/ukendt tenant → `404`. |
| Audit-handlingstype | `audit_events.action_type` er fri tekst uden katalog i kontrakten. | Konvention `<objekt>.<handling>` (`tenant.updated`), samlet ét sted. Ingen audit for sprogpræference (tenantless, ikke forretningsdata; `IAM-010` omfatter roller/medlemskaber). |

---

## 7. Afslutningsrapport (06 §7.4) – 2026-12-12

### 7.1 Ændrede/oprettede filer
- **Kontrakter (godkendt ved `CR-2026-12-12-fase3-identity`):** `docs/02-database-schema.sql`, `docs/02b-database-roles.sql`, `docs/04-api-spec.yaml`, `docs/06-implementation-guide.md` (§2.1 hashes + provenance), `scripts/contract-lock.sha256`, `docs/contract-register.md` (§2c), ny `docs/change-requests/CR-2026-12-12-fase3-identity.md`, denne plan.
- **Migration:** ny `backend/migrations/versions/20261212_0004_identity_profile_resolution.py` + frosset `backend/migrations/sql/0004_identity_profile_resolution.sql` (SHA-256 `011e4bdf…599a9643`). `backend/migrations/env.py`: `fileConfig(…, disable_existing_loggers=False)`.
- **Backend – ændret:** `pyproject.toml`/`uv.lock` (+ `pyjwt[crypto]`), `.env.example`, `app/main.py`, `app/core/config.py`, `app/api/{dependencies,problem}.py`, `app/api/v1/router.py`, `app/domain/errors.py`, `app/infrastructure/db/{identity,tenant_session}.py`.
- **Backend – oprettet:** `app/api/{auth,headers}.py`, `app/api/v1/{identity,tenants,schemas}.py`, `app/application/{audit,identity,tenant_context,tenants}.py`, `app/domain/{identity,policy}.py`, `app/infrastructure/auth/{__init__,entra}.py`, `app/infrastructure/db/repositories/{__init__,membership,tenants,audit}.py`.
- **Backend – tests:** ny `tests/tokens.py`, `tests/unit/{test_entra_token_validator,test_policy_and_headers}.py`, `tests/security/test_phase3_auth_security.py`, `tests/integration/test_phase3_api.py`; ændret `tests/contract/{test_migration_contract,test_openapi_contract}.py`, `tests/integration/{test_identity_resolver,test_migration_baseline}.py`.
- **Frontend – ændret:** `package.json`/`package-lock.json` (+ `@azure/msal-browser` 5.31.2), `src/api/generated/schema.d.ts` (regenereret), `src/api/client.ts`, `src/app/{App,providers,routes}.tsx`, `src/components/{AppShell,LanguageSwitcher}.tsx`, `src/i18n/{da,en}/common.json`, `src/main.tsx`, `src/styles/global.css`, `src/test/render.tsx`, `src/app/routes.test.tsx`. **Slettet:** `src/app/StartPage.tsx`.
- **Frontend – oprettet:** `src/vite-env.d.ts`, `src/auth/{authService,msalAuthService}.ts`, `src/app/services.ts`, `src/contexts/{session.ts,SessionProvider.tsx}`, `src/components/{TenantContextBadge,UserMenu}.tsx`, `src/features/auth/{LoginPage,AuthCallbackPage,NoProfileState,RequireSession}.tsx`, `src/features/tenants/{SelectTenantPage,TenantHomePage}.tsx`, `src/features/tenants/useTenantConfig.ts`, `src/test/fakes.ts`, `src/api/client.test.ts`, `src/features/auth/session.test.tsx`.

### 7.2 Migrations- og kontraktændringer
- Alembic `0004`: `DROP`/`CREATE` af `resolve_identity_tenants` (+ `display_name`, `email`, `preferred_language`), ny `update_identity_preferred_language`, kolonnegrant `UPDATE (preferred_language) ON users` til `risk_identity_definer`, ejerskab/EXECUTE som 02b. Downgrade `0004 → 0003` implementeret og testet. `0001`–`0003` uændrede.
- 04: `'403': Forbidden` på `getMe` (+ beskrivelse). Ingen schemas, paths eller enums ændret.
- Nye manifest-hashes: 02 `85853baf…fa825fb8`, 02b `ebcfb24a…e5dfa1ed`, 04 `c360babc…fb0b63d9`; 06 (lockfil) `94342f73…afe736a1`.
- `Problem.code`-katalog: `NO_ACTIVE_PROFILE` (CR).

### 7.3 Testresultater
| Kontrol | Resultat |
|---|---|
| `scripts/verify-contracts.py` (Gate A) | BESTÅET – alle 8 hashlåste dokumenter OK, 78 entydige `operationId`, `$ref`, path-parametre, CP-01–05 |
| `npx @redocly/cli lint docs/04-api-spec.yaml` (Docker, Redocly 2.91.0) | Gyldig; 0 fejl, 25 eksisterende advarsler |
| `pytest scripts/tests` | 16 passed |
| `ruff check backend` / `black --check backend` / `mypy backend/app` (strict) | Bestået / bestået / 0 fejl i 56 filer |
| `pytest backend/tests` mod PostgreSQL 16 | **253 passed** (heraf 29 Fase 3-API-integrationstests, 10 resolver-, 5 nye migrationstests) |
| `pytest backend/tests` uden database | 151 passed, 102 skipped |
| `alembic -c backend/alembic.ini upgrade head` på tom PostgreSQL 16 | `0001 → 0002 → 0003 → 0004`; 38 tabeller; begge identitetsfunktioner ejet af `risk_identity_definer`; gentaget upgrade no-op |
| `npm ci` / `run api:check` / `run lint` / `run test` / `run build` (node:22-alpine) | Bestået; **62 tests** i 8 filer; build OK (advarsel: bundle 710 kB pga. MSAL) |
| `docker build backend` + røgtest | UID 10001; `GET /api/v1/me` uden token → `401` Problem med `WWW-Authenticate: Bearer` |

Gate C/D/E-dækning: routes = 04 (metode/path/`operationId`); alle svar valideret mod 04-schemas, og statuskoder er deklareret (undtagen F3-05/F3-06); ingen ORM i routere; audit i samme transaktion (ingen ved 403/412/422); CAS med 5 samtidige skrivere → én 200, fire 412; cross-tenant via header, path og tilfældige UUID'er → 404 uden data og uden 412-sondering; token-validering (alg none/HS256, signatur, `kid`, exp/nbf, aud, iss/tid, scope, allowlist); tokens ikke i logs; e-mail/UPN ikke identitetsnøgle; tenantskift og logout rydder tenantcache.

**Ikke kørt:** GitHub Actions (ingen remote). Kun PostgreSQL 16 (ikke 15). Ingen test mod rigtig Entra ID (MSAL-flowet er testet via en fake `AuthService`; JWKS via lokal testnøgle). Ingen end-to-end-browsertest (Playwright findes ikke i projektet; flow 8.1 trin 1–4 er dækket af komponenttests). Ingen WCAG-audit med værktøj.

### 7.4 Afvigelser fra planen
- `If-Match` og `Idempotency-Key` er påkrævede, typede header-parametre i den genererede klient; middleware tilføjer kun `Idempotency-Key` (UUID v4), når den mangler, og `ifMatch()` formaterer versionen. Der er ingen POST-operationer i fasen, så idempotens-persistens (`idempotency_keys`) er ikke i brug endnu.
- Sprogskift efter login gemmes først i profilen og anvendes derefter fra `getMe`-svaret (profilen er autoritativ); fejler gem, bevares det gemte sprog, og en fejl vises. Før login skifter sproget kun lokalt.
- Uden identity-resolver-forbindelse svarer `getMe` `500` (fail closed) – konfigurationsfejl, ikke et kontraktsvar.
- Ekstra: `migrations/env.py` deaktiverer ikke længere eksisterende loggere (Alembic in-process slog appens loggere fra i tests).
- Ekstra observation `F3-07` (CSP) registreret.

### 7.5 Åbne TODO-CONTRACT og øvrige punkter
- `F3-05` (TODO-CONTRACT, ikke-blokerende): `403` på `updateMyPreferences`.
- `F3-06` (FORESLÅET): `422` på tenant-scopede GET-operationer ved ugyldige headers/path.
- `F3-07` (ÅBEN): CSP før produktion.
- Uændret: `F2-01` (FORESLÅET), `F2-02` og `CP-02`/`F2-03` (ÅBEN, frist før Fase 12).

### 7.6 Hashbeskyttede dokumenter
01, 03, 05 og 07 samt `CLAUDE.md` er uændrede (tom `git diff`). 02, 02b, 04 og 06 er ændret **udelukkende** som godkendt ved `CR-2026-12-12-fase3-identity`, med nye hashes i 06 §2.1 og lockfilen; Gate A bestået.

### 7.7 Rollback/recovery
- **Database:** `alembic -c backend/alembic.ini downgrade 0003` dropper `update_identity_preferred_language` og kolonnegrant'en og genopretter den oprindelige resolver med 0002-ejerskab/-grants (testet). Ingen data ændres af `0004`. Synkroniserede `preferred_language`-værdier bevares (forventet adfærd).
- **Kode/kontrakter:** revert af Fase 3-committen gendanner 02/02b/04/06/lockfil og hashes samlet; kør derefter Gate A. Frontend: `npm ci` efter revert (fjerner MSAL).
- **Drift:** Kræver nye miljøvariabler (`RISK_IDENTITY_RESOLVER_DATABASE_URL`, `RISK_ENTRA_*`, `VITE_ENTRA_*`) og en LOGIN-rolle i `risk_identity_resolver`. Uden dem fejler beskyttede endpoints lukket (401/500); health-endpoints påvirkes ikke.
- **Lokalt:** `docker image rm risk-mvp-backend:phase3`.

---

## 8. Tillæg – F3-05/F3-06 lukket (produktejer 2026-12-12)

- **F3-05 (LØST):** `'403': Forbidden` tilføjet på `updateMyPreferences` i 04. Ny 04-hash `2f7dc852…722fb30d` (06 §2.1); 06-hash `7bd984e5…f6ef6edf` i lockfilen. `TODO-CONTRACT: F3-05` fjernet fra `backend/app/application/identity.py`; kontrakttesten kræver nu `403` på både `getMe` og `updateMyPreferences`, og integrationstesten validerer 403-svaret mod 04. Frontendklienten er regenereret.
- **F3-06 (LØST uden spec-ændring):** `422` ved manglende/ugyldigt `X-Tenant-ID` accepteret som standard request-validering.
- **Åbne punkter herefter:** ingen `TODO-CONTRACT`. `F3-07` (CSP, ÅBEN, Fase 12), `F2-01` (FORESLÅET), `F2-02` og `CP-02`/`F2-03` (ÅBEN, før Fase 12).
- **Commit:** branch `phase-3-identity-and-tenants`, derefter merget ind i `main` (fast-forward; `docs/ui-reference/` fra `ebff829` bevaret).
