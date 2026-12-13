# Performance-rapport – Fase 12 (2026-12-13)

Verifikation af 01 §23.4 og 06 §6 Fase 12 exit-kriterier (dashboard p95 ≤ 3 s; risikoregister p95 ≤ 2 s; åbning og gemning af risiko p95 ≤ 2 s) med realistiske data. Rapporten er genereret af `backend/perf` (F12-07).

**Samlet resultat: BESTÅET.**

## 1. Testmiljø

| Parameter | Værdi |
|---|---|
| Maskine | Mac16,10 (Apple M4) |
| CPU-kerner (vært) | 10 |
| RAM (vært) | 16.0 GiB |
| Operativsystem | macOS-27.2.1-arm64-arm-64bit |
| Docker | 29.8.2; VM med 10 CPU'er og 7.8 GiB RAM |
| Database | PostgreSQL 16.16 on aarch64-unknown-linux-musl, compiled by gcc (Alpine 15.2.0) 15.2.0, 64-bit (Docker, standardkonfiguration) |
| API | uvicorn, 2 workers, `create_app()` uændret (SQLAlchemy-pool 5 + 5 overflow pr. worker) |
| Python | 3.12.16 |
| Loadgenerator | Separat proces (asyncio + httpx) på samme maskine; HTTP/1.1 keep-alive mod 127.0.0.1 |

## 2. Datavolumen

Seedet på 109 s (6 parallelle tenant-transaktioner, alle constraints og triggers aktive). Data pr. fuld tenant: 100 brugere, 5 programmer og 30 projekter med medlemskaber, 5.000 risici, heraf 900 i den største enhed og resten fordelt jævnt; statusfordeling 5 % kladder, 10 % lukkede, 40 % åbne, 30 % under afbødning og 15 % accepterede; ca. 2,7 % i papirkurven; ca. 10 % tilknyttet en anden enhed (halvdelen med lokal vurdering og lokal handling); 1–3 vurderinger (historik) og 1–3 fælles handlinger pr. aktiveret risiko; lange tekstfelter.

| Tabel | Rækker i alt |
|---|---|
| `tenants` | 50 |
| `users` | 5.000 |
| `organizational_units` | 1.750 |
| `unit_memberships` | 21.650 |
| `risks` | 250.000 |
| `risk_assessments` | 379.894 |
| `risk_assessment_values` | 759.788 |
| `risk_unit_links` | 24.228 |
| `mitigating_actions` | 499.582 |
| `mitigating_action_history` | 499.582 |
| `follow_up_entries` | 118.792 |
| `risk_status_history` | 250.000 |

50 tenants, heraf 50 med fuld størrelse (5.000 risici).

## 3. Metode

- API'et kører som separat uvicorn-proces (`perf.app:create_perf_app`, samme opbygning som integrationstesternes `api`-fixture; kun tokenvalidatoren er erstattet af en lokal RSA-nøgle). Runtime-roller er LOGIN-roller med medlemskab af `risk_app` og `risk_identity_resolver` (FORCE RLS aktiv).
- Hver virtuel bruger er en rigtig bruger i tenanten (enhedsadministrator i én enhed og bruger i 3–4 andre, herunder den største) og gentager tilfældigt: dashboard (25 %), risikoregister (30 %), åbn risiko (25 %) og åbn + gem (20 %; skiftevis `updateRisk` og `saveRiskAssessment`). Tænketid 0.5–2.0 s mellem handlinger. 40 % af sidevisningerne rammer tenantens største enhed.
- En sidevisning måles som vægurstid for de kald, frontenden udsender for siden (se `backend/perf/load.py`): dashboard = `getDashboardSummary`, `getDashboardMatrix`, `getEffectiveUnitMatrix`, `listDashboardActionsDue` og `listDashboardReviewsDue` parallelt; register = `listOwnedRisks` (limit 25; 15 % sorteret på residualScore, 15 % med søgning); åbn = `getRisk` efterfulgt af `listUnitObjectives`, `listUnitCategories` og `listUnitMembers` parallelt; gem = én PATCH/POST-rundtur.
- Opvarmning 30 s pr. fase (ikke målt), derefter måling i 180 s. Fase `single`: 20 samtidige brugere i én tenant (kravet pr. tenant). Fase `multi`: 3 tenants × 20 samtidige brugere.
- p50/p95/p99 er nearest-rank-percentiler over vellykkede sidevisninger; enhver HTTP-status ud over den forventede tælles som fejl. Kriteriet er p95 ≤ mål og 0 fejl.

## 4. Resultater

### Fase `single` – 20 samtidige brugere i 1 tenant

| Scenarie | Mål p95 | Antal | p50 | p95 | p99 | Max | Fejl | Resultat |
|---|---|---|---|---|---|---|---|---|
| Dashboard (5 parallelle kald) | 3.000 ms | 619 | 40 | 91 | 108 | 131 | 0 | OK |
| Åbn risiko (getRisk + kataloger/medlemmer) | 2.000 ms | 1009 | 19 | 44 | 74 | 131 | 0 | OK |
| Risikoregister (første side) | 2.000 ms | 710 | 18 | 36 | 56 | 94 | 0 | OK |
| Gem risiko (updateRisk, PATCH) | 2.000 ms | 244 | 17 | 34 | 69 | 91 | 0 | OK |
| Gem vurdering (saveRiskAssessment, POST) | 2.000 ms | 245 | 22 | 42 | 96 | 130 | 0 | OK |

Opdeling (ms, p50 / p95 / max):

| Scenarie | Variant | Antal | p50 | p95 | Max |
|---|---|---|---|---|---|
| dashboard | unit | 619 | 40 | 91 | 131 |
| dashboard | largest_unit | 357 | 50 | 97 | 131 |
| dashboard | other_units | 262 | 20 | 43 | 98 |
| open | overview | 1009 | 19 | 44 | 131 |
| open | largest_unit | 633 | 19 | 46 | 131 |
| open | other_units | 376 | 19 | 43 | 110 |
| register | default | 498 | 17 | 35 | 94 |
| register | residualScore | 108 | 22 | 40 | 71 |
| register | search | 104 | 20 | 35 | 54 |
| register | largest_unit | 410 | 20 | 38 | 73 |
| register | other_units | 300 | 15 | 27 | 94 |
| save | owner | 244 | 17 | 34 | 91 |
| save | largest_unit | 177 | 17 | 32 | 91 |
| save | other_units | 67 | 18 | 45 | 69 |
| save_assessment | owner | 245 | 22 | 42 | 130 |
| save_assessment | largest_unit | 175 | 21 | 42 | 130 |
| save_assessment | other_units | 70 | 22 | 45 | 76 |

Serverside varighed pr. rute (`durationMs` fra request-timing-loggen, ms):

| Rute | Antal | p50 | p95 | p99 | Max | 4xx/5xx |
|---|---|---|---|---|---|---|
| `GET /api/v1/risks/{riskId}` | 1009 | 8 | 18 | 40 | 109 | 0 |
| `GET /api/v1/units/{unitType}/{unitId}/dashboard/actions-due` | 619 | 23 | 62 | 72 | 97 | 0 |
| `GET /api/v1/units/{unitType}/{unitId}/dashboard/matrix` | 619 | 17 | 59 | 73 | 84 | 0 |
| `GET /api/v1/units/{unitType}/{unitId}/dashboard/reviews-due` | 619 | 12 | 27 | 53 | 93 | 0 |
| `GET /api/v1/units/{unitType}/{unitId}/dashboard/summary` | 618 | 36 | 87 | 101 | 124 | 0 |
| `GET /api/v1/units/{unitType}/{unitId}/matrix` | 619 | 12 | 29 | 54 | 81 | 0 |
| `GET /api/v1/units/{unitType}/{unitId}/members` | 1009 | 6 | 12 | 27 | 62 | 0 |
| `GET /api/v1/units/{unitType}/{unitId}/risk-categories` | 1009 | 6 | 12 | 18 | 86 | 0 |
| `GET /api/v1/units/{unitType}/{unitId}/risk-objectives` | 1009 | 6 | 12 | 18 | 87 | 0 |
| `GET /api/v1/units/{unitType}/{unitId}/risks` | 711 | 17 | 34 | 50 | 87 | 0 |
| `PATCH /api/v1/risks/{riskId}` | 244 | 16 | 30 | 62 | 88 | 0 |
| `POST /api/v1/risks/{riskId}/assessments` | 245 | 20 | 40 | 95 | 128 | 0 |

### Fase `multi` – 3 tenants × 20 samtidige brugere

| Scenarie | Mål p95 | Antal | p50 | p95 | p99 | Max | Fejl | Resultat |
|---|---|---|---|---|---|---|---|---|
| Dashboard (5 parallelle kald) | 3.000 ms | 1761 | 38 | 99 | 136 | 194 | 0 | OK |
| Åbn risiko (getRisk + kataloger/medlemmer) | 2.000 ms | 3142 | 22 | 75 | 113 | 209 | 0 | OK |
| Risikoregister (første side) | 2.000 ms | 2123 | 17 | 41 | 71 | 112 | 0 | OK |
| Gem risiko (updateRisk, PATCH) | 2.000 ms | 704 | 17 | 44 | 82 | 140 | 0 | OK |
| Gem vurdering (saveRiskAssessment, POST) | 2.000 ms | 701 | 21 | 55 | 96 | 154 | 0 | OK |

Opdeling (ms, p50 / p95 / max):

| Scenarie | Variant | Antal | p50 | p95 | Max |
|---|---|---|---|---|---|
| dashboard | unit | 1761 | 38 | 99 | 194 |
| dashboard | largest_unit | 990 | 48 | 110 | 194 |
| dashboard | other_units | 771 | 22 | 66 | 171 |
| open | overview | 3142 | 22 | 75 | 209 |
| open | largest_unit | 1963 | 22 | 75 | 149 |
| open | other_units | 1179 | 21 | 79 | 209 |
| register | default | 1486 | 16 | 42 | 112 |
| register | residualScore | 319 | 19 | 38 | 106 |
| register | search | 318 | 17 | 36 | 78 |
| register | largest_unit | 1182 | 18 | 42 | 106 |
| register | other_units | 941 | 15 | 39 | 112 |
| save | owner | 704 | 17 | 44 | 140 |
| save | largest_unit | 522 | 17 | 45 | 93 |
| save | other_units | 182 | 16 | 34 | 140 |
| save_assessment | owner | 701 | 21 | 55 | 154 |
| save_assessment | largest_unit | 498 | 20 | 56 | 118 |
| save_assessment | other_units | 203 | 22 | 54 | 154 |

Serverside varighed pr. rute (`durationMs` fra request-timing-loggen, ms):

| Rute | Antal | p50 | p95 | p99 | Max | 4xx/5xx |
|---|---|---|---|---|---|---|
| `GET /api/v1/risks/{riskId}` | 3142 | 7 | 22 | 60 | 100 | 0 |
| `GET /api/v1/units/{unitType}/{unitId}/dashboard/actions-due` | 1761 | 20 | 64 | 92 | 153 | 0 |
| `GET /api/v1/units/{unitType}/{unitId}/dashboard/matrix` | 1761 | 16 | 53 | 80 | 135 | 0 |
| `GET /api/v1/units/{unitType}/{unitId}/dashboard/reviews-due` | 1761 | 13 | 41 | 70 | 135 | 0 |
| `GET /api/v1/units/{unitType}/{unitId}/dashboard/summary` | 1761 | 31 | 83 | 116 | 170 | 0 |
| `GET /api/v1/units/{unitType}/{unitId}/matrix` | 1761 | 14 | 50 | 77 | 135 | 0 |
| `GET /api/v1/units/{unitType}/{unitId}/members` | 3142 | 6 | 18 | 51 | 96 | 0 |
| `GET /api/v1/units/{unitType}/{unitId}/risk-categories` | 3142 | 6 | 19 | 45 | 101 | 0 |
| `GET /api/v1/units/{unitType}/{unitId}/risk-objectives` | 3142 | 6 | 17 | 39 | 109 | 0 |
| `GET /api/v1/units/{unitType}/{unitId}/risks` | 2123 | 14 | 32 | 61 | 108 | 0 |
| `PATCH /api/v1/risks/{riskId}` | 704 | 14 | 35 | 70 | 88 | 0 |
| `POST /api/v1/risks/{riskId}/assessments` | 701 | 18 | 48 | 92 | 150 | 0 |

## 5. Forbehold

- Målingen er lokal (Apple Silicon, Docker Desktop) – ikke Azure. Netværkslatens mellem klient, Container App og Azure Database for PostgreSQL samt TLS indgår ikke. Gentagelse i Azure-testmiljøet med samme harness er en driftsopgave før produktion (F12-07).
- Loadgenerator, API og database deler samme maskine og konkurrerer om CPU; det trækker snarere svartiderne op end ned.
- Kun backend-svartider måles. Browserens rendering, Entra-tokenhentning og statiske frontendfiler indgår ikke; rapport- og importfunktioner er bevidst udeladt (01 §23.4).
- Frontendens delte forespørgsler (fx `getMe`, `getTenant`, enhedslister i navigationen) caches af TanStack Query og er ikke medregnet i den enkelte sidevisning.
- PostgreSQL kører med standardkonfiguration (shared_buffers 128 MB); data er varme i cachen efter opvarmning. Statistik er opdateret med `VACUUM ANALYZE` efter seeding.
- Gemninger tilføjer vurderinger og ændrer titler i den midlertidige database; den slettes efter kørslen, medmindre `--keep-db` er angivet.

## 6. Fund og anbefalinger

Alle scenarier ligger mere end en faktor 20 under målene; den højeste p95 er dashboardet for tenantens største enhed (900 risici) med ca. 0,1 s. Ingen forespørgsel overskred et mål, så der er ikke foretaget `EXPLAIN ANALYZE`-analyse af enkeltforespørgsler. Serverside er `getDashboardSummary` og `listDashboardActionsDue` de tungeste ruter (p95 ca. 60–90 ms).

**F12-11 – Risk ID afkortedes fra risiko nr. 1.000 i en enhed (LØST 2026-12-13 ved tillæg til `CR-2026-12-13-fase12-security-release`, migration `0007`).** `assign_risk_business_id()` i `docs/02-database-schema.sql` (og migration `0001`) danner Risk ID med `lpad(allocated::text, 3, '0')`. PostgreSQL's `lpad` afkorter strenge, der er længere end den angivne længde, så nummer 1000 bliver til `100`. Reproduceret i perf-databasen: med enhedens tæller sat til 1000 fejler `INSERT INTO risks` med `UniqueViolation` på `uq_risk_business_id`. En enhed kan derfor højst have 999 risici i sin levetid (inkl. slettede og lukkede), selv om en tenant skal kunne have 5.000 risici (01 §23.4). Harnessen seeder derfor højst 999 risici pr. enhed (største enhed 900). Løsningen (fx `lpad` kun når tallet har færre end tre cifre) er en ændring af 02 og en ny Alembic-revision og er ikke foretaget her.

**Låsetabel ved store transaktioner (driftsanbefaling).** `assign_assessment_version()` tager én `pg_advisory_xact_lock` pr. gemt vurdering, og låsene holdes til transaktionens afslutning. Den delte låsetabel rummer ca. `max_locks_per_transaction × max_connections` = 64 × 100 = 6.400 låse med standardindstillingerne. Harnessens første forsøg med én transaktion pr. tenant (ca. 8.000 vurderinger) fejlede med `out of shared memory` (hint: `max_locks_per_transaction`). Seedingen kører derfor nu i batches på 250 risici. Den atomiske Excel-import (op til 1.000 risici med vurderinger i én transaktion) tager tilsvarende op til ca. 1.000 låse; flere samtidige maksimale importer kan derfor udtømme tabellen. Det er ikke målt her. Anbefaling: test samtidige maksimale importer i Azure-testmiljøet, og overvej at hæve serverparameteren `max_locks_per_transaction` (fx 256).

## 7. Reproduktion

```bash
cd backend
.venv/bin/python -m perf.run --seed-jobs 6 --keep-db
```

Kræver `RISK_TEST_DATABASE_URL` (rolle med CREATEDB/CREATEROLE). Resultater: `backend/perf/results/results-20261213-180327.json`; rå målinger pr. sidevisning: `backend/perf/results/samples-20261213-180327.jsonl` (ikke versioneret).
