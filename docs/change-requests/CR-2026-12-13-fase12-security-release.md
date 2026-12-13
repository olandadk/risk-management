# CR-2026-12-13-fase12-security-release

Status: **Godkendt og lukket**. F12-01–F12-03 og F12-08, F12-09 og F12-11 er afgjort af produktejer 2026-12-13. F12-04–F12-07, F12-10 og F12-12 er fortolkninger. **Gate F er lukket.** · Fase: 12 · Dato: 2026-12-13 · Plan: `docs/change-requests/plan-Fase 12.md`.

## Kontraktændringer

Der er ændret i 04 (F12-01) og 02 + Alembic `0007` (F12-11, tillæg).

04 (F12-01):
- `'409': Conflict` er tilføjet på `anonymizeTenantUser`.
- Hashen er opdateret i 06 §2.1 med provenansnote.
- 06's hash og CR-listen er opdateret i `scripts/contract-lock.sha256`.
- Frontendklienten er regenereret (`schema.d.ts`), og `api:check` består.

02 (F12-11, tillæg godkendt 2026-12-13):
- `assign_risk_business_id()` bruger `lpad(allocated::text, GREATEST(3, length(allocated::text)), '0')`.
- Rulles ud med Alembic-revision `0007` (frossen kopi `migrations/sql/0007_fix_risk_business_id.sql`, downgrade til baseline-kroppen).
- Hashen er opdateret i 06 §2.1 og lockfilen.

01, 02b, 03, 05 og 07 er uændrede. Alembic head er `0007`.

CR-ID: CR-2026-12-13-fase12-security-release
Titel: Fase 12 – anonymisering, sikkerhedshærdning, performance, drift og release
Baggrund: 06 §6 Fase 12. `anonymizeTenantUser` blev allokeret hertil (F4-06). 04 manglede en statuskode for to afvisninger.
Berørte krav-ID'er: IAM-013, IAM-014, 01 §23.1, §23.3–§23.5, SYNC-004
Berørte SQL-objekter: ingen ændring. Bruger `users`, `user_anonymization_events`, `audit_events` og `idempotency_keys`.
Berørte OpenAPI-operationer/schemas: `anonymizeTenantUser` (+409)
Berørte UX-ID'er: UX-018
Sikkerheds- og tenantkonsekvens:
- Anonymisering afskærer adgangen straks: status er ikke `active`, og OID er erstattet.
- Operationen er tenant-scopet (FORCE RLS) og kun for TENANT_ADMIN.
- 404 ved fremmed tenant eller bruger.
Datamigration og rollback: ingen migration. Anonymisering er irreversibel efter hensigt (IAM-014).
Testændringer: se plan §8 og afsnittet om verifikation nedenfor.
Dokumenter der opdateres: 04, 02 (F12-11), 06 §2.1, `scripts/contract-lock.sha256` og `contract-register.md` §2l.
Godkendt af / dato: Produktejer, 2026-12-13 (F12-01 »CR: tilføj 409«, F12-02 »Label + kort reference«, F12-03 »Ja, erstat OID«; tillæg: F12-11 godkendt med migration `0007`, CP-02/F2-03 formelt lukket, F2-01 accepteret residualrisiko).

## Kontraktpunkter og beslutninger

| ID | Emne | Beslutning |
|---|---|---|
| `F12-01` (LØST, CR) | 04 deklarerede kun 200/401/403/404 på `anonymizeTenantUser`. Der var ingen kode for (a) en profil, der allerede er anonymiseret, og (b) tenantens sidste aktive TENANT_ADMIN (F4-07). | `409 Conflict` er tilføjet (samme mønster som F7-09). Begge tilfælde giver 409 Problem. |
| `F12-02` (LØST, beslutning) | `users.display_name` er NOT NULL og ikke-tom. `UserSummary` har intet statusfelt, så frontend kan ikke selv oversætte. | `Anonymiseret bruger <første 8 hex-tegn af users.id>` (`domain/organization.py::anonymized_display_name`). `users.id` er den anonyme reference. |
| `F12-03` (LØST, beslutning) | Skal koblingen til Entra brydes? | `entra_object_id` erstattes med `gen_random_uuid()`, mens `entra_tenant_id` bevares. Personen kan tilføjes igen som en ny profil (testet). |

## Fortolkninger (uden kontraktændring)

| ID | Emne | Fortolkning |
|---|---|---|
| `F12-04` | Anonymiseringsforløb | Én transaktion med advisory lock på tenantadministratorer (F4-07) og `run_idempotent`. Rækkefølgen er: <br>1. `users` (email/UPN `NULL`, label, ny OID, `status = anonymized`, `anonymized_at = now()`, `deactivated_at = coalesce(…, now())`); <br>2. `user_anonymization_events` (`anonymized`, trimmet begrundelse, `performed_by`); <br>3. gemte idempotenssvar, der nævner brugeren, får navn → label og e-mail → `null` (svarene afspilles stadig ved retry); <br>4. audit `tenant_member.anonymized` med snapshots `{role, isActive, status}`. <br>Begrundelsen ligger kun i `user_anonymization_events`, ikke i audit. Rolle- og enhedsmedlemskabsrækker bevares som historik. Selvanonymisering er tilladt, når en anden aktiv TENANT_ADMIN findes. Blank `reason` → 422 `body.reason` (som F3-06). |
| `F12-05` | Rate limits | Kun på de tre operationer, der deklarerer `429`: `previewRiskImport`, `confirmRiskImport` og `createRiskReport`. <br>- Nøglen er den validerede Entra-identitet `(tid, oid)`. Tælleren ligger i hukommelsen pr. proces (glidende vindue): import 20/min, rapport 10/min og højst 2 samtidige rapportgenereringer pr. proces. Alt kan konfigureres. <br>- Svaret er Problem `RATE_LIMITED` med `Retry-After`. <br>- Generel IP-throttling hører til ingress/WAF, fordi 429 ikke er deklareret på andre operationer. <br>- Grænsen gælder pr. replika, da der ikke er delt cache i den synkrone MVP (SYNC-002). |
| `F12-06` | Fail-fast-konfiguration | `RISK_ENVIRONMENT=test/prod` kræver `RISK_ENTRA_AUDIENCE`, begge database-URL'er, CORS-origins som kun https uden `*` og HSTS ≥ 1 år. Fejlbeskeder viser aldrig inputværdier (`hide_input_in_errors`). `local`/CI er uændret. Testsuiten isolerer sig fra shellens `RISK_*` (`tests/__init__.py`). |
| `F12-07` | Performance-måling | Måles lokalt mod fuld kapacitet (se performance-rapporten). En gentagelse i Azure-testmiljøet er en driftsopgave før produktion. |
| `F12-08` (LØST, produktejer 2026-12-13) | `CP-02`/`F2-03` | RLS er implementeret og bevist (Fase 2-tests og `tests/integration/test_cp02_database_privileges.py`). **Beslutning:** CP-02 og F2-03 er formelt lukket med RLS som obligatorisk defense-in-depth i MVP (02 og 03 har forrang for fysisk model og sikkerhed). 01 §23.6/§26-formuleringen »mulig senere forstærkning« rettes ved næste kravrevision. |
| `F12-09` (LØST, produktejer 2026-12-13) | `F2-01` | Afbødes ved, at runtime- og resolver-rollerne ikke har CREATE på `risk_management`, `public` eller databasen (testet), og at forbindelser pinner `search_path`. **Beslutning:** accepteret residualrisiko. `F2-02` forbliver deploy-verifikation ved første udrulning til Azure Flexible Server (runbook §3.2). |
| `F12-10` | Periodisk testfejl | Se næste afsnit. |

## F12-10: periodisk testfejl efter Fase 11

- **Reproduktion:** `scripts/stress-backend-tests.sh` (gentagne kørsler, skiftevis i fast og tilfældig rækkefølge med `pytest-random-order`). Før rettelsen fejlede `tests/integration/test_phase10_api.py::test_pdf_and_pptx_contain_the_same_owned_reportable_risks` i 2 af 6 kørsler, både i fast og i tilfældig rækkefølge.
- **Årsag:**
  - Testen leder efter Risk ID'er i teksten, som pypdf udtrækker fra den genererede PDF.
  - pypdf indsætter afhængigt af glyfafstanden af og til et mellemrum inde i et ID, fx `UF9 1D40-003` for `UF91D40-003`.
  - ID'et indeholder den tilfældige enhedskode, så fejlen afhang af testdata og ikke af rækkefølgen.
  - Selve rapporten er korrekt. Fejlen ligger i testens tekstmatchning.
  - Samme latente fejl fandtes i `test_program_report_excludes_risks_of_its_projects` (`program["code"] in text`).
- **Rettelse:**
  - `_ids()` tolererer ét mellemrum mellem tegnene, men beholder ordgrænserne.
  - Programrapporttesten bruger nu `_ids()`, både i den positive og den negative kontrol.
  - Testsuiten ignorerer desuden udviklerens `RISK_*`-miljø (deterministisk opstart).
- **Verifikation:** se næste afsnit.

## Nye fund under performance-målingen

| ID | Fund | Status |
|---|---|---|
| `F12-11` (LØST, CR-tillæg) | **Var TODO-CONTRACT.** 02 `assign_risk_business_id()` danner Risk ID med `lpad(allocated::text, 3, '0')`. PostgreSQL's `lpad` afkorter længere strenge, så enhedens risiko nr. 1000 får `<kode>-100`, og indsættelsen fejler med unik-brud. En enhed kan derfor højst have 999 risici i hele sin levetid. Det strider ikke mod 01 §23.4 (5.000 pr. tenant), men vil ramme store enheder. | **Godkendt og rettet 2026-12-13:** `lpad(allocated::text, GREATEST(3, length(allocated::text)), '0')` i 02 og migration `0007` (med downgrade). Test: `test_unit_can_create_risk_number_1000_and_beyond` (…-998, -999, -1000, -1001, -9999, -10000 uden kollision) og `test_existing_0006_database_upgrades_to_0007_and_back`. Eksisterende Risk ID'er ændres ikke (RSK-022). |
| `F12-12` | `assign_assessment_version()` tager én advisory lock pr. gemt vurdering. En seeding med ~8.000 vurderinger i én transaktion udtømte låsetabellen (`out of shared memory`). Atomisk import ≤ 1.000 risici ligger under grænsen, men samtidige maksimale imports kan presse den. | Driftsanbefaling: Bicep sætter `max_locks_per_transaction = 256`. Samtidige imports testes i Azure. |

## Verifikation

Se afslutningsrapporten i `plan-Fase 12.md` §10 og tillægget i §11.

## Rollback

Revertér fase-commit'erne. Migration `0007` nedgraderes med `alembic downgrade 0006`, som gendanner baseline-kroppen af `assign_risk_business_id()`. Allerede tildelte 4-cifrede Risk ID'er bevares (RSK-022), men nye risici efter nr. 999 vil igen fejle.

Allerede anonymiserede profiler kan ikke gendannes (IAM-014, irreversibelt efter hensigt). Det samme gælder `user_anonymization_events` og `audit_events`, som er append-only.

Kontraktændringen i 04 rulles tilbage sammen med koden: hash i 06 §2.1 og lockfilen skal da gendannes fra den forrige commit.

Infrastruktur (Bicep) og CI-jobs har ingen runtime-effekt, før de bliver deployet.
