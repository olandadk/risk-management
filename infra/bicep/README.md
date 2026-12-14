# Azure-infrastruktur (Bicep) – Risk Management MVP

Infrastruktur som kode for de adskilte miljøer `dev`, `test` og `prod` (06 §3.1 og Fase 12). Hvert miljø har sin egen resource group. Drift, backup og restore er beskrevet i [`docs/operations/runbook.md`](../../docs/operations/runbook.md).

## Indhold

| Fil | Formål |
|---|---|
| `main.bicep` | Indgang (scope: resource group). Validerer image-digests og samler modulerne. |
| `modules/monitoring.bicep` | Log Analytics-workspace og workspace-baseret Application Insights. |
| `modules/identity.bicep` | User-assigned managed identity til apps og migrationsjob. |
| `modules/network.bicep` | VNet, Container Apps-subnet, delegeret PostgreSQL-subnet og privat DNS-zone. |
| `modules/keyvault.bicep` | Key Vault (RBAC, soft delete, purge protection i prod) og rollen »Key Vault Secrets User« til identiteten. |
| `modules/acrPull.bicep` | `AcrPull` på det eksisterende ACR (i ACR'ens resource group). |
| `modules/postgres.bicep` | PostgreSQL Flexible Server 16, database `risk_mvp`, TLS (`require_secure_transport=on`, TLS 1.2+), `pgcrypto` allowlistet, PITR-retention og geo-backup pr. miljø. |
| `modules/containerAppsEnvironment.bicep` | Container Apps-miljø (workload profiles, VNet-integreret) med logs til Log Analytics. |
| `modules/backendApp.bicep` | Container App `backend` (FastAPI). Kun intern ingress på port 8000. Probes på `/api/v1/health/live` og `/api/v1/health/ready`. |
| `modules/frontendApp.bicep` | Container App `frontend` (nginx og SPA). Ekstern ingress på port 8080. Probe på `/healthz`. Valgfrit custom domain. |
| `modules/migrateJob.bicep` | Container Apps Job `migrate` (manuel). Kører `alembic -c alembic.ini upgrade head` med backend-imaget. |
| `modules/provisionJob.bicep` | Container Apps Job `provision` (manuel, Fase 12b). Kører `python -m app.provisioning provision-tenant` med backend-imaget og runtime-/resolver-rollen (ONB-007, runbook §3.4). |
| `env/{dev,test,prod}.bicepparam` | Parametre pr. miljø. **Ingen secrets.** Images og administratorpassword læses fra miljøvariabler. |
| `deploy.sh` | Deploy af ét miljø: migration → apps → smoke test (bruges af `release.yml`). |

### Dimensionering pr. miljø

| | dev | test | prod |
|---|---|---|---|
| PostgreSQL | B1ms (Burstable) | B2s (Burstable) | D2ds_v5 (GeneralPurpose), zone-redundant HA |
| PITR-retention | 7 dage | 14 dage | 35 dage og geo-redundant backup |
| Backend (vCPU/RAM) | 1/2 GiB, 0–1 replikaer | 1/2 GiB, 1–2 replikaer | 2/4 GiB, 2–6 replikaer |
| Frontend | 0,5/1 GiB, 0–1 | 0,5/1 GiB, 1–2 | 0,5/1 GiB, 2–4 |
| Key Vault | soft delete 7 dage | soft delete 30 dage | soft delete 90 dage og purge protection |
| Log-retention | 30 dage | 30 dage | 90 dage |

Backend er dimensioneret til synkron PDF-rendering med Chromium i HTTP-requesten (SYNC-004). Der findes ingen worker eller kø.

## Runtime-konfiguration

**Backend:**
- `RISK_ENVIRONMENT`: `dev`/`test`/`prod`. I `test` og `prod` stopper backend ved opstart, hvis audience, database-URL'er eller HSTS mangler.
- `RISK_ENTRA_AUDIENCE`
- `RISK_ENTRA_ALLOWED_TENANT_IDS`: JSON-liste.
- `RISK_CORS_ALLOWED_ORIGINS`: JSON-liste, normalt `[]`, fordi SPA'en kalder same-origin via proxyen.
- `RISK_LOG_LEVEL`
- Secrets som Key Vault-referencer: `RISK_DATABASE_URL` og `RISK_IDENTITY_RESOLVER_DATABASE_URL`.
- `APPLICATIONINSIGHTS_CONNECTION_STRING` (secretRef fra Application Insights-ressourcen).
- Valgfrie variabler, som ikke sættes, så standardværdierne bruges: `RISK_RATE_LIMIT_IMPORT_PER_MINUTE`, `RISK_RATE_LIMIT_REPORT_PER_MINUTE`, `RISK_REPORT_MAX_CONCURRENT` og `RISK_HSTS_MAX_AGE_SECONDS`.

**Frontend:**
- `RISK_API_UPSTREAM`: `https://<backend intern FQDN>`, sættes automatisk.
- `RISK_ENTRA_CLIENT_ID`
- `RISK_ENTRA_AUTHORITY`
- `RISK_ENTRA_API_SCOPE`
- `RISK_ENTRA_LOGIN_ORIGIN`: standard er skyens login-endpoint.
- `RISK_CSP_CONNECT_EXTRA`

**Migrationsjob:** `RISK_MIGRATION_DATABASE_URL` (Key Vault-reference).

## Key Vault-secrets, som skal oprettes manuelt

Secretværdier ligger aldrig i repository eller parameterfiler. Opret dem i miljøets Key Vault (navn: output `keyVaultName`):

| Secret | Indhold | Bruges af |
|---|---|---|
| `postgres-admin-password` | Password til serverens administratorlogin (`riskadmin`). | `deploy.sh` (sendes som secure parameter) |
| `risk-migration-database-url` | `postgresql+psycopg://<migrationsrolle>:<pw>@<server>.postgres.database.azure.com:5432/risk_mvp?sslmode=require`. Privilegeret rolle, som ejer skemaet (se F2-02 i runbook). | Job `migrate` |
| `risk-database-url` | Samme format med en LOGIN-rolle, der er **medlem af `risk_app`**. Den må ikke være owner, superuser eller BYPASSRLS. | Backend |
| `risk-identity-resolver-database-url` | Samme format med en LOGIN-rolle, der er **medlem af `risk_identity_resolver`**. | Backend (`GET /me`) |

Den person eller pipeline, der opretter secrets, skal have rollen »Key Vault Secrets Officer« på vaulten. Pipeline-identiteten skal have »Key Vault Secrets User« for at kunne læse `postgres-admin-password`.

## Bootstrap (første gang pr. miljø)

```bash
RG=rg-risk-dev; ENV=dev
export RISK_ACR_NAME=<acr> RISK_ACR_RESOURCE_GROUP=<acr-rg> RISK_ENTRA_CLIENT_ID=<spa-client-id>
export RISK_BACKEND_IMAGE=<acr>.azurecr.io/risk-backend@sha256:<digest>
export RISK_FRONTEND_IMAGE=<acr>.azurecr.io/risk-frontend@sha256:<digest>
export RISK_POSTGRES_ADMIN_PASSWORD="$(openssl rand -base64 32)"

# 1. Infrastruktur uden apps og job (Key Vault-secrets findes endnu ikke)
az deployment group create -g "$RG" -f infra/bicep/main.bicep -p infra/bicep/env/$ENV.bicepparam \
  -p deployApps=false deployMigrationJob=false

# 2. Gem administratorpassword og migrations-URL i Key Vault (output keyVaultName)
az keyvault secret set --vault-name <keyVaultName> --name postgres-admin-password --value "$RISK_POSTGRES_ADMIN_PASSWORD"
az keyvault secret set --vault-name <keyVaultName> --name risk-migration-database-url --value '<url>'

# 3. Migrationsjob og første migration (opretter skema og rollerne risk_app m.fl. – 02b/0002)
az deployment group create -g "$RG" -f infra/bicep/main.bicep -p infra/bicep/env/$ENV.bicepparam \
  -p deployApps=false deployMigrationJob=true
az containerapp job start -g "$RG" -n job-risk-$ENV-migrate

# 4. Opret LOGIN-roller (IN ROLE risk_app / risk_identity_resolver) og deres secrets (runbook §3.3)

# 5. Almindelig deploy: migration → apps → smoke test
infra/bicep/deploy.sh $ENV "$RG" "$RISK_BACKEND_IMAGE" "$RISK_FRONTEND_IMAGE"
```

## Deploy og digest-promovering

Images refereres **altid** med digest (`<acr>.azurecr.io/risk-backend@sha256:<64 hex>`):
- `main.bicep` afviser tags med `fail()`.
- `deploy.sh` validerer formatet med et regulært udtryk og kontrollerer efter deploy, at apps kører præcis de forventede digests.

`.github/workflows/release.yml` gør følgende:
1. Bygger begge images én gang og laver SBOM (Syft, CycloneDX).
2. Scanner med Trivy (HIGH/CRITICAL, ignore-unfixed) før push.
3. Pusher til ACR og læser digests fra registry (`RepoDigests`).
4. Kører `deploy.sh` for `dev` → `test` → `prod` med de samme digests. `prod` kræver godkendelse i GitHub environment.

`deploy.sh` udfører:
1. Deploy med `deployApps=false`. Infrastruktur og migrationsjob opdateres, og kørende apps berøres ikke.
2. `az containerapp job start` på `migrate`. Scriptet venter på `Succeeded`, og en fejl stopper releasen, før apps skifter.
3. Deploy med `deployApps=true`. Den nye revision får trafik, når readiness-proben er grøn (Single revision mode).
4. Smoke test af `https://<frontend-fqdn>/healthz` og `https://<frontend-fqdn>/api/v1/health/ready` via nginx-proxyen.

GitHub-opsætning (ingen client secrets, kun OIDC):
- Environments: `release-build`, `dev`, `test` og `prod`. `prod` har required reviewers.
- Secrets med ID'er: `AZURE_CLIENT_ID`, `AZURE_TENANT_ID` og `AZURE_SUBSCRIPTION_ID`.
- Vars: `ACR_NAME` og `ACR_RESOURCE_GROUP` (repository) samt `AZURE_RESOURCE_GROUP` og `ENTRA_CLIENT_ID` (pr. environment).
- Federated credentials: subject `repo:<org>/<repo>:environment:<navn>`.
- Rettigheder:
  - `release-build`: `AcrPush` på ACR.
  - Deploy-identiteter: »Contributor« og »User Access Administrator« (eller »Role Based Access Control Administrator« begrænset til AcrPull og Key Vault Secrets User) på miljøets resource group, rolletildeling på ACR samt »Key Vault Secrets User« på miljøets vault.

Samme digest kan bruges i en dedikeret kundeinstallation. Kun parametre og Key Vault-indhold er forskellige (06 Fase 12 exit).

## Validering lokalt (uden Azure CLI på værten)

```bash
docker run --rm -v "$PWD/infra/bicep:/bicep" mcr.microsoft.com/azure-cli sh -c '
  az bicep install >/dev/null 2>&1
  az bicep build --file /bicep/main.bicep --stdout >/dev/null && az bicep lint --file /bicep/main.bicep
  for e in dev test prod; do az bicep build-params --file /bicep/env/$e.bicepparam --stdout >/dev/null && echo "$e OK"; done'
```

## Bemærkninger og begrænsninger

- **Key Vault** har offentligt endpoint (RBAC og soft delete). Private endpoint kan tilføjes, når kunden kræver det.
- **PostgreSQL:** geo-redundant backup kan kun vælges, når serveren oprettes. HA kræver GeneralPurpose eller MemoryOptimized.
- **Netværk:** `postgresPrivateAccess=false` giver offentlig adgang begrænset af `postgresFirewallRules`. Det anbefales kun til midlertidig fejlsøgning.
- **Custom domain** kræver et certifikat i Container Apps-miljøet (`customDomainCertificateId`).
