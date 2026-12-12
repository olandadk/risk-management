# Implementeringsplan – Fase 2: Databasebaseline og persistence

**Dato:** 2026-12-12
**Fase:** 2 (jf. `docs/06-implementation-guide.md` §6 »Fase 2«, §7, §9 Gate B)
**Status:** Plan – skrevet før kodeændringer (jf. §7.2 og §8, sidste afsnit)
**Godkendte ADR/CR ved start:** `CR-2026-12-12-fase0-closure`, `CR-2026-12-12-fase1-closure`, `ADR-0001` (CP-03 – CAS-primitiv og samtidighedstest leveres her; HTTP-mapping til 404/412 i Fase 3).
**Flyttede runtime-stopkriterier (07):** F-015 (SQL på ren PostgreSQL 15+ inkl. triggers og matrix-seed), F-001 rolle-del (definer/resolver), RLS fail-closed og cross-tenant på databaseniveau.

---

## 1. Sporbarhed

| Type | ID'er | Omfang i Fase 2 |
|---|---|---|
| OpenAPI `operationId` | **Ingen** | Fasen tilføjer ingen routes. Route-inventaret fra Fase 1 (`getLiveness`, `getReadiness`) er uændret. |
| UX-ID'er | **Ingen** | Ingen frontendændringer. |
| Krav (`01`) | `ORG-003`, `ORG-004`, `ORG-005`, `ORG-007` (databaselag), `RSK-020`–`RSK-025`, §21/§21.2 (datamodelinvarianter), §23.1 (tenant-afgrænsede DB-operationer, cross-tenant-tests), §23.2 (concurrency-sikre ID'er, uforanderlige vurderinger, cross-tenant-relationer afvist, matrixversion på vurdering), §26 (databasekontrakt), `SYNC-002` (ingen job-/outbox-tabeller) | Persistence og databaseinvarianter. Forretningsadfærd (oprettelse, aktivering, matrixpublicering via API) hører til Fase 4–7. |
| Arkitektur (`03`) | »Initial identity resolution« pkt. 2, 3, 5; »Security and operations« (runtime-rolle ikke owner/superuser/BYPASSRLS, FORCE RLS, `security_invoker`); »Release gates« pkt. 1 | Rolle-bootstrap fra `02b` og negative tests. |
| `06` | §3.3, §5 (Alembic eneste schema-mekanisme), §6 Fase 2, §9 Gate B, §10 »Databaseintegration« | |
| `ADR-0001` | pkt. 4 (atomisk CAS `WHERE row_version = :expected`), pkt. 7 (samtidige opdateringer) | Generisk CAS-primitiv i infrastruktur + test. |
| `CP-01` | Én `organizational_units`-tabel | Verificeres (Gate B). |
| `CP-02` | RLS defense-in-depth | Fase 2-integrationstests af RLS køres (blokerer ikke; endelig lukning før Fase 12). |

## 2. Tabeller, constraints, triggers og migrationer

**Ingen ændring af `02-database-schema.sql` eller `02b-database-roles.sql`.** Begge indlæses uændret i Alembic:

| Revision | Indhold | Kilde |
|---|---|---|
| `0001_baseline_schema` | Hele schemaet: 21 enums, 38 tabeller (inkl. `idempotency_keys`), seed af produktskabelon v1 (10 labels, 25 celler, 10 kategorier), triggerfunktioner, triggers, 5 views (`security_invoker`), 34 RLS-policies med `ENABLE/FORCE`, `resolve_identity_tenants`. | Frosset, byte-identisk kopi af `docs/02-database-schema.sql` (SHA-256 `4a93a7f0…68a44`) i `backend/migrations/sql/`. |
| `0002_database_roles` | `risk_identity_definer` (NOLOGIN, BYPASSRLS), `risk_identity_resolver` (NOLOGIN), `risk_app` (NOLOGIN) + grants/revokes og funktionsejerskab. | Frosset, byte-identisk kopi af `docs/02b-database-roles.sql` (SHA-256 `8824097a…5fd030`). |

Regler for indlæsning:
- Kopierne er **frosne**: migrationen verificerer filens SHA-256 mod en konstant i revisionen og fejler ved afvigelse (en anvendt migration må ikke ændres, 06 §7.3).
- Filernes yderste `BEGIN;`/`COMMIT;` fjernes deterministisk (kun første og sidste sætning), så Alembics egen transaktion gør hele upgrade atomisk. Intet andet ændres.
- `downgrade()` afvises for baseline (ingen destruktiv downgrade; gendan fra backup/drop tom database), jf. 06 §6 Fase 2 (expand/migrate/contract).
- `0002` kræver en migrationsrolle med `CREATEROLE` og ret til at tildele `BYPASSRLS` (lokalt/CI: superuser). Dette er en deploy-forudsætning; se `F2-02`.

## 3. Filer, der oprettes/ændres

### Backend – infrastruktur
| Fil | Formål |
|---|---|
| `app/infrastructure/db/base.py` | `DeclarativeBase` med `MetaData(schema="risk_management")`. |
| `app/infrastructure/db/enums.py` | PostgreSQL-enums (`create_type=False`) og tilsvarende Python `StrEnum` med **præcis** SQL-værdierne. Ingen nye værdier. |
| `app/infrastructure/db/models/{templates,tenancy,catalogs,matrix,risks,assessments,actions,records,imports,audit}.py` + `__init__.py` | SQLAlchemy 2-modeller for alle 38 tabeller: kolonner, typer, nullability, PK, FK (sammensatte tenant-FK'er), unikke constraints og indeks som i SQL. Genererede kolonner som `Computed`. Trigger-satte kolonner (`business_id`, `version_no`, `zone`, `updated_at`, `row_version`) som `FetchedValue`. **Ingen `relationship()`** – joins sker eksplicit med `tenant_id` i repositories (Gate: ingen ORM-relation kan omgå tenant-FK'er). CHECK-constraints, triggers, views og RLS ejes af migrationen og testes adfærdsmæssigt. |
| `app/infrastructure/database.py` | Udvidet: engine-factory sætter `search_path=risk_management,public` (se `F2-01`); `create_session_factory`. |
| `app/infrastructure/db/tenant_session.py` | `tenant_transaction(session_factory, tenant_id)`: åbner eksplicit transaktion, kører `set_config('app.tenant_id', :tid, true)` (= `SET LOCAL`, bundet parameter), committer/ruller tilbage. Kun `uuid.UUID` accepteres. Ingen tenantkontekst uden transaktion. |
| `app/infrastructure/db/repository.py` | `TenantScope` (valideret tenant-id) og `TenantRepository[Model]`-basis: alle forespørgsler filtreres eksplicit på `tenant_id` *og* RLS. `update_if_version()` = atomisk CAS (`UPDATE … WHERE tenant_id AND id AND row_version = :expected RETURNING row_version`) med udfald `UPDATED`/`NOT_FOUND`/`VERSION_MISMATCH` (ADR-0001 pkt. 4–5). |
| `app/infrastructure/db/identity.py` | `resolve_identity_tenants(engine, entra_tid, entra_oid)` via resolver-forbindelsen; kalder kun SQL-funktionen. |
| `app/infrastructure/db/errors.py` | Oversættelse af SQLSTATE → domænefejl uden SQL-tekst (23505, 23503, 23514/23502, 55000, P0001, 42501, 40001/40P01). |
| `app/domain/errors.py` | Stabile domænefejl (`ConflictError`, `ReferenceError`, `ConstraintViolation`, `ImmutableRecordError`, `BusinessRuleViolation`, `PermissionDenied`, `ConcurrencyConflict`). HTTP-mapping kommer i Fase 3+. |
| `app/core/config.py` | Ny indstilling `identity_resolver_database_url` (SecretStr, valgfri). |

### Backend – migrationer
| Fil | Formål |
|---|---|
| `migrations/sql/0001_risk_management_schema.sql`, `migrations/sql/0002_database_roles.sql` | Frosne kopier (se §2). |
| `migrations/sql_loader.py` | Hash-verifikation og fjernelse af yderste `BEGIN;`/`COMMIT;`. |
| `migrations/versions/20261212_0001_baseline_schema.py`, `migrations/versions/20261212_0002_database_roles.py` | Revisioner. |
| `migrations/env.py` | `target_metadata = Base.metadata` (views/ikke-mappede objekter udelades). |

### Backend – tests
Se §5. Fælles fixture `tests/integration/conftest.py`: opretter en **midlertidig tom database** pr. testsession via `RISK_TEST_DATABASE_URL`, kører `alembic upgrade head`, opretter midlertidige LOGIN-roller med medlemskab af `risk_app` hhv. `risk_identity_resolver` (tilfældigt password, kun testsession), og sletter alt bagefter.

### Øvrigt
| Fil | Ændring |
|---|---|
| `backend/.env.example` | Kommentar om runtime-login-rolle (medlem af `risk_app`, ikke superuser) og resolver-URL. Ingen secrets. |
| `docs/contract-register.md` | Ny sektion »2b. Nye fund fra Fase 2« (`F2-*`). Registeret er ikke hashlåst. |
| `.github/workflows/ci.yml` | Uændret forventet (backend-jobbet kører allerede pytest mod PostgreSQL 16 og `alembic upgrade head`). |

**Ingen ændring** af hashbeskyttede dokumenter (`01`–`05`, `02b`, `06`, `07`), `CLAUDE.md`, OpenAPI eller frontend.

## 4. Transaktions- og autorisationsgrænser

- Al tenantdata-adgang går gennem `tenant_transaction()`; `app.tenant_id` sættes transaktionslokalt og forsvinder ved commit/rollback (testet mod pooled connection).
- Repositories kræver `TenantScope`; de filtrerer selv på `tenant_id` (applikationslag) og RLS håndhæver det igen (databaselag) – RLS er defense-in-depth, ikke eneste kontrol (`01` §26).
- Runtime-rollen er `risk_app` (ikke owner/superuser/BYPASSRLS). Identity-opslag sker kun via `risk_identity_resolver`, som kun har `EXECUTE` på `resolve_identity_tenants`.
- Medlemskabsvalidering af `X-Tenant-ID` og policy-engine er Fase 3 – ikke en del af denne fase.
- Ingen audit skrives i Fase 2 (ingen forretningsmutationer eksponeres).

## 5. Planlagte tests

| Familie | Fil | Test |
|---|---|---|
| Migration (Gate B) | `tests/integration/test_migration_baseline.py` | `upgrade head` på tom PG 15+; 38 tabeller, 5 views med `security_invoker`, 34 tabeller med `ENABLE`+`FORCE` RLS (alle undtagen 4 produktskabelontabeller); seed (10 labels, 25 celler, 10 kategorier); gentaget upgrade er no-op; downgrade afvises; frosne SQL-kopier er byte-identiske med `docs/02*` og manifest-hash. |
| ORM ↔ SQL (Gate B) | `tests/integration/test_orm_matches_schema.py` | Alembic `compare_metadata` mod migreret database giver ingen diff; Python-enums = `pg_enum`; alle FK'er til tenantbundne tabeller indeholder `tenant_id`; ingen `relationship()` mappet. |
| Constraints/triggers (Gate B) | `tests/integration/test_constraints_triggers.py` | Cross-tenant FK afvises (enhed/bruger/risiko på tværs); enhedskode unik pr. tenant men tilladt i to tenants; program kan ikke have parent; primær admin skal være `unit_admin` (deferred); matrixpublicering kræver 25 celler og 10 labels; publiceret version og dens celler/labels kan ikke ændres/slettes; vurderingszone kommer fra matrixcelle og ændres ikke ved ny publiceret matrix; gemte vurderinger/værdier/historik/audit kan ikke opdateres/slettes (trigger for owner, privilegie-afvisning for `risk_app`); kataloger kan ikke slettes; aktivering kræver vurdering; lukket risiko kan kun genåbnes til `open`; soft delete bevarer relationer og historik og skjules i `v_owned_risk_register`; `row_version` øges ved update. |
| Risk ID (Gate B) | `tests/integration/test_risk_id_concurrency.py` | 20 samtidige kladdeoprettelser i samme enhed (separate forbindelser) → 20 entydige, fortløbende ID'er; uafhængige tællere pr. enhed; Risk ID bevares ved ejerskifte og genbruges ikke efter soft delete. |
| RLS/tenantkontekst (Gate B/E, CP-02) | `tests/integration/test_rls_tenant_context.py` | Som `risk_app`: uden kontekst 0 rækker og insert afvises (fail-closed); tenant A ser ikke B; `WITH CHECK` afviser skrivning med fremmed `tenant_id`; views respekterer RLS; kontekst lækker ikke mellem pooled transaktioner (commit og rollback); `risk_app` er ikke superuser/BYPASSRLS. |
| Identitetsresolver (07 F-001 rolle-del) | `tests/integration/test_identity_resolver.py` | Resolver returnerer 0/1/flere tenants; deaktiverede brugere og ikke-aktive tenants udelades; forfalsket `oid` giver 0; resolver kan ikke `SELECT` tabeller; `risk_app` kan ikke `EXECUTE` funktionen; definer er NOLOGIN+BYPASSRLS og ejer funktionen. |
| CAS (ADR-0001 pkt. 7) | `tests/integration/test_cas_repository.py` | To samtidige opdateringer med samme forventede version → præcis én lykkes; forkert version → `VERSION_MISMATCH`; anden tenants id → `NOT_FOUND` (ikke mismatch); ny version returneres. |
| Unit | `tests/unit/test_db_errors.py`, `tests/unit/test_sql_loader.py`, `tests/unit/test_tenant_session.py` | SQLSTATE-mapping lækker ikke SQL; loader fjerner kun yderste `BEGIN/COMMIT` og afviser hash-afvigelse; `tenant_transaction` afviser ikke-UUID. |

Integrationstests springes over (skip) uden `RISK_TEST_DATABASE_URL`; i CI og lokalt køres de mod PostgreSQL 16.

## 6. Konflikter og TODO-CONTRACT

| ID | Observation | Håndtering i Fase 2 |
|---|---|---|
| `F2-01` | De fleste triggerfunktioner i `02` (fx `validate_organizational_unit`, `assign_risk_business_id`, `effective_matrix_version_id`) bruger ukvalificerede tabelnavne og har ikke `SET search_path` (kun `bump_row_version` og `resolve_identity_tenants` har). De virker derfor kun, når sessionens `search_path` indeholder `risk_management`. | Implementeringsdetalje, ingen kontraktændring: runtime- og migrationsforbindelser sætter `search_path=risk_management,public`. Registreres som observation; evt. pinning af `search_path` i funktionerne kræver CR. |
| `F2-02` | `02b` opretter klyngeglobale roller og tildeler `BYPASSRLS`; det kræver en migrationsrolle med `CREATEROLE` (PG 16: og selv `BYPASSRLS`) eller superuser. Managed PostgreSQL (Azure Flexible Server) kan begrænse dette. Ingen kontrakt fastsætter login-roller for runtime/resolver. | `02b` køres som Alembic-revision `0002` (idempotent). Login-roller (medlem af `risk_app`/`risk_identity_resolver`) er deploy-konfiguration; tests opretter midlertidige. Kobles til `CP-02` (frist før Fase 12). |
| `F2-03` | `02` §26-kommentar og `01` §26 angiver RLS som »mulig senere forstærkning«, mens SQL håndhæver FORCE RLS. | Uændret `CP-02`; Fase 2-tests kører RLS. |

Ingen `TODO-CONTRACT`, der blokerer fasen, er kendt ved planens start. Opstår et, stoppes den berørte del og registreres her og i `docs/contract-register.md`.

---

## 7. Afslutningsrapport (06 §7.4) – 2026-12-12

### 7.1 Ændrede/oprettede filer
- **Ændret:** `backend/.env.example` (kommentarer om runtime-/migrations-/testroller), `backend/alembic.ini` (`path_separator = os`), `backend/app/infrastructure/database.py` (search_path, session-factory), `backend/migrations/env.py` (`target_metadata`, `alembic_version` fast i `public`), `backend/pyproject.toml` (ruff: `S608` ignoreres i tests), `docs/contract-register.md` (ny §2b: `F2-01`–`F2-05`).
- **Slettet:** `backend/migrations/versions/.gitkeep`.
- **Oprettet – migrationer:** `backend/migrations/sql/0001_risk_management_schema.sql`, `backend/migrations/sql/0002_database_roles.sql` (byte-identiske med `docs/02*`), `backend/migrations/versions/20261212_0001_baseline_schema.py`, `backend/migrations/versions/20261212_0002_database_roles.py`.
- **Oprettet – app:** `app/domain/errors.py`, `app/domain/tenant_scope.py`; `app/infrastructure/db/{__init__, base, enums, errors, identity, migration_sql, repository, tenant_session}.py`; `app/infrastructure/db/models/{__init__, _common, templates, tenancy, catalogs, matrix, risks, assessments, actions, records, imports, audit}.py`.
- **Oprettet – tests:** `tests/contract/test_migration_contract.py`; `tests/unit/{test_db_errors, test_sql_loader, test_tenant_scope}.py`; `tests/integration/{conftest, factories, test_migration_baseline, test_orm_matches_schema, test_constraints_triggers, test_risk_id_concurrency, test_rls_tenant_context, test_identity_resolver, test_cas_repository}.py`.
- **Oprettet – docs:** `docs/change-requests/plan-2.md`, `docs/change-requests/CR-2026-12-12-fase2-matrix-trigger.md` (FORESLÅET).

### 7.2 Migrations- og kontraktændringer
- Nye Alembic-revisioner `0001` (schema, SHA-256 `4a93a7f0…68a44`) og `0002` (roller, SHA-256 `8824097a…5fd030`). Begge kører den frosne SQL uændret (kun yderste `BEGIN;`/`COMMIT;` fjernes) og verificerer hash før kørsel. Downgrade afvises.
- **Ingen** ændring af SQL, OpenAPI, krav, arkitektur, UX, `06`, `07` eller `CLAUDE.md`. Ingen nye tabeller, kolonner, enums, endpoints, statusser eller roller.

### 7.3 Testresultater
| Kontrol | Resultat |
|---|---|
| `scripts/verify-contracts.sh` (Gate A: hashes, 78 entydige operationId, `$ref`, path-parametre, CP-01–05) | BESTÅET – alle 8 hashlåste dokumenter `[A2] OK` |
| `npx @redocly/cli lint docs/04-api-spec.yaml` (via Docker, Redocly 2.91.0) | Gyldig; 0 fejl, 25 eksisterende advarsler |
| `pytest scripts/tests` | 16 passed |
| `ruff check backend` / `black --check backend` / `mypy backend/app` (strict) | Bestået / bestået / 0 fejl i 39 filer |
| `pytest backend/tests` mod PostgreSQL 16.16 | **134 passed, 1 xfailed** (strict xfail = `F2-05`) |
| `pytest backend/tests` uden `RISK_TEST_DATABASE_URL` | 72 passed, 63 skipped (integration) |
| `alembic -c backend/alembic.ini upgrade head` mod tom PostgreSQL 16-database | Bestået: `0001` → `0002`, 38 tabeller; gentaget upgrade er no-op |
| Alembic `compare_metadata` (ORM ↔ migreret DB) + FK-options + indeks + enums | 0 afvigelser |
| `npm ci`, `run api:check`, `run lint`, `run test`, `run build` (node:22-alpine) | Bestået; 44 tests (frontend uændret) |
| `docker build backend` | Bygger; UID 10001; frosne SQL-filer og revisioner med i imaget |

Gate B-status:
| Punkt | Status |
|---|---|
| Alembic upgrade etablerer tom PostgreSQL 15+ | ✅ |
| ORM og migration matcher SQL-model | ✅ |
| Tenant-FK'er og same-tenant constraints testet negativt | ✅ |
| Publiceret matrix og gemte vurderinger uforanderlige | ⚠️ Testet og bestået, men matrixdelen kun via test-only seed-forbindelse pga. `F2-05` |
| Matrixpublicering kræver 25 celler og 10 labels | ⚠️ Som ovenfor |
| Risk ID unikt og concurrency-sikkert | ✅ (20 samtidige transaktioner) |
| Soft delete bevarer relationer og historik | ✅ |
| Ingen tidligere anvendt migration redigeret | ✅ (første migrationer) |

**Ikke kørt:** GitHub Actions-workflowet er ikke eksekveret (ingen remote). Tests er kun kørt på PostgreSQL 16, ikke 15. Frontend/Redocly er kørt i container. Ingen performance-/loadtests (hører til Fase 8/12).

### 7.4 Afvigelser fra planen
- **`F2-05` fundet** (se 7.5) – ikke forudset i planen. Matrix-afhængige tests (publicering, matrix-immutability, vurderingszone/-snapshot, aktivering, lukning, soft delete) seeder publicerede matricer via test-only fixturen `matrix_seed_factory` (owner-forbindelse med `plpgsql.variable_conflict=use_variable`); ingen trigger er slået fra, og runtime-koden indeholder ingen workaround.
- Antal enums er **20** (planens »21« var en tællefejl).
- SQL-loaderen ligger i `app/infrastructure/db/migration_sql.py` (typet og mypy-kontrolleret) i stedet for `migrations/sql_loader.py`; scripts køres via DBAPI-cursoren uden parametre, så `%` i `RAISE EXCEPTION` ikke tolkes som placeholder.
- `TenantScope` placeret i `app/domain/tenant_scope.py`; ekstra kontrakttest `tests/contract/test_migration_contract.py`; unit-testen hedder `test_tenant_scope.py`.
- `identity_resolver_database_url` i `Settings` er **ikke** tilføjet – den har ingen forbruger før `getMe` (Fase 3).
- Trigger-styrede kolonner (`risks.closed_at/closed_by/closure_reason`, `matrix_versions.published_at`) er mappet med `server_onupdate=FetchedValue()`, og basen bruger `eager_defaults`, så trigger-satte værdier hentes via `RETURNING` (ingen async lazy-load).
- Observation `F2-04` (PK på `tenants` hedder `uq_tenant_id_pair`) – ORM spejler det fysiske schema.

### 7.5 Åbne TODO-CONTRACT og øvrige punkter
- **`F2-05` (TODO-CONTRACT, blokerende for Fase 5/6):** `prevent_published_matrix_component_change()` har tvetydig variabel `row_version` → ingen matrixceller/-labels kan skrives → ingen matrix kan publiceres, ingen vurdering gemmes, ingen risiko aktiveres. CR-forslag: `CR-2026-12-12-fase2-matrix-trigger.md` (løsning A/B til produktejerens valg).
- `F2-01` (FORESLÅET), `F2-02` (ÅBEN), `F2-03` (ÅBEN, = `CP-02`).

### 7.6 Hashbeskyttede dokumenter
Uændrede – bekræftet af Gate A (`[A2] OK` for 01, 02, 02b, 03, 04, 05, 06, 07) og tom `git diff` for `docs/0*` og `CLAUDE.md`.

### 7.7 Rollback/recovery
- **Kode:** revert af Fase 2-committen (eller `git clean` af de nye filer + `git checkout` af de ændrede). Ingen påvirkning af frontend.
- **Database:** baseline kan ikke nedgraderes (bevidst). En database migreret med `0001`/`0002` gendannes fra backup, eller – for tom/udviklingsdatabase – `DROP DATABASE … ; CREATE DATABASE …`. Integrationstests rydder selv deres midlertidige databaser og login-roller.
- **Klyngeroller:** `risk_identity_definer`, `risk_identity_resolver` og `risk_app` er klyngeglobale og fjernes ikke automatisk; lokalt kan de droppes med `DROP OWNED BY … ; DROP ROLE …` i hver database, når ingen database bruger dem. Den lokale database `risk_mvp` er ikke migreret i denne fase.
- **Lokalt:** `docker image rm risk-mvp-backend:phase2`.

---

## 8. Tillæg – `CR-2026-12-12-fase2-matrix-trigger` (F2-05) – 2026-12-12

Produktejer valgte **Løsning A**. Dette tillæg erstatter de punkter i §7, der vedrører `F2-05`.

**Kontraktændringer (godkendt CR):** `docs/02-database-schema.sql` – i `prevent_published_matrix_component_change()` er variablen omdøbt til `v_row_version`, og kolonnerne er kvalificeret (`mv.status`, `mv.tenant_id`, `mv.id`). Ny SHA-256 `c4c5f8c3565fccb5d334e8da9613e659e7155b06c38344d09ce70963b97ee997` i 06 §2.1 (med provenance-sætning); 06's egen hash er genberegnet i `scripts/contract-lock.sha256`. CR og `F2-05` er markeret godkendt/LØST.

**Migration:** `0003` (`20261212_0003_fix_matrix_component_trigger.py` + frosset `migrations/sql/0003_fix_matrix_component_trigger.sql`, SHA-256 `06273748…77850`) kører `CREATE OR REPLACE FUNCTION risk_management.prevent_published_matrix_component_change()` under `SET LOCAL search_path` (F2-01). `0001` er uændret og bevarer den historiske baseline-hash. Downgrade `0003 → 0002` gendanner den tidligere funktionskrop fra den frosne `0001`.

**Test-ændringer:** strict-xfail fjernet (erstattet af `test_runtime_role_can_write_draft_matrix_components`); test-only fixture `matrix_seed_factory` fjernet – alle matrixtests kører som `risk_app`. Kontrakttesten kræver nu: `docs/02` = frosset `0001` med netop funktionen fra `0003`. Nye integrationstests: funktionen i databasen er identisk med `docs/02`, og en eksisterende `0002`-database får rettelsen ved `upgrade head` (42702 før, FK-afvisning efter).

**Resultater:** Gate A BESTÅET (alle 8 hashes OK); Redocly gyldig (25 eksisterende advarsler); ruff/black/mypy bestået; `pytest backend/tests` **139 passed** (0 xfail) mod PostgreSQL 16; uden database 74 passed/65 skipped; `pytest scripts/tests` 16 passed; `alembic upgrade head` på tom database `0001 → 0002 → 0003`; frontend lint/test (44)/build/api:check bestået; backend-image bygget (UID 10001, 3 SQL-filer).

**Gate B:** alle punkter ✅ – matrixpublicering (25 celler/10 labels) og immutability af publicerede matricer er nu testet med runtime-rollen.

**Åbne punkter:** `F2-01` (FORESLÅET), `F2-02` (ÅBEN), `F2-03`/`CP-02` (ÅBEN, frist før Fase 12). Ingen åbne `TODO-CONTRACT`. `07-consistency-review.md` (F-015) er hashlåst og ikke ændret; F-015 er i praksis lukket ved denne CR.

**Rollback for tillægget:** `alembic downgrade 0002` (gendanner den defekte funktion) og revert af commit'en; derefter skal hash i 06/lockfil følge den reverterede `docs/02`.
