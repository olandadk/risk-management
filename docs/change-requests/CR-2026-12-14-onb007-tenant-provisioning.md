# CR-2026-12-14-onb007-tenant-provisioning

Status: **GODKENDT og IMPLEMENTERET**. B1–B6 er godkendt af produktejer 2026-12-14 og leveret i Fase 12b (`docs/change-requests/plan-Fase 12b.md`, afslutningsrapport §8). Gate A–E er bestået. 03 og 06 er ændret med nye hashes. 01, 02, 02b, 04, 05 og 07 er uændrede. · Dato: 2026-12-14 · Registerpunkt: `F12-13` (`docs/contract-register.md` §2l).

```text
CR-ID:                 CR-2026-12-14-onb007-tenant-provisioning
Titel:                 Leverandørstyret provisionering af SaaS-tenant og første TENANT_ADMIN (ONB-007)
Baggrund:              Se §1. ONB-007 er ikke implementeret; første login i et nyt miljø ender i 403 NO_ACTIVE_PROFILE.
Berørte krav-ID'er:    ONB-007 (primær); ONB-001, ONB-008 (via eksisterende lazy instantiering, F5-01);
                       IAM-001, IAM-002, IAM-010, IAM-011, IAM-015; 01 §2 »Tenant-model: leverandørstyret tenantoprettelse i MVP«.
Berørte SQL-objekter:  Ingen ændring. Bruger eksisterende tabeller tenants, users, tenant_user_roles og audit_events
                       med eksisterende grants (02b: risk_app) og RLS-policies (02).
Berørte OpenAPI:       Ingen (ingen HTTP-flade; 04 uændret).
Berørte UX-ID'er:      Ingen (leverandørfunktionen har ingen brugerflade i MVP; 05 uændret).
Sikkerhed og tenant:   Se §5.
Datamigration/rollback: Ingen migration. Se §8.
Testændringer:         Se §7.
Dokumenter der opdateres (efter godkendelse): 03 (én linje under »Security and operations«), 06 §2.1 hash + §6 Fase 12-tillæg + §12,
                       contract-register.md, docs/operations/runbook.md, infra/bicep (nyt jobmodul), denne CR.
Godkendt af / dato:    Produktejer, 2026-12-14 (B1–B6 godkendt som anbefalet, se §9)
```

## 1. Baggrund og hul

ONB-007 kræver: *»Nye SaaS-tenants skal i MVP oprettes af produktleverandøren via en administrationsfunktion med tenantnavn og første virksomhedsadministrator. Selvbetjent registrering indgår ikke i MVP.«* 01 §2 fastlægger desuden »leverandørstyret tenantoprettelse i MVP«.

Funktionen er ikke implementeret, og den er ikke kontraktsat ud over kravet:

- **04:** Der findes ingen operation, der opretter en tenant. `createTenantMember` kræver en eksisterende tenant og en TENANT_ADMIN.
- **03:** Ingen komponent er beskrevet til leverandørprovisionering.
- **05:** Der er ingen UX for leverandøren.
- **Backend og drift:** Der er ingen kommando, intet script og intet job.

Konsekvensen viste sig under forberedelsen af den første Azure-udrulning (2026-12-14). Et nyt miljø har ingen tenants. Den første Entra-login ender derfor i `GET /me → 403 NO_ACTIVE_PROFILE`, og hverken Olanda eller en kunde kan tages i brug. Den eneste vej i dag er manuel SQL fra en maskine i VNet'et som serveradministrator. Den vej:

- giver ingen audit;
- springer applikationens validering over;
- kræver administratorpasswordet;
- kan ikke gentages ens fra installation til installation.

Kontraktpunktet blev ikke fanget af Gate F ved Fase 12. Det blokerer første kundeonboarding, herunder Olanda selv, men ikke selve udrulningen.

Det, der allerede findes og genbruges uændret:

- **RLS tillader oprettelsen allerede.** 02-policyen `tenant_scope_tenants` (`USING/WITH CHECK id = app.tenant_id`) tillader runtime-rollen `risk_app` at indsætte præcis den tenant, hvis id er sat i `app.tenant_id`. 02b giver `risk_app` `INSERT` på alle tabeller. Der kræves ingen ny rolle, grant eller SECURITY DEFINER-funktion.
- **Standardkonfiguration (ONB-001/ONB-008).** F5-01 instantierer matrix v1, kategorier og objectives fra produktskabelonen lazy ved første Fase 5-kald (audit `tenant_template.instantiated`). Provisioneringen behøver derfor kun at oprette tenant, profil og rolle.
- **Identitetsmatch.** Matchet sker på Entra tenant-ID + `oid` (06 Fase 3; `uq_users_entra_identity`) og aldrig på e-mail. `createTenantMember` bruger `tenants.entra_directory_id` som medlemmernes `entra_tenant_id`. Den skal derfor sættes ved provisioneringen.

## 2. Forslag (Løsning A, anbefalet): operatørkommando kørt som Container Apps Job

En **CLI-kommando i backend-imaget**, `python -m app.provisioning provision-tenant`, som leverandøren kører som det manuelle Container Apps Job `job-risk-<env>-provision` i miljøet. Jobbet bruger samme image digest som backend (Gate F) og samme managed identity.

### 2.1 Input (argumenter)

| Argument | Påkrævet | Validering (kilde) | Kolonne |
|---|---|---|---|
| `--code` | ja | `^[A-Z0-9][A-Z0-9_-]{1,30}$` (02 `tenants.code` CHECK; unik `uq_tenant_code`) | `tenants.code` |
| `--name` | ja | ikke blank (02) | `tenants.name` |
| `--entra-directory-id` | ja | UUID; unik når sat (`uq_tenant_entra_directory`) | `tenants.entra_directory_id` |
| `--admin-object-id` | ja | UUID (Entra `oid` for den første administrator) | `users.entra_object_id` |
| `--admin-display-name` | ja | ikke blank | `users.display_name` |
| `--admin-email` | nej (B3) | e-mailformat som 04 `TenantMemberCreate.email` | `users.email` |
| `--admin-language` | nej, standard `da` | `da`/`en` (02 `preferred_language`) | `users.preferred_language` |
| `--dedicated-entra-client-id` | nej (B5) | UUID; sætter `uses_central_saas_app = false` (02 `ck_tenant_entra_model`, IAM-015) | `tenants.entra_client_id` |

`users.entra_tenant_id` sættes til `--entra-directory-id`, fordi IAM-011 kræver, at profilen tilhører præcis én tenant.

### 2.2 Forløb: én transaktion med runtime-rollen

1. Forbindelsen bruger `RISK_DATABASE_URL`, altså LOGIN-rollen i `risk_app`. Kommandoen bruger **ikke** migrationsrollen og ikke en administrator.
2. Nyt tenant-id (UUID v4) og `SET LOCAL app.tenant_id = <id>` i en eksplicit transaktion. Det er samme mønster som `tenant_transaction`.
3. `INSERT tenants`:
   - `status = 'active'`;
   - `template_version_id` efter B4;
   - `onboarding_completed_at = NULL`, så opsætningsguiden tilbydes ved første login (ONB-002, F11-01).
4. `INSERT users` med `status = 'active'`.
5. `INSERT tenant_user_roles` med `role = 'tenant_admin'` og `granted_by = NULL` (leverandøren har ingen profil i tenanten).
6. `audit_events` i samme transaktion. `actor_user_id = NULL` er tilladt i 02 og betyder leverandøren/systemet.
   - `tenant.provisioned` (ny action-konstant, ingen enum) på objektet `tenant`. `after` indeholder `{code, name, entraDirectoryId, usesCentralSaasApp, templateVersionId}`.
   - Den eksisterende `tenant_member.created` for administratoren. `after` indeholder `{role: "TENANT_ADMIN", isActive: true}` og ingen e-mail, som i F12-04/F12-06.
   - `correlation_id` er jobbets execution-id.
7. Commit. Kommandoen skriver én linje JSON til stdout: `{"tenantId": …, "adminUserId": …, "result": "created"}`. Linjen indeholder ingen PII.

### 2.3 Idempotens og fejl

- **Genkørsel med identisk input** (samme `code`, `entra-directory-id` og `admin-object-id`): kommandoen ændrer intet, afslutter med kode 0 og `result: "already_provisioned"`. Opslaget sker via `uq_tenant_entra_directory`. Fordi RLS kræver kendt tenant-id, slås den eksisterende tenant op gennem identitetsresolveren (`resolve_identity_tenants(tid, oid)`, som allerede er kontraktsat). Der sker intet bredt opslag på tværs af tenants.
- **Konflikt** (`code` eller directory allerede brugt med andre data): kommandoen afslutter med kode 3 og en neutral meddelelse. Transaktionen rulles tilbage, og der efterlades ingen delvise rækker.
- **Valideringsfejl:** afslutter med kode 2, før der oprettes en forbindelse.

### 2.4 Infrastruktur og drift

- Nyt Bicep-modul `modules/provisionJob.bicep`: manuel trigger, `replicaRetryLimit: 0`, samme identitet og samme digest som backend.
- Jobbet får secrets fra Key Vault:
  - `risk-database-url`: runtime-rollen til skrivning.
  - `risk-identity-resolver-database-url`: kun EXECUTE på `resolve_identity_tenants`, til idempotensopslaget i §2.3.
- Ingen af dem giver migrations- eller administratorrettigheder.
- Ny `main.bicep`-parameter `deployProvisionJob` (standard `true`).
- Kørsel:

  ```bash
  az containerapp job start -g <rg> -n job-risk-<env>-provision --args provision-tenant --code … --name …
  ```

  Den præcise syntaks og eventuel YAML-override fastlægges i runbooken.
- Runbook §3.4 »Onboarding af ny tenant«:
  1. Indhent kundens Entra tenant-ID og administratorens `oid`. For Olanda: `az ad user show --id <upn> --query id`. For kunder leverer kunden værdierne.
  2. Kundens administrator giver admin consent til den centrale app (IAM-015).
  3. Kør jobbet.
  4. Kontrollér, at administratoren kan logge ind, og at `getMe` viser tenanten med TENANT_ADMIN.
  5. Opsætningsguiden tilbydes.

## 3. Afviste alternativer

| Alternativ | Begrundelse for afvisning |
|---|---|
| **B. HTTP-endpoint til leverandøradministration** (fx `POST /admin/tenants`) | Kræver ny OpenAPI-operation og en leverandør-/platformrolle. Det strider mod den låste rollemodel, som kun har TENANT_ADMIN, MEMBER, UNIT_ADMIN og USER (CLAUDE.md, 06 §3), og kræver en ny autentifikationsmodel for leverandøren. Det åbner også en internetvendt flade med cross-tenant-rettighed. |
| **C. Manuel SQL via psql-job i VNet** (status quo) | Ingen applikationsaudit eller validering. Kræver serveradministratorens password, som omgår RLS-modellen. Kan ikke gentages og er ikke sporbar. |
| **D. SECURITY DEFINER-funktion i 02** | Kræver SQL-ændring og migration. Det skaber en ny privilegeret flade, som ikke er nødvendig, fordi `risk_app` + RLS allerede tillader en tenant-scopet oprettelse. |
| **E. Selvregistrering ved første login** | Eksplicit udelukket af ONB-007 og IAM-004. |

## 4. Kontraktkonsekvens pr. dokument

| Dokument | Ændring ved godkendelse |
|---|---|
| 01 | Ingen. ONB-007 dækker allerede funktionen. Et operatørjob er en »administrationsfunktion« uden brugerflade. |
| 02 / 02b | Ingen. Ingen ny tabel, kolonne, rolle, grant, policy eller seed. |
| 03 | Én linje under »Security and operations«: *»Supplier tenant provisioning (ONB-007) is an operator-run container job using the runtime role under FORCE RLS; no HTTP surface and no supplier role.«* Hashen genberegnes i 06 §2.1. |
| 04 | Ingen. Klienten regenereres ikke. |
| 05 | Ingen. Leverandørens brugerflade er uden for MVP. |
| 06 | Hash for 03 i §2.1 med provenansnote. Fase 12-tillæg 12b med leverance og exitkriterium »Olanda kan provisioneres og logge ind som TENANT_ADMIN i dev«. §12 får en verifikationskommando. Lockfilen opdateres. |
| 07 | Ingen. |

## 5. Sikkerheds- og tenantkonsekvens

- **Ingen ny angrebsflade fra internettet.** Kommandoen kan ikke kaldes via HTTP. Den køres kun i miljøet af en Azure-identitet med ret til at starte jobs i miljøets resource group.
- **Adgangskontrol:**
  - Azure RBAC på resource group-niveau. I dag har Contributor denne ret. En snævrere rolle kan indføres senere.
  - Starten af jobbet logges i Azure Activity Log.
  - Effekten logges i `audit_events` (IAM-010).
- **Least privilege:**
  - Kommandoen kører som runtime-rollen: ikke owner, ikke superuser, ikke BYPASSRLS (03, CP-02).
  - FORCE RLS gælder fuldt ud. Kommandoen kan kun skrive i den tenant, den selv har sat i `app.tenant_id`, og kan ikke læse eller ændre andre tenants.
- **Tenantisolation:**
  - Én tenant pr. transaktion.
  - Unikhed (`uq_tenant_code`, `uq_tenant_entra_directory`) håndhæves af databasen.
  - Konfliktmeddelelser afslører ikke, hvilken tenant der har koden.
- **PII (B3):** jobargumenter, herunder visningsnavn og eventuel e-mail, er synlige for identiteter med læseadgang til miljøets resource group (jobbets execution-historik).
  - Bemærk: 04 `TenantMemberUpdate` har ikke `email`. En e-mail, der udelades ved provisioneringen, kan derfor ikke tilføjes senere via eksisterende operationer.
  - Stdout og logs indeholder ingen PII.
- **Ingen tokens og ingen Graph-kald.** Leverandøren skal ikke have Graph-rettigheder i kundens directory.

## 6. Beslutninger, som kræves af produktejeren

| ID | Spørgsmål | Anbefaling |
|---|---|---|
| **B1** | Godkendes Løsning A (operatørjob uden HTTP-flade) frem for B–E? | Ja, Løsning A. |
| **B2** | Identificeres den første administrator med Entra tenant-ID + `oid`, ikke e-mail eller UPN? | Ja. Det er det stabile identitetsmatch (06 Fase 3), og der kræves ingen Graph-adgang til kundens directory. |
| **B3** | Må `--admin-email` angives, så den står i jobbets execution-historik (kun læsbar for resource group-læsere)? | Ja, som valgfrit argument. Uden e-mail forbliver `users.email` `NULL` permanent, fordi 04 ikke kan opdatere den. |
| **B4** | Fastlåses `tenants.template_version_id` til den seneste publicerede skabelonversion ved provisionering, eller bevares `NULL` (F5-01 tager den seneste publicerede ved første kald)? | Fastlås ved provisionering. Det gør tenantens udgangspunkt sporbart (ONB-008) og upåvirket af en skabelon, der publiceres mellem provisionering og første login. |
| **B5** | Understøtter samme kommando dedikeret installation (`--dedicated-entra-client-id`, IAM-015)? | Ja. Ét værktøj til begge installationsmodeller. |
| **B6** | Leveres som Fase 12-tillæg (»12b«) på egen branch med fuld Gate A–E-verifikation før første kundeonboarding? | Ja. |

Uden for scope, også ved godkendelse:
- suspendering og lukning af tenants (`tenant_status`);
- flere administratorer ved provisionering. Dem tilføjer den første administrator selv via `createTenantMember`;
- leverandørens brugerflade.

## 7. Planlagte tests (ved godkendelse)

Integrationstests mod PostgreSQL 16 med migrationerne 0001–0007:

1. Kommandoen opretter tenant, profil, TENANT_ADMIN-rolle og to audit-hændelser i én transaktion. `audit_events` indeholder ingen e-mail.
2. `getMe` (via `resolve_identity_tenants`) for den provisionerede administrator returnerer tenanten med TENANT_ADMIN. Første Fase 5-kald instantierer skabelonen (F5-01) med den fastlåste `template_version_id` (B4).
3. Genkørsel med identisk input giver `already_provisioned` og ingen nye rækker eller audit-hændelser.
4. Konflikt på `code` eller directory giver exit-kode 3 og ingen delvise rækker. Meddelelsen indeholder ikke den anden tenants data.
5. Valideringsfejl (kode-mønster, blankt navn, ugyldig UUID og sprog) giver exit-kode 2 uden databaseforbindelse.
6. Sikkerhed:
   - forbindelsen er runtime-rollen (`current_user` er hverken owner, superuser eller BYPASSRLS);
   - kommandoen kan ikke læse eller ændre en anden tenant;
   - der findes ingen HTTP-route til provisionering (kontrakttesten »alle 78 operationer« er uændret).
7. Dedikeret tilstand: `uses_central_saas_app = false` med `entra_client_id` sat. `ck_tenant_entra_model` overholdes.
8. Bicep build/lint af `provisionJob.bicep` og `build-params` for dev, test og prod.

## 8. Datamigration og rollback

- Der er ingen Alembic-migration. Head forbliver `0007`.
- **Rollback af koden:** revertér commit'en og redeploy det forrige digest. Allerede provisionerede tenants er almindelige data og bliver stående, ligesom audit, der er append-only.
- **Fejlprovisionering** (forkert navn eller administrator): administratoren retter navnet via `updateTenant` og tilføjer eller deaktiverer administratorer via de eksisterende operationer.
  - En provisioneret tenant med forkert `code` eller directory kan ikke slettes via applikationen. 02 har `ON DELETE RESTRICT` fra brugere og audit.
  - Håndtering af en fejlprovisioneret tenant kræver en særskilt beslutning. Den er uden for denne CR.

## 9. Godkendelse (produktejer, 2026-12-14)

| ID | Beslutning |
|---|---|
| B1 | **Godkendt:** operatørstyret Container Apps Job under FORCE RLS, ingen HTTP-flade (Løsning A). |
| B2 | **Godkendt:** første administrator identificeres med Entra `tid` + `oid`. |
| B3 | **Godkendt:** valgfrit `--admin-email`, udeladt som standard. |
| B4 | **Godkendt:** `tenants.template_version_id` fastlåses til den seneste publicerede skabelonversion ved provisionering. |
| B5 | **Godkendt:** `--dedicated-entra-client-id` understøttes i samme CLI. |
| B6 | **Godkendt:** leveres som Fase 12b på egen branch med fuld Gate A–E-verifikation. |

Næste skridt: implementering følger 06 §11.3 som Fase 12b. Rækkefølgen er:
1. 03 med ny hash i 06 §2.1 og lockfilen.
2. Kode og tests.
3. Runbook og infra.

`F12-13` lukkes, når Fase 12b er verificeret.
