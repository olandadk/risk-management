# Plan – Fase 12b: leverandørstyret tenantprovisionering (ONB-007)

Status: **Gennemført** (plan skrevet før kodeændringer; afslutningsrapport i §8) · Dato: 2026-12-14 · CR: `CR-2026-12-14-onb007-tenant-provisioning` (godkendt af produktejer 2026-12-14, B1–B6) · Registerpunkt: `F12-13`.

## 1. Sporbarhed

| Kilde | Indhold | Leverance |
|---|---|---|
| ONB-007, 01 §2 »Tenant-model« | Leverandøren opretter tenant og første virksomhedsadministrator. Ingen selvregistrering. | `python -m app.provisioning provision-tenant`, kørt som Container Apps Job |
| ONB-001, ONB-008 | Brugbar standardkonfiguration fra en versionsstyret skabelon | B4: `tenants.template_version_id` fastlåses til seneste publicerede version. Matrix og kataloger instantieres lazy af F5-01 (uændret). |
| ONB-002, F11-01 | Guiden tilbydes ved første login | `onboarding_completed_at = NULL` ved oprettelse |
| IAM-001, IAM-011, 06 Fase 3 | Identitetsmatch på Entra `tid` + `oid` | B2: `--entra-directory-id` og `--admin-object-id` |
| IAM-010 | Audit af medlemskab og roller | `tenant.provisioned` og `tenant_member.created` i samme transaktion (actor `NULL` = leverandør) |
| IAM-015 | Central SaaS-app eller kundens egen app-registrering | B5: `--dedicated-entra-client-id` → `uses_central_saas_app = false` |
| 03 »Security and operations«, CP-02 | Runtime-rollen er ikke owner, superuser eller BYPASSRLS. FORCE RLS. | Kommandoen bruger `RISK_DATABASE_URL` (risk_app) og `RISK_IDENTITY_RESOLVER_DATABASE_URL` (resolver) |

OpenAPI-operationer og UX-ID'er: **ingen**. 04 og 05 er uændrede, og der er ingen HTTP-flade (B1).

## 2. Kontraktændringer (06 §11.3)

1. **03:** én linje under »Security and operations« (CR §4). Hashen opdateres i 06 §2.1 med provenansnote.
2. **06:** §6 får afsnittet »Fase 12b«, og §12 får en provisioneringskommando. Lockfilen opdateres.
3. 01, 02, 02b, 04, 05 og 07 er uændrede. Der er ingen migration (head `0007`).

## 3. Tabeller og filer

Tabeller, kun med eksisterende grants og RLS:
- `tenants` (INSERT under `app.tenant_id = <nyt id>`);
- `users`;
- `tenant_user_roles`;
- `audit_events`;
- `product_template_versions` (SELECT).

Identitetsopslaget bruger `resolve_identity_tenants(tid, oid)` via resolver-rollen.

| Lag | Fil |
|---|---|
| Domæne | `app/domain/provisioning.py`: inputvalidering (02-constraints, 04-e-mailformat og sprog) |
| Infrastruktur | `app/infrastructure/db/repositories/provisioning.py`: seneste publicerede skabelon, indsættelse af tenant, læsning af tenantidentitet |
| Applikation | `app/application/provisioning.py`: `TenantProvisioningService` (idempotens, konflikt, audit) |
| CLI | `app/provisioning/__main__.py`: argparse med `RISK_PROVISION_*`-miljøvariabler som standardværdier, exitkoder og JSON-linje |
| Audit | `app/application/audit.py`: `ACTION_TENANT_PROVISIONED`. `append_audit_event` accepterer `actor_user_id=None`. |
| Repository | `TenantMemberRepository.create`: `granted_by` må være `None` |
| Infra | `infra/bicep/modules/provisionJob.bicep`, `main.bicep` (`deployProvisionJob`, output `provisionJobName`) |
| Drift | `docs/operations/runbook.md` §3.4, `infra/bicep/README.md` |

## 4. Autorisationsgrænser

- Ingen HTTP-route. Kommandoen køres kun af identiteter med ret til at starte og opdatere jobbet i miljøets resource group (Azure RBAC og Activity Log).
- Skrivning sker som `risk_app` med `SET LOCAL app.tenant_id = <nyt tenant-id>`. RLS forhindrer læsning af og skrivning i andre tenants.
- Idempotensopslaget sker via `resolve_identity_tenants` (resolver-rollen, kun EXECUTE). Derefter læses kun den fundne tenants egen række under dens kontekst.
- Konflikt på `uq_tenant_code` eller `uq_tenant_entra_directory` giver en neutral meddelelse uden den anden tenants data.

## 5. Exitkoder og output

| Kode | Betydning |
|---|---|
| 0 | `created` eller `already_provisioned` |
| 1 | Uventet fejl (neutral meddelelse) |
| 2 | Ugyldigt input eller manglende database-konfiguration (ingen databaseforbindelse) |
| 3 | Konflikt: kode, directory eller administrator matcher ikke en eksisterende provisionering |
| 4 | Ingen publiceret produktskabelon (B4 kan ikke opfyldes) |

Exitkode 4 er en præcisering i forhold til CR §2.3. Output er én linje JSON på stdout med `result`, `tenantId` og `adminUserId`. Hverken stdout eller logs indeholder navn eller e-mail.

## 6. Planlagte tests

- **Integration** (`tests/integration/test_phase12b_provisioning.py`), svarende til CR §7.1–7.7:
  - oprettelse og audit;
  - `getMe` via API'et giver TENANT_ADMIN og `onboardingCompletedAt = null`;
  - første Fase 5-kald instantierer den fastlåste skabelon;
  - genkørsel giver `already_provisioned` uden nye rækker;
  - konflikt på kode, på directory og på en anden administrator, uden delvise rækker;
  - dedikeret tilstand;
  - runtime-rollen er ikke privilegeret;
  - ingen tværgående adgang;
  - ingen publiceret skabelon giver exitkode 4.
- **Unit** (`tests/unit/test_provisioning_input.py`): validering og CLI-parsing, inkl. `RISK_PROVISION_*`-standardværdier og exitkode 2 uden databaseforbindelse.
- **Kontrakt:** de eksisterende tests for »alle 78 operationer« og routes er uændrede, og der findes ingen provisioneringsroute.
- **Infra:** Bicep build og lint samt `build-params` for dev, test og prod.

## 7. Gates

| Gate | Indhold |
|---|---|
| A | `verify-contracts` |
| B | `alembic upgrade head` på en tom database → `0007` |
| C | ruff, black, mypy og pytest |
| D | Frontend lint, test, build og `api:check` (uændret, køres for fuldstændighed) |
| E | `scripts/security-scan.sh` |

## 8. Afslutningsrapport (06 §7.4) – 2026-12-14

### 8.1 Ændrede filer

- **Kontrakt:**
  - `docs/03-architecture.md` (én linje)
  - `docs/06-implementation-guide.md` (03-hash og provenans, §6 »Fase 12b«, §12)
  - `scripts/contract-lock.sha256`
- **Backend:**
  - `app/domain/provisioning.py`
  - `app/application/provisioning.py`
  - `app/infrastructure/db/repositories/provisioning.py`
  - `app/provisioning/{__init__,__main__}.py`
  - `app/application/audit.py` (`ACTION_TENANT_PROVISIONED`)
  - `app/infrastructure/db/repositories/audit.py` (`actor_user_id` må være `None`)
- **Tests:**
  - `tests/integration/test_phase12b_provisioning.py` (11)
  - `tests/unit/test_provisioning_input.py` (20)
- **Infra:**
  - `infra/bicep/modules/provisionJob.bicep`
  - `infra/bicep/main.bicep` (`deployProvisionJob` = `deployApps` som standard, output `provisionJobName`)
  - `infra/bicep/README.md`
- **Drift og sikkerhed:**
  - `docs/operations/runbook.md` §3.4 og §8
  - `.gitleaksignore` (to falske positiver fra Fase 12-commit'en, se 8.4)
- **Docs:**
  - denne plan
  - `CR-2026-12-14-onb007-tenant-provisioning.md` (status)
  - `contract-register.md` (F12-13)

### 8.2 Migrations- og kontraktændringer

- 03 og 06 er ændret under den godkendte CR, og hashes er opdateret.
- 01, 02, 02b, 04, 05 og 07 er byte-identiske med `main`.
- Der er ingen migration (head `0007`), og klienten er uændret.

### 8.3 Testresultater

| Gate | Resultat |
|---|---|
| A: `scripts/verify-contracts.sh` | BESTÅET (Redocly valid) |
| B: `alembic upgrade head` på en tom database | 7 revisioner, `0007 (head)` |
| C: `ruff`, `black`, `mypy` (128 filer) og `pytest backend/tests` | Rene. 908 bestået (877 + 31 nye). |
| C: stabilitet (`scripts/stress-backend-tests.sh 6`, fast og tilfældig rækkefølge) | Se 8.5 |
| D: frontend `lint`, `test`, `build` og `api:check` | Rene. 209 tests. Klienten matcher 04. |
| E: `scripts/security-scan.sh` | 8/8 PASS efter Gitleaks-undtagelserne (se 8.4) |
| Image-røgtest | `python -m app.provisioning provision-tenant --help` og et ugyldigt input i `risk-backend:local` giver exit 2 med JSON-linje |
| Bicep | `build`/`lint` af `main.bicep` (inkl. `provisionJob.bicep`) og `build-params` for dev, test og prod |

**Ikke kørt:** jobbet i Azure (kræver Step 0–4). Kør runbook §3.4 i dev som exitkontrol.

### 8.4 Afvigelser og fund

- **Exitkode 4 (`no_published_template`)** er en præcisering af CR §2.3, fordi B4 ikke kan opfyldes uden en publiceret skabelon.
- **Input via `RISK_PROVISION_*`-miljøvariabler** (kommandolinjen har forrang). `az containerapp job start --args` erstatter containerens skabelon, herunder secret-referencerne. Runbook §3.4 sætter derfor input med `job update --set-env-vars` og fjerner dem igen bagefter.
- **Audit `tenant.provisioned`** indeholder tenantnavnet, men ingen personoplysninger, som angivet i CR §2.2.
- **Gate E-fund uden for Fase 12b:** Gitleaks (git-historik) fandt to falske positiver i Fase 12-commit'en `4e91c9f`. Den tidligere scanning kørte, før filerne var committet. Fundene er det indbyggede Azure-rolle-ID i `keyvault.bicep` og en kommentarlinje i `.gitleaksignore`. Begge er allowlistet med fingerprint og begrundelse. CI-jobbet `security` ville ellers fejle på `main`.

### 8.5 Stabilitet

Stresskørsel: 6/6 kørsler bestået (fast og tilfældig rækkefølge).

### 8.6 Åbne punkter

- Ingen `TODO-CONTRACT`.
- F12-13 er lukket. Exitkontrollen i dev (provisionering af Olanda og login) udføres efter Azure Step 0–4.

### 8.7 Rollback

- Revertér fase-commit'en, og redeploy det forrige digest.
- Ingen migration.
- Provisionerede tenants og audit bliver stående (data, append-only).
- Med `deployProvisionJob=false` fjernes jobbet ikke af en incremental deploy. Slet det med `az containerapp job delete`.
