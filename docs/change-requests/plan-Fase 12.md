# Plan – Fase 12: Sikkerhed, performance, drift og release

Status: **Gennemført** (plan skrevet før kodeændringer, jf. 06 §7.2 og §8) · Dato: 2026-12-13 · Gren: `phase-12-security-release` (fra `main` `da39c2f`).

Kilder:
- 01 IAM-013/IAM-014, §23.1 (sikkerhed), §23.3 (deployment/portabilitet), §23.4 (performance og kapacitet: 50 tenants, 100 brugere, 5.000 risici og 20 samtidige brugere pr. tenant; dashboard ≤ 3 s, register ≤ 2 s, åbning/gemning ≤ 2 s), §23.5 (retention, backup, anonymisering), SYNC-004, »Contract revision CR-2026-12-03« (»GDPR anonymization requires privileged audited operation preserving anonymous historical references«).
- 02 `users` (`ck_user_lifecycle`, `ck_anonymized_identity`), `user_anonymization_events` (append-only trigger, FORCE RLS), `audit_events`, `idempotency_keys`, `resolve_identity_tenants` (kun `status = 'active'`); 02b (roller og grants).
- 03 »Security and operations«, »Release gates« og »Sikkerhedspræcisering 2026-12-03«.
- 04 `anonymizeTenantUser` (`POST /tenants/{tenantId}/users/{userId}/anonymize`, `AnonymizationRequest`, `OperationResult`) og `RateLimited` (`429`), som kun er deklareret på `previewUnitImport`, `confirmImportBatch` og `generateUnitReport`.
- 05 §7.18 (UX-018: »deaktiver brugerprofil og understøt anonymisering efter backendprocessen«), §15 (sikkerhed i UI) og »Admin user page: privileged anonymization action with irreversible-action warning«.
- 06 §6 Fase 12, §9 Gate E og Gate F, §10 (»Performance«), §13 og §14.
- Kontraktregister: `CP-02`, `F2-01`, `F2-02`, `F2-03`, `F3-07`, `F4-06` (anonymisering allokeret til Fase 12), `F4-09` og `F8-12` (p95-verifikation i Fase 12).
- Produktejerbeslutninger 2026-12-13 (svar i denne kørsel), se §5.

## 1. Sporbarhed

| Krav / kontrakt | Leverance |
|---|---|
| IAM-014, 01 §23.5, F4-06, 04 `anonymizeTenantUser`, UX-018 | Backend-use case: anonymiserer `users` (e-mail og UPN sættes til `NULL`, visningsnavnet erstattes af label + kort reference, Entra-OID erstattes, status `anonymized`), skriver `user_anonymization_events` og `audit_events` i samme transaktion og bruger `Idempotency-Key`. Frontend: handling på medlemssiden (UX-018) med obligatorisk begrundelse og en advarsel om, at handlingen er irreversibel. |
| IAM-013 | Anonymisering af en aktiv profil sætter også `deactivated_at` (kræves af 02 `ck_user_lifecycle`). |
| 03 »CSP, HSTS, CORS allowlist, rate limits«, 06 Fase 12 | Backend: sikkerhedsheaders på alle svar, CORS-allowlist fra konfiguration og rate limit (`429`) på de tre operationer, der deklarerer `429`. Frontend (nginx): CSP, HSTS, `frame-ancestors`, `Referrer-Policy` og `Permissions-Policy`. |
| F3-07 | CSP tillader `connect-src`/`frame-src` mod Entra-authority og `img-src https:` for tenantens eksterne logo-URL. |
| 01 §23.3, 06 Fase 12 exit »Samme image digest« | Frontendens Entra-konfiguration læses ved runtime (`/config.js`, genereret af nginx fra miljøvariabler), og `/api/` proxies til backend-upstream fra miljøvariabel. Samme image kan dermed køre i dev/test/prod, SaaS og dedikeret installation. |
| 06 Fase 12 »Key Vault/managed identity« | Bicep: user-assigned managed identity og Key Vault-secret-referencer i Container Apps. Ingen secrets i parameterfiler. Gitleaks i CI. |
| 06 Fase 12 »SAST, dependency- og container scanning samt SBOM«, Gate E | CI-job `security`: ruff `S` (bandit-regler, findes allerede), Semgrep, `pip-audit`, `npm audit --audit-level=high`, Trivy (fs + images) og Syft SBOM (CycloneDX) som artefakter. Gennemføres også lokalt via Docker som evidens. |
| 06 Fase 12 »Bicep til separate dev-, test- og prodmiljøer« | `infra/bicep/` med `main.bicep`, moduler og `dev`/`test`/`prod.bicepparam`. Indhold: Container Apps-miljø, to apps (frontend/backend), PostgreSQL Flexible Server 16 med PITR og retention pr. miljø, Key Vault, Log Analytics og Application Insights. Valideres med `az bicep build`. |
| 03/06 §3.1 »OpenTelemetry og Azure Application Insights« | OpenTelemetry (Azure Monitor-distro) aktiveres kun, når `APPLICATIONINSIGHTS_CONNECTION_STRING` er sat. Query-strenge og headers fjernes fra spans. Ingen tokens eller brugerindhold i telemetri. |
| 01 §23.4, 06 §10 »Performance«, Gate F, F8-12 | Belastningsharness `backend/perf/`: seeder realistisk kapacitet (50 tenants × 5.000 risici med vurderinger og handlinger samt 100 brugere pr. tenant) i en midlertidig database og kører 20 samtidige brugere mod dashboard, register samt åbning/gemning af risiko. Rapporterer p95 pr. scenarie mod målene. |
| 01 §23.5, Gate F »Backup/restore er testet« | `scripts/backup-restore-drill.sh`: `pg_dump -Fc` → restore i tom database → verifikation (Alembic-revision, tabelantal og rækketal, FORCE RLS, roller og grants samt resolver-smoketest). Azure: PITR/backup-retention i Bicep. Runbook i `docs/operations/`. |
| Gate F »Samme image digest« | `.github/workflows/release.yml`: bygger én gang, scanner, pusher til ACR og deployer det samme `@sha256:`-digest til dev → test → prod (environments med godkendelse). |
| CP-02, F2-01–F2-03, 03 »Release gates« 1 | Samlet PostgreSQL-katalogtest: runtime-rollen er ikke owner, superuser eller BYPASSRLS. Alle tenanttabeller har FORCE RLS. Views er `security_invoker`. SECURITY DEFINER-funktioner ejes af `risk_identity_definer` med pinnet `search_path`. EXECUTE er tilbagekaldt fra PUBLIC og `risk_app`. `risk_app` har ingen CREATE på `public`/`risk_management` (afbøder F2-01). Ingen tenantkontekst lækker mellem poolede forbindelser. Lukning af CP-02 foreslås til produktejer. |
| Brugerens pkt. 2 | Stabilitetskørsel: `scripts/stress-backend-tests.sh` (gentagne kørsler i fast og tilfældig rækkefølge med `pytest-random-order`). Årsagen til den periodiske fejl findes og rettes, så suiten er deterministisk. |

## 2. Tabeller og migration

- **Skriver (anonymisering):**
  - `users`: `status`, `anonymized_at`, `deactivated_at`, `email`, `user_principal_name`, `display_name` og `entra_object_id`. `row_version` øges af den eksisterende trigger.
  - `user_anonymization_events` (`event_type = 'anonymized'`) og `audit_events`.
  - `idempotency_keys`: anonymiseringens eget svar gemmes. Gemte `createTenantMember`-svar for samme bruger slettes, fordi de indeholder navn og e-mail (de er ikke append-only og har 24 timers TTL).
- **Ingen SQL-ændring og ingen ny Alembic-migration** (head forbliver `0006`).

## 3. Filer

- **Kontrakt (godkendt CR, §5):**
  - `docs/04-api-spec.yaml`: `'409': Conflict` på `anonymizeTenantUser`.
  - `docs/06-implementation-guide.md` §2.1: provenansnote og ny hash for 04.
  - `scripts/contract-lock.sha256`
  - `frontend/src/api/generated/` regenereres.
- **Backend:**
  - `application/members.py`: `anonymize_member`.
  - `application/audit.py`: `tenant_member.anonymized`.
  - `infrastructure/db/repositories/members.py`: `anonymize`, `delete_member_idempotency_records`.
  - `infrastructure/db/repositories/anonymization.py`: indsættelse i `user_anonymization_events`.
  - `domain/organization.py`: `anonymized_display_name`.
  - `api/v1/members.py` (eller ny `api/v1/users.py`) og `api/v1/schemas.py`: `AnonymizationRequestIn`.
  - `api/v1/router.py`
  - `core/security_headers.py`, `core/rate_limit.py`, `core/telemetry.py`
  - `core/config.py`: CORS, rate limits, HSTS, telemetri og fail-fast-validering for `test`/`prod`.
  - `main.py`
  - `api/v1/imports.py` og `api/v1/reports.py`: rate-limit-dependency.
  - `pyproject.toml`/`uv.lock`: `azure-monitor-opentelemetry`, `pytest-random-order` (dev) og `pip-audit` (dev).
  - `Dockerfile`: digest-venlig `HEALTHCHECK` er ikke nødvendig (Container Apps-probes).
- **Backend-tests:**
  - `tests/integration/test_phase12_api.py`: anonymisering, 409/404/403/422, idempotens, audit, adgang afskåret og cross-tenant.
  - `tests/security/test_phase12_hardening.py`: headers, CORS, rate limit og konfigurationsvalidering.
  - `tests/integration/test_cp02_database_privileges.py`
  - `tests/contract/test_openapi_contract.py`: Fase 12-operationen.
  - Rettelse af den periodiske testfejl.
- **Perf/drift:**
  - `backend/perf/` (seed, app-entrypoint med testvalidator, loadgenerator og rapport).
  - `scripts/stress-backend-tests.sh`, `scripts/backup-restore-drill.sh` og `scripts/security-scan.sh` (lokal Docker-variant af CI-scanningerne).
- **Infra/CI:**
  - `infra/bicep/**`
  - `.github/workflows/ci.yml` (job `security`)
  - `.github/workflows/release.yml`
  - `.gitleaks.toml` (kun hvis nødvendigt)
- **Frontend:**
  - `features/members/TenantMembersPage.tsx` med anonymiseringsdialog og test.
  - `auth/msalAuthService.ts` og `main.tsx`: runtime-config.
  - `src/runtimeConfig.ts`
  - `public/config.js` (dev-standard)
  - `nginx.conf` → `nginx/templates/default.conf.template`, `docker-entrypoint.d/` (generering af `config.js`)
  - `Dockerfile`
  - `i18n/{da,en}/common.json`
  - Problemvisning ved `429`, hvis den mangler.
- **Docs:**
  - denne plan
  - `CR-2026-12-13-fase12-security-release.md`
  - `contract-register.md` (§2l)
  - `docs/operations/` (runbook: deployment, secrets, backup/restore, release og performance-rapport)

## 4. Transaktions- og autorisationsgrænser

- `anonymizeTenantUser`:
  - Kører i én tenanttransaktion (`SET LOCAL app.tenant_id`, FORCE RLS).
  - Path-`tenantId` ≠ valgt tenant → 404. Bruger uden for tenanten → 404. Kræver `Permission.TENANT_MEMBERS_MANAGE` (TENANT_ADMIN), ellers 403.
  - Advisory lock på tenantadministratorer (F4-07) samt `run_idempotent`. Audit og `user_anonymization_events` skrives i samme transaktion.
  - Allerede anonymiseret → 409. Sidste aktive TENANT_ADMIN → 409 (F4-07). Tom eller blank `reason` → 422 `body.reason`.
  - `If-Match` er ikke deklareret på operationen og bruges derfor ikke. Rækken opdateres atomisk under advisory lock og med `WHERE status <> 'anonymized'`.
  - Den anonymiserede identitet kan ikke længere resolves (`resolve_identity_tenants` filtrerer på `active`, og OID er erstattet), så adgangen afskæres straks.
- **Rate limit:**
  - Nøglen er den validerede Entra-identitet (`tid`, `oid`) pr. operationsgruppe (import, rapport). Den evalueres efter tokenvalidering og før tenanttransaktionen.
  - Grænsen er i hukommelsen pr. replika (ingen ny infrastruktur, jf. synkron MVP), og loftet over samtidige rapportgenereringer gælder pr. proces.
  - Generel IP-baseret throttling hører til ingress/WAF og ikke API'et, fordi `429` kun er deklareret på tre operationer.
- **CORS:** tom allowlist (standard) betyder ingen CORS-headers. SPA'en kalder same-origin via nginx-proxy.

## 5. Kontraktændring og beslutninger (produktejer 2026-12-13)

- **F12-01 (CR, godkendt):** `anonymizeTenantUser` får `'409': Conflict` for (a) en allerede anonymiseret profil og (b) anonymisering, der ville fjerne tenantens sidste aktive TENANT_ADMIN. Sekvensen følger 06 §11.3: 04 → regenereret klient → hash i 06 §2.1 → lockfil. 01, 02, 03 og 05 er uændrede.
- **F12-02 (beslutning):** `display_name` = `Anonymiseret bruger <første 8 hex-tegn af users.id>`. `users.id` forbliver den anonyme reference (IAM-014).
- **F12-03 (beslutning):** `entra_object_id` erstattes med en tilfældig UUID, så koblingen til Entra brydes (anonymisering, ikke pseudonymisering). Personen kan senere tilføjes igen som en ny profil. `entra_tenant_id` (organisationsniveau) bevares.

## 6. Fortolkninger (uden kontraktændring)

- **F12-04:** Anonymiseringsforløbet:
  - Begrundelsen trimmes og gemmes kun i `user_anonymization_events.reason`, ikke i audit, fordi den kan indeholde personoplysninger.
  - Audit `tenant_member.anonymized` har snapshots uden personoplysninger (`role`, `isActive`, `status`).
  - Enhedsmedlemskaber og rolle-rækker bevares som historik (profilen er inaktiv, ligesom ved deaktivering).
  - Selvanonymisering er tilladt, så længe en anden aktiv TENANT_ADMIN findes.
- **F12-05:** Rate limit gælder kun de tre operationer med deklareret `429`:
  - Konfigurerbare standarder: import (preview og bekræftelse) 20/min og rapport 10/min pr. identitet samt højst 2 samtidige rapportgenereringer pr. proces.
  - `Retry-After` sendes som standard-HTTP-header (ikke-skema-header).
- **F12-06:** Fail-fast ved opstart i `test`/`prod`:
  - Kræver `entra_audience`, begge database-URL'er og en CORS-allowlist uden `*`.
  - I `local` og i CI er tjenesten uændret.
- **F12-07:** Belastningsmålingen kører lokalt (Docker PostgreSQL 16, én uvicorn-proces med 2 workers) med fuld kapacitet. Resultatet er dokumenteret med hardwarebeskrivelse. Måling i Azure-testmiljøet er en driftsopgave før produktion.
- **F12-08:** `CP-02`/`F2-03`:
  - RLS er implementeret og bevist med negative tests (Fase 2 og samlet katalogtest i Fase 12).
  - Foreslået lukning: RLS er obligatorisk defense-in-depth i MVP (SQL og 03 har forrang for fysisk model og sikkerhed). 01 §23.6/§26 bør ved næste krav-revision ændres fra »mulig senere forstærkning«.
  - Kræver produktejerens formelle lukning (registreres FORESLÅET).
- **F12-09:** `F2-01`:
  - Afbødes ved, at runtime-rollen ikke har CREATE på nogen schemas i `search_path` (testet), og at forbindelser pinner `search_path`.
  - Foreslås accepteret risiko. Pinning i funktionerne kræver fortsat CR.
  - `F2-02`: kan ikke verificeres lokalt mod Azure Flexible Server (`CREATEROLE`/`BYPASSRLS` under `azure_pg_admin`). Forbliver ÅBEN som deploy-verifikation i dev-miljøet (runbook-trin).
- **F12-10:** Periodisk testfejl: årsagen dokumenteres i CR-filen med reproduktion (seed/rækkefølge) og rettelse.

## 7. TODO-CONTRACT

- Ingen nye. Det oprindelige hul (manglende `409` på `anonymizeTenantUser`) er lukket ved F12-01.

## 8. Planlagte tests

- **Integration (`test_phase12_api.py`):**
  - Anonymisering af en deaktiveret og en aktiv bruger: 200 `{success: true}`, felter nulstillet, label, OID erstattet, status og tidsstempler.
  - Én række i `user_anonymization_events` og én auditpost uden personoplysninger.
  - Idempotent replay: samme nøgle og body giver samme svar uden ny række. Samme nøgle med anden body giver 409.
  - Allerede anonymiseret → 409. Sidste admin → 409. MEMBER → 403. Fremmed tenant eller ukendt bruger → 404. Blank `reason` → 422.
  - Den anonymiserede bruger får 403 på `getMe` (`NO_ACTIVE_PROFILE`).
  - Historik (vurderinger og audit) bevarer `users.id` og viser label.
  - `createTenantMember`-idempotenssvar er fjernet.
  - Gentilføjelse af samme Entra-OID er mulig.
  - `updateTenantMember` på en anonymiseret profil → 409 (eksisterende regel).
  - Response valideres mod 04-skema.
- **Sikkerhed (`test_phase12_hardening.py`):**
  - Headers på 200/401/404/500.
  - CORS: tilladt og ikke-tilladt origin, preflight.
  - `429` + `Retry-After` + Problem på de tre operationer og ingen `429` på andre operationer.
  - Rate-limit-nøgle pr. identitet.
  - Konfigurationsvalidering for `prod`.
  - Telemetri-redaktion (unit).
- **CP-02 (`test_cp02_database_privileges.py`):** katalogforespørgsler som beskrevet i §1 samt pool-lækagetest.
- **Kontrakt:** `anonymizeTenantUser` er implementeret med deklarerede statuskoder. 409 findes i 04.
- **Frontend:**
  - Anonymiseringsdialog: begrundelse påkrævet, advarsel, kald med `Idempotency-Key`, invalidation og 409-fejl.
  - Runtime-config-læsning.
- **Stabilitet:** `scripts/stress-backend-tests.sh` ≥ 20 kørsler (fast og tilfældig rækkefølge) uden fejl efter rettelsen.
- **Performance:** `backend/perf` rapport med p95 pr. scenarie.
- **Drift:** backup/restore-drill, `az bicep build` af alle miljøer, Trivy, Syft, pip-audit, npm audit, Semgrep og Gitleaks via Docker.

## 9. Kvalitetsporte

CLAUDE.md §5 (redocly lint, Alembic fra tom DB, ruff/black/mypy/pytest og frontend lint/test/build), `scripts/verify-contracts.sh`, Gate E og Gate F (06 §9).

---

## 10. Afslutningsrapport (06 §7.4) – 2026-12-13

### 10.1 Ændrede filer

- **Kontrakt:**
  - `docs/04-api-spec.yaml` (+409 på `anonymizeTenantUser`)
  - `docs/06-implementation-guide.md` (§2.1 hash og provenans)
  - `scripts/contract-lock.sha256`
  - `frontend/src/api/generated/schema.d.ts` (regenereret)
- **Backend (app):**
  - `api/v1/members.py` (`users_router`, `anonymizeTenantUser`), `api/v1/router.py`, `api/v1/schemas.py` (`AnonymizationRequestIn`)
  - `api/v1/imports.py`, `api/v1/reports.py` (rate-limit-dependencies)
  - `api/rate_limit.py`, `core/rate_limit.py`, `core/security_headers.py`, `core/telemetry.py`
  - `core/config.py`, `main.py`
  - `application/members.py` (`anonymize_member`), `application/audit.py`
  - `domain/organization.py` (`anonymized_display_name`)
  - `infrastructure/db/repositories/members.py` (`anonymize`, `scrub_stored_responses`)
  - `pyproject.toml`/`uv.lock`: `azure-monitor-opentelemetry`, `opentelemetry-instrumentation-fastapi` og dev-afhængigheden `pytest-random-order`
  - `Dockerfile` (`apt-get upgrade`)
- **Backend (tests):**
  - `tests/__init__.py` (miljøisolering)
  - `tests/integration/test_phase12_api.py`
  - `tests/integration/test_cp02_database_privileges.py`
  - `tests/security/test_phase12_hardening.py`
  - `tests/contract/test_openapi_contract.py` (Fase 12 og »alle 78 operationer implementeret«)
  - `tests/integration/test_phase10_api.py` (F12-10)
- **Perf:** `backend/perf/**` og `docs/operations/performance-report-2026-12-13.md`
- **Frontend:**
  - `features/members/TenantMembersPage.tsx`, `features/members/api.ts`, `features/members/anonymize.test.tsx`
  - `auth/msalAuthService.ts`, `auth/runtimeConfig.test.ts`
  - `main.tsx`, `vite-env.d.ts`, `index.html`, `public/config.js`
  - `i18n/{da,en}/common.json`
  - `Dockerfile` (nginx 1.31, `apk upgrade`, runtime-config)
  - `nginx/templates/{default.conf,security-headers.inc,config.js}.template`
  - `nginx.conf` er fjernet
- **Infra/CI/drift:**
  - `infra/bicep/**` (main, 10 moduler, dev/test/prod-`.bicepparam`, `deploy.sh`, README)
  - `.github/workflows/ci.yml` (job `security`, SBOM, Trivy)
  - `.github/workflows/release.yml`
  - `scripts/security-scan.sh`, `scripts/backup-restore-drill.sh`, `scripts/stress-backend-tests.sh`
  - `docs/operations/runbook.md`
  - `.gitignore`, `.gitleaksignore`
- **Docs:**
  - denne plan
  - `CR-2026-12-13-fase12-security-release.md`
  - `contract-register.md` (§2l, CP-02, F2-01–F2-03, F3-07, F8-12)

### 10.2 Migrations- og kontraktændringer

- Kun 04 er ændret (F12-01, godkendt CR). Hashen er genberegnet i 06 §2.1 og lockfilen.
- 01, 02, 02b, 03, 05 og 07 er uændrede.
- Der er ingen ny migration (head `0006`).

### 10.3 Testresultater

| Port | Resultat |
|---|---|
| Gate A: `scripts/verify-contracts.sh` (hash, `$ref`, operationId, register og Redocly-lint) | BESTÅET (Redocly: valid; 25 eksisterende advarsler fra den indbyggede »recommended«-konfiguration) |
| Gate B: `alembic upgrade head` på en tom PostgreSQL 16-database | `0006 (head)` |
| `ruff check backend`, `black --check backend`, `mypy backend/app` | Rene (123 kildefiler) |
| `pytest backend/tests` | 875 bestået |
| Stabilitet (`scripts/stress-backend-tests.sh 20`): 10 kørsler i fast rækkefølge og 10 med tilfældig global rækkefølge | 20/20 bestået, hver med 875 tests. Før rettelsen fejlede 2 af 6 kørsler. |
| Frontend: `lint`, `test`, `build` og `api:check` (via `scripts/npm-docker.sh`) | Rene. 209 tests i 21 filer. Den genererede klient matcher 04. |
| Gate E: `scripts/security-scan.sh` (Gitleaks, Semgrep, pip-audit, npm audit, Trivy config og image, Syft SBOM) | 8/8 PASS. Trivy viser 0 HIGH/CRITICAL i begge images efter base-opdateringen. |
| Gate F: performance (`python -m perf.run`) med 50 tenants × 5.000 risici, 100 brugere pr. tenant og 20 samtidige brugere (+ 3 tenants × 20) | Alle p95 er under målet, og der var 0 fejl. Dashboard p95 91/99 ms (mål 3.000), register 36/41 ms (mål 2.000), åbning 44/75 ms og gemning 34–55 ms (mål 2.000). |
| Gate F: `scripts/backup-restore-drill.sh` | 18/18 kontroller bestået. Dump ~0,1 s, restore ~0,6–0,8 s (lille datasæt). |
| Bicep: `az bicep build`/`lint` (main og 3 `.bicepparam`) og actionlint/shellcheck | Rene |
| Frontend-image: kørselstest | Opstart uden backend (dynamisk upstream), CSP og headers, `config.js` fra miljø, proxy `/api/` → backend 200/401 |

**Ikke kørt:**
- Deploy til Azure (Key Vault-referencer, privat DNS, PITR-restore og RTO, F2-02-verifikation på Flexible Server).
- GitHub Actions-kørsler af `ci.yml`/`release.yml` (repoet har ingen remote).
- Performance i Azure-testmiljøet.
- Samtidige maksimale Excel-imports (F12-12).

### 10.4 Afvigelser fra planen

- Plan §3 nævnte `delete_member_idempotency_records`. Den er erstattet af `scrub_stored_responses`: gemte idempotenssvar renses i stedet for at blive slettet, så retry-semantikken bevares (F12-04).
- Frontendens nginx-upstream er dynamisk (resolver + variabel), så containeren kan starte uden backend-DNS.
- Frontend-base er løftet fra nginx 1.27 til 1.31, og backend kører `apt-get upgrade`. Begge dele skyldes Trivy-fund.
- Nye fund under performance-målingen er F12-11 (TODO-CONTRACT) og F12-12 (`max_locks_per_transaction = 256` i Bicep).

### 10.5 Åbne punkter

- **`TODO-CONTRACT: F12-11`:** Risk ID afkortes ved enhedens risiko nr. 1000 (02 `assign_risk_business_id`, `lpad(…, 3, …)`). Kræver en CR med ændring af 02 og migration `0007`.
- **FORESLÅET, afventer produktejer:** F12-08 (luk CP-02/F2-03) og F12-09 (accept af F2-01).
- **ÅBEN (driftsverifikation):** F2-02 på Azure Flexible Server.
- **Gate F (»ingen uløste produktionsblokkere, herunder CP-02«)** var ikke formelt lukket ved afslutningen. Se §11: punktet er lukket ved produktejerens beslutninger samme dag.

### 10.6 Hashbeskyttede dokumenter

- Kun 04 og 06 er ændret, under den godkendte CR (F12-01). Begge hashes er opdateret, og Gate A består.
- 01, 02, 02b, 03, 05 og 07 er byte-identiske med `main`.

### 10.7 Rollback/recovery

- Revertér fase-commit'en. Der er ingen migration at rulle tilbage. 04, 06 og lockfilen følger med commit'en.
- Udførte anonymiseringer kan ikke rulles tilbage (IAM-014). Det samme gælder `user_anonymization_events` og audit, som er append-only.
- Infrastruktur: redeploy det forrige image-digest via `release.yml`/`infra/bicep/deploy.sh`. Bicep-ændringer (fx `max_locks_per_transaction`) rulles tilbage ved redeploy af den forrige skabelon.

---

## 11. Tillæg: produktejerbeslutninger og lukning af Gate F (2026-12-13)

Produktejeren har truffet disse beslutninger:
1. **F12-11** er godkendt og rettet:
   - 02 `assign_risk_business_id()` bruger `lpad(allocated::text, GREATEST(3, length(allocated::text)), '0')`. 001–999 er uændrede, og 1000+ afkortes ikke længere.
   - Ny Alembic-revision `0007`: `migrations/versions/20261213_0007_fix_risk_business_id.py` og den frosne kopi `migrations/sql/0007_fix_risk_business_id.sql`. Downgrade gendanner baseline-kroppen.
   - Hashen for 02 er opdateret i 06 §2.1 med provenansnote, og hashen for 06 er opdateret i `scripts/contract-lock.sha256`.
   - Tests:
     - `test_unit_can_create_risk_number_1000_and_beyond` (…-998, -999, -1000, -1001, -9999, -10000 er unikke);
     - `test_existing_0006_database_upgrades_to_0007_and_back`;
     - migrationskontrakten `test_contract_02_equals_baseline_plus_revisions_0003_to_0007` og den lineære kæde til `0007`.
2. **CP-02/F2-03** er formelt lukket (F12-08).
3. **F2-01** er accepteret residualrisiko (F12-09). **F2-02** forbliver deploy-verifikation ved første udrulning til Azure Flexible Server (runbook §3.2) og blokerer ikke Gate F.
4. **Gate F er lukket:**
   - performance er målt med realistiske data;
   - backup/restore er testet;
   - samme image digest promoveres (`release.yml`/`deploy.sh`);
   - der er ingen uløste produktionsblokkere.

**Verifikation efter tillægget:**

| Port | Resultat |
|---|---|
| Gate A: `scripts/verify-contracts.sh` | BESTÅET (01, 02b, 03, 04 og 05 OK mod manifest; 02 og 06 opdateret under godkendt CR) |
| Gate B: `alembic upgrade head` på en tom PostgreSQL 16-database | `0001 → 0007`, `0007 (head)` |
| `ruff`, `black` og `mypy backend/app` | Rene |
| `pytest backend/tests` | 877 bestået |
| Frontend `lint`, `test`, `build` og `api:check` | Rene. 209 tests. |

**Åbne `TODO-CONTRACT`:** ingen. F2-02 er alene en deploy-verifikation.

**Rollback:** `alembic downgrade 0006` gendanner den tidligere funktionskrop. Tildelte Risk ID'er bevares (RSK-022).
