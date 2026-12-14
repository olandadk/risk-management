# Driftsrunbook – Risk Management MVP

Status: Fase 12 (06 §6, Gate E og Gate F) · Dato: 2026-12-13.

Kilder:
- 01 §23.3 og §23.5
- 03 »Security and operations« og »Release gates«
- 06 §3.1
- `infra/bicep/README.md`

Runbooken beskriver drift af den synkrone MVP. Der er ingen worker, kø, outbox eller polling.

## 1. Miljøer

| Miljø | Formål | Resource group (eksempel) | Godkendelse ved deploy |
|---|---|---|---|
| `dev` | Udvikling og verifikation af driftsforudsætninger (fx F2-02). | `rg-risk-dev` | Nej |
| `test` | Accepttest, performance i Azure og restore-øvelser. | `rg-risk-test` | Nej (følger efter dev) |
| `prod` | Produktion (SaaS eller dedikeret installation). | `rg-risk-prod` | Ja (GitHub environment `prod`) |

Hvert miljø indeholder:
- Container Apps-miljø med `frontend` (ekstern ingress) og `backend` (kun intern ingress).
- Job `migrate`.
- PostgreSQL Flexible Server 16 med private access.
- Key Vault, user-assigned managed identity, Log Analytics og Application Insights.

Miljøerne er fuldt adskilt og deler kun ACR'en. Dimensionering findes i `infra/bicep/README.md`.

## 2. Secrets, Key Vault og managed identity

- **Ingen secrets i repository:** Parameterfilerne indeholder ingen secrets. Gitleaks i CI (`security`-jobbet) og `scripts/security-scan.sh` håndhæver det. Undtagelser registreres med fingerprint og begrundelse i `.gitleaksignore`.
- **Managed identity:** Container Apps og jobbet `migrate` bruger miljøets user-assigned managed identity:
  - `AcrPull` på ACR.
  - »Key Vault Secrets User« på miljøets Key Vault.
  - Secrets refereres versionsløst (`keyVaultUrl`). Rotation slår igennem ved næste revision/genstart. Ved rotation: opdatér secret, og kør `az containerapp revision restart`.
- **Secrets pr. miljø:**
  - `postgres-admin-password`
  - `risk-migration-database-url`
  - `risk-database-url`
  - `risk-identity-resolver-database-url`

  Se `infra/bicep/README.md`. `APPLICATIONINSIGHTS_CONNECTION_STRING` sættes direkte fra Application Insights-ressourcen som secretRef.
- **Pipeline:** GitHub Actions logger ind med OIDC (federated credentials). Repository indeholder kun ID'er. Ingen client secrets.
- **Databaseroller:** Runtime-forbindelsen bruger en LOGIN-rolle, som er medlem af `risk_app`. Den er ikke owner, superuser eller BYPASSRLS (03). `GET /me` bruger en LOGIN-rolle i `risk_identity_resolver`, som kun har EXECUTE på identitetsfunktionerne.

## 3. Deploy, migration og digest-promovering

### 3.1 Release-flow

`.github/workflows/release.yml` køres ved tag `v*` eller manuelt.

1. **Build:**
   - Backend- og frontend-image bygges én gang (`--pull`).
   - Non-root kontrolleres.
   - SBOM laves med Syft (CycloneDX, artefakt `release-sbom-cyclonedx`).
   - Trivy-scan (HIGH/CRITICAL, ignore-unfixed) kører **før** push.
   - Images pushes til ACR, og digests læses fra registry.
2. **dev → test → prod:** Hvert miljø kører `infra/bicep/deploy.sh <env> <rg> <backend@sha256> <frontend@sha256>` med de **samme** digests:
   1. Infrastruktur og job `migrate` opdateres med `deployApps=false`. Apps er uændrede.
   2. Job `migrate` kører `alembic -c alembic.ini upgrade head`. Fejl stopper releasen, før apps skifter.
   3. Apps opdateres til de nye digests. Ny revision får trafik, når readiness er grøn.
   4. Scriptet kontrollerer, at apps kører de forventede digests.
   5. Smoke test: `https://<frontend>/healthz` og `https://<frontend>/api/v1/health/ready` via proxyen.

Rollback af app: kør `deploy.sh` med de forrige digests (findes i workflow-summary). Migrationer er fremadrettede. Et skemarollback kræver restore (§5) eller en ny migration og besluttes som hændelse.

### 3.2 Migrationsjob og F2-02 (deploy-verifikation i dev)

02b/migration 0002 opretter klyngerollerne `risk_identity_definer` (NOLOGIN **BYPASSRLS**), `risk_identity_resolver` og `risk_app`. Den sætter også ejerskab og grants. Migrationsrollen skal derfor have `CREATEROLE` og kunne oprette en rolle med `BYPASSRLS`. I PostgreSQL 16 kræver det, at rollen selv har `BYPASSRLS`.

På Azure Flexible Server er administratoren medlem af `azure_pg_admin` og er **ikke** superuser. Det er **ikke verificeret**, at administratoren kan oprette roller med BYPASSRLS. Kontraktpunkt **F2-02 er ÅBENT**.

Verifikation i dev (før første migration):

```sql
-- Som administrator (riskadmin) mod databasen risk_mvp:
SELECT rolname, rolsuper, rolcreaterole, rolbypassrls FROM pg_roles WHERE rolname = current_user;
BEGIN;
CREATE ROLE f202_probe NOLOGIN BYPASSRLS;   -- skal lykkes
ALTER ROLE f202_probe NOBYPASSRLS;
ROLLBACK;                                   -- efterlader intet
SHOW azure.extensions;                      -- skal indeholde PGCRYPTO
```

Kør derefter job `migrate`, og verificér resultatet med katalogforespørgslerne fra drillen (§5.3):
- FORCE RLS på alle tenanttabeller.
- SECURITY DEFINER-funktioner ejes af `risk_identity_definer` med pinnet `search_path`.
- EXECUTE er kun givet til `risk_identity_resolver`.

Registrér resultatet i `docs/contract-register.md` (F2-02).

Fejler `CREATE ROLE ... BYPASSRLS`, stoppes deploy. Løsningen kræver en change request (06 §11), fx rolleopsætning via Azure-support eller en ændret definer-model. Opfind ikke en workaround i migrationerne.

### 3.3 Første opsætning af LOGIN-roller (efter første migration)

```sql
CREATE ROLE risk_app_login LOGIN PASSWORD '<genereret>' IN ROLE risk_app;
CREATE ROLE risk_resolver_login LOGIN PASSWORD '<genereret>' IN ROLE risk_identity_resolver;
```

Gem URL'erne (`...?sslmode=require`) som `risk-database-url` og `risk-identity-resolver-database-url`.

Serveren har private access. SQL køres derfor fra en maskine med adgang til VNet'et (jumpbox eller VPN) eller fra en midlertidig Container Apps-job med `postgres:16-alpine` i miljøet.

### 3.4 Onboarding af ny tenant (ONB-007, Fase 12b)

Leverandøren opretter nye tenants og deres første virksomhedsadministrator med Container Apps Job `job-risk-<env>-provision` (`CR-2026-12-14-onb007-tenant-provisioning`). Selvregistrering findes ikke, og manuel SQL må ikke bruges.

**Sådan virker jobbet:**
- Det kører `python -m app.provisioning provision-tenant` med samme image digest som backend.
- Det bruger runtime-rollen under FORCE RLS og resolver-rollen. Migrations- eller administratorrollen bruges ikke.
- Tenant, profil, TENANT_ADMIN-rolle og audit (`tenant.provisioned`, `tenant_member.created`) oprettes i én transaktion.
- Tenanten fastlåses til den seneste publicerede produktskabelon (B4). Matrix og kataloger instantieres ved første brug.

**Forudsætninger:**
1. Kundens Entra tenant-ID (`tid`) og den første administrators object ID (`oid`). For Olanda:

   ```bash
   az account show --query tenantId -o tsv
   az ad user show --id <upn> --query id -o tsv
   ```

   For kunder leverer kunden begge værdier. Leverandøren har ingen Graph-adgang til kundens directory.
2. SaaS: kundens administrator har givet admin consent til den centrale app (IAM-015). Dedikeret installation: kundens app-registreringens client ID.
3. Kørsel kræver ret til at opdatere og starte jobbet i miljøets resource group. Starten logges i Azure Activity Log.

**Kørsel:**

```bash
RG=rg-risk-dev; JOB=job-risk-dev-provision
VARS=(RISK_PROVISION_CODE RISK_PROVISION_NAME RISK_PROVISION_ENTRA_DIRECTORY_ID RISK_PROVISION_ADMIN_OBJECT_ID
      RISK_PROVISION_ADMIN_DISPLAY_NAME RISK_PROVISION_ADMIN_EMAIL RISK_PROVISION_ADMIN_LANGUAGE
      RISK_PROVISION_DEDICATED_ENTRA_CLIENT_ID)

# 1. Input som miljøvariabler (værdier med mellemrum skal citeres; e-mail er valgfri, B3)
az containerapp job update -g "$RG" -n "$JOB" -o none --set-env-vars \
  "RISK_PROVISION_CODE=OLANDA" "RISK_PROVISION_NAME=Olanda ApS" \
  "RISK_PROVISION_ENTRA_DIRECTORY_ID=<tid>" "RISK_PROVISION_ADMIN_OBJECT_ID=<oid>" \
  "RISK_PROVISION_ADMIN_DISPLAY_NAME=<visningsnavn>" "RISK_PROVISION_ADMIN_LANGUAGE=da"
#    Dedikeret installation: tilføj "RISK_PROVISION_DEDICATED_ENTRA_CLIENT_ID=<client-id>".

# 2. Start og vent
EXEC=$(az containerapp job start -g "$RG" -n "$JOB" --query name -o tsv)
while S=$(az containerapp job execution show -g "$RG" -n "$JOB" --job-execution-name "$EXEC" --query properties.status -o tsv)
      [[ $S != Succeeded && $S != Failed && $S != Stopped ]]; do sleep 10; done; echo "$EXEC: $S"

# 3. Resultat (én JSON-linje; Log Analytics er 1–5 min forsinket)
LAW=$(az monitor log-analytics workspace list -g "$RG" --query "[0].customerId" -o tsv)
az monitor log-analytics query -w "$LAW" -o table --analytics-query \
  "ContainerAppConsoleLogs_CL | where ContainerGroupName_s startswith '$EXEC' and Log_s has '\"result\"' | project TimeGenerated, Log_s"

# 4. Fjern input igen (personoplysninger skal ikke blive stående i jobkonfigurationen)
az containerapp job update -g "$RG" -n "$JOB" -o none --remove-env-vars "${VARS[@]}"
```

**Resultat og exitkoder:**

| Exitkode | `result` | Betydning og handling |
|---|---|---|
| 0 | `created` | Tenant og administrator er oprettet. Administratoren logger ind, og opsætningsguiden tilbydes. |
| 0 | `already_provisioned` | Samme kode, directory, administrator og app-model findes allerede. Intet er ændret. |
| 2 | `invalid` | Ugyldigt input (`field` angiver argumentet) eller manglende databasekonfiguration. Intet er ændret. |
| 3 | `conflict` | Koden eller directory'et bruges af en anden tenant, eller administratoren er forskellig. Intet er ændret. Kontrollér input. |
| 4 | `no_published_template` | Der findes ingen publiceret produktskabelon. Intet er ændret. |
| 1 | `error` | Uventet fejl (kun fejltypen vises). Se backendlogs og correlation (`request_id` = execution-navnet). |

Jobbet kører med `replicaRetryLimit: 0`. En genkørsel med samme input er sikker, fordi kommandoen er idempotent.

**Efterkontrol:** Administratoren åbner frontend-URL'en og logger ind. `GET /api/v1/me` skal give 200 med tenanten som `TENANT_ADMIN`. Administratoren tilføjer derefter øvrige brugere via »Medlemmer« (`createTenantMember`).

**Uden for scope** (kræver særskilt beslutning): suspendering eller lukning af tenants og rettelse af `code` eller directory efter provisionering. Navnet kan rettes af administratoren (`updateTenant`).

## 4. Backup og PITR pr. miljø

Azure Database for PostgreSQL Flexible Server tager automatisk fulde backups og WAL-backups. Point-in-Time Restore (PITR) er muligt inden for retention.

| Miljø | PITR-retention | Geo-redundant backup | HA | RPO | RTO |
|---|---|---|---|---|---|
| dev | 7 dage | Nej | Nej | fastsættes pr. installation | fastsættes pr. installation |
| test | 14 dage | Nej | Nej | fastsættes pr. installation | fastsættes pr. installation |
| prod | 35 dage | Ja | Zone-redundant | fastsættes pr. installation | fastsættes pr. installation |

01 §23.5 og 03 fastsætter **ikke** RPO og RTO i MVP. De dokumenteres og godkendes pr. installationsmodel (SaaS eller dedikeret), før produktion. Det samme gælder residency, retention og kundens ansvar.

Bemærk:
- Geo-redundant backup kan kun vælges, når serveren oprettes.
- Applikationsdata opbevares uden automatisk sletning i MVP (01 §23.5).

## 5. Restore

### 5.1 Azure PITR (primær procedure)

1. Fastlæg genskabelsestidspunktet (UTC) ud fra hændelsen. Brug correlation-id'er og Application Insights (§7).
2. Gendan til en **ny** server. Den eksisterende server overskrives aldrig:

   ```bash
   az postgres flexible-server restore -g <rg> --name <ny-server> --source-server <server> \
     --restore-time "2026-12-13T10:15:00Z"
   ```

   Ved regionalt udfald i prod: `az postgres flexible-server geo-restore ... --location <parret region>`.
3. Kontrollér den gendannede server:
   - Klyngeroller (`risk_app`, `risk_identity_resolver`, `risk_identity_definer` og LOGIN-roller) følger med en PITR af hele serveren.
   - `alembic_version` er korrekt.
   - Kør katalogkontrollerne fra §5.3.
4. Peg `risk-database-url`, `risk-identity-resolver-database-url` og `risk-migration-database-url` på den nye server. Netværk og private DNS skal være det samme VNet.
5. Genstart backend-revisionen (`az containerapp revision restart`). Kør smoke test (`/api/v1/health/ready`).
6. Den gamle server bevares til efterforskning og slettes først efter godkendelse.

### 5.2 Logisk dump/restore (pg_dump/pg_restore)

Bruges til migrering mellem installationer og til drillen.

- `pg_dump` af én database indeholder **ikke** klyngeroller.
- Rollerne oprettes af 02b (migration 0002) eller gendannes med `pg_dumpall --roles-only` fra kildeklyngen.
- Rollerne skal findes **før** `pg_restore`, ellers mister objekter ejere og grants.

### 5.3 Lokal backup/restore-drill (evidens for Gate F)

`scripts/backup-restore-drill.sh` kører mod den lokale Docker-PostgreSQL:

1. Opretter en frisk kildedatabase og kører `alembic upgrade head`.
2. Indsætter data via runtime-rollen med tenantkontekst: 3 tenants, 15 brugere, 6 enheder, 30 risici og 18 vurderinger.
3. Tager `pg_dump -Fc` og laver `pg_restore` i en tom database.
4. Verificerer:
   - `alembic_version`
   - tabeller og rækketal
   - RLS/FORCE RLS og ejer pr. tabel
   - policies
   - funktionsejer, SECURITY DEFINER, `search_path` og EXECUTE-ACL
   - tabelgrants
   - schema-ACL
   - `security_invoker`-views
   - triggere
   - RLS fail-closed: runtime-rollen ser 0 rækker uden `app.tenant_id` og præcis tenantens egne rækker med kontekst.
5. Rydder op.

```bash
RISK_TEST_DATABASE_URL=postgresql+psycopg://risk_owner:local_dev_password@localhost:5432/risk_mvp \
  scripts/backup-restore-drill.sh
```

**Evidens, kørsel 2026-12-13** (Apple M4, Docker Desktop 10 CPU/8 GiB, PostgreSQL 16.16 i `postgres:16-alpine`, Alembic head `0006`):

| Måling | Resultat |
|---|---|
| `pg_dump -Fc` | 97–102 ms (ca. 282 KB) |
| `pg_restore` | 577–786 ms |
| Kontroller | 18/18 OK – »DRILL BESTÅET« (tre kørsler) |

Tiderne gælder et lille datasæt og er ikke et RTO-estimat. RTO for Azure PITR afhænger af databasestørrelse og WAL-mængde. Den måles ved en restore-øvelse i `test`, før produktion.

## 6. Sikkerhedsscanning

| Scanner | CI (`ci.yml`) | Lokalt (`scripts/security-scan.sh`) | Fejlkriterium |
|---|---|---|---|
| Gitleaks v8.30.1 | job `security` (hele historikken) | ja | Ethvert fund (undtagelser i `.gitleaksignore`) |
| Semgrep 1.188.0 (`p/python`, `p/typescript`, `p/react`, `p/dockerfile`) | job `security` | ja | Ethvert blokerende fund |
| pip-audit 2.10.1 (`uv export --frozen --no-dev`) | job `security` | ja | Kendt sårbarhed |
| `npm audit --omit=dev --audit-level=high` | job `security` | ja (via `scripts/npm-docker.sh`) | high/critical |
| Trivy 0.77.0 config | job `security` | ja | HIGH/CRITICAL misconfiguration (Dockerfiles; Bicep understøttes ikke af Trivy) |
| Trivy 0.77.0 image | job `images` og `release.yml` (før push) | ja | HIGH/CRITICAL med tilgængelig rettelse |
| Syft v1.57.2 SBOM (CycloneDX) | artefakter `sbom-cyclonedx` og `release-sbom-cyclonedx` | `build/sbom/*.cdx.json` | – |

- Scannerversionerne er fastlåst og ens i CI og lokalt.
- Afvigelser kræver godkendelse (Gate E) og dokumenteres med pakke, CVE, rettet version og begrundelse.
- Base-images genopbygges med `--pull`, så OS-rettelser kommer med.

## 7. Hændelseshåndtering (grundlag)

- **Correlation-id:** Hvert svar har headeren `X-Correlation-ID`, og hver struktureret logpost har feltet `correlationId`. Søg på id'et i Application Insights (`requests`, `traces`, `exceptions`) eller i Log Analytics (`ContainerAppConsoleLogs_CL`).
- **Telemetri:** OpenTelemetry til Application Insights aktiveres kun, når `APPLICATIONINSIGHTS_CONNECTION_STRING` er sat. Query-strenge, headers, tokens og brugerindhold redigeres væk.
- **Første skridt ved udfald:**
  1. `/api/v1/health/ready` via frontend. 503 betyder, at databasen ikke kan nås.
  2. Revisionens status: `az containerapp revision list`.
  3. Seneste execution af job `migrate`.
  4. Serverstatus og metrikker for PostgreSQL.
- **Rate limits:** `429` med `Retry-After` på import og rapport er forventet adfærd ved belastning. Grænsen gælder pr. replika.
- **Sikkerhedshændelser:**
  - Ved mistanke om lækket secret: rotér secret i Key Vault, og genstart revisionen.
  - Ved mistanke om lækket database-password: `ALTER ROLE ... PASSWORD`, og opdatér secret.
  - Ved mistanke om cross-tenant-adgang: bevar logs og database (PITR-kopi), og eskalér til produktejer.
- **Anonymisering (GDPR):** sker kun via `anonymizeTenantUser`. Den auditlogges og skrives i `user_anonymization_events`. Direkte SQL-ændringer i produktion er ikke tilladt.

## 8. Åbne driftspunkter

- **F2-02:** BYPASSRLS/CREATEROLE på Flexible Server verificeres i dev (§3.2).
- **Første tenant (ONB-007):** provisioneres med job `provision` efter første fulde deploy (§3.4).
- **RPO/RTO, residency og retention:** fastsættes pr. installation og godkendes før produktion (§4).
- **PITR-øvelse i Azure `test`:** gennemføres og tidsmåles, før prod.
- **Performance i Azure:** måles i `test` (lokal måling: `backend/perf`, F12-07).

## Tillæg: `max_locks_per_transaction` (F12-12)

Bicep sætter `max_locks_per_transaction = 256` på Flexible Server, fordi `assign_assessment_version()` tager én advisory lock pr. gemt vurdering, og en atomisk Excel-import kan gemme op til ca. 1.000 vurderinger i én transaktion.

Parameteren er statisk og kræver en genstart af serveren. Planlæg genstarten i et servicevindue efter første deploy, og kontrollér værdien med `SHOW max_locks_per_transaction;`.
