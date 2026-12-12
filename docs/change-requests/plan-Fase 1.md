# Implementeringsplan – Fase 1: Projektfundament, CI og kontraktskelet

**Dato:** 2026-12-12
**Fase:** 1 (jf. `docs/06-implementation-guide.md` §6 »Fase 1«)
**Status:** Plan – skrevet før kodeændringer (jf. §7.2 og §8, sidste afsnit)
**Godkendte ADR/CR ved start:** `CR-2026-12-12-fase0-closure`, `ADR-0001` (CP-03 – bruges først fra Fase 3; ikke relevant her).

---

## 1. Sporbarhed

| Type | ID'er | Omfang i Fase 1 |
|---|---|---|
| OpenAPI `operationId` | `getLiveness`, `getReadiness` | Fuldt implementeret under base path `/api/v1` (`security: []`). |
| OpenAPI komponenter | `Problem`, `FieldError`, `parameters.CorrelationId` (`X-Correlation-ID`), `responses.*` (problem+json) | Fælles RFC 9457-fejlmodel og korrelations-ID for alle svar. |
| Krav (`01`) | §23.1 (secrets ikke i repo, ingen frontend-autorisation), §23.3 (containerisering, konfiguration), §23.6 (versioneret API, eksplicitte oversættelser), `I18N-001`, `I18N-002` (delvist: skift i UI, ikke gemt), `I18N-004` (navigation/knapper/fejl), `I18N-005`, `I18N-006`, `I18N-007`, `SYNC-002` (ingen worker/kø) | Fundament – ingen forretningsadfærd. `I18N-003` (gem i profil) kræver `updateMyPreferences` → Fase 3. |
| UX (`05`) | §4.1 global app-shell (produktnavn, sprogskifter, indholdsområde, feedbackregion), §6.2 datatilstande (loading, error med trace-ID + »Prøv igen«, forbidden, not found), §10.2, §11.1, §11.2 (`AppShell`, `PageHeader`, `EmptyState`, `ErrorState`, `LoadingSkeleton`), §11.3, §12 pkt. 1, 2 og 10, §13.1, §13.3 | Skelet. Ingen UX-skærm (`UX-001`–`UX-024`) implementeres færdigt i denne fase. |
| UX-accept | `UX-A03` (neutral 404/403 uden metadata), `UX-A39` (delvist: systemtekst skifter sprog) | |
| Kvalitetsporte | Gate A (uændret, skal fortsat bestå), Gate C (problem response, tynde routere, contract tests for implementerede ops), Gate D (genereret klient, i18n-ressourcer, states), Gate E (ingen tokens/secrets i logs) | |

## 2. Tabeller, constraints, triggers og migrationer

**Ingen.** Alembic-miljøet (`backend/alembic.ini`, `backend/migrations/env.py`) etableres uden revisioner, så `alembic upgrade head` er en verificeret no-op. Den første baseline-migration fra `02-database-schema.sql` hører til Fase 2. Readiness bruger kun `SELECT 1` mod den konfigurerede database.

## 3. Filer, der oprettes

### Backend (`backend/`)
| Fil | Formål |
|---|---|
| `pyproject.toml`, `uv.lock` | Python 3.12, afhængigheder (FastAPI, Pydantic v2, pydantic-settings, SQLAlchemy 2 async, psycopg 3, Alembic, uvicorn) + dev (pytest, httpx, ruff, black, mypy, openapi-schema-validator, PyYAML). Ruff/black/pytest-konfiguration. |
| `app/main.py` | App-factory; `/docs`, `/redoc` og `/openapi.json` slået fra (kontrakten er `docs/04-api-spec.yaml`, ikke FastAPI's genererede). |
| `app/core/config.py` | `Settings` (env-prefix `RISK_`), database-URL som `SecretStr`, ingen defaults med secrets. |
| `app/core/correlation.py` | ASGI-middleware: læser `X-Correlation-ID` (≤100 tegn, sikkert tegnsæt), ellers genereres UUID v4; contextvar; sættes på alle svar. |
| `app/core/logging.py` | Struktureret logning med korrelations-ID; ingen headers/body/token logges. |
| `app/api/problem.py` | `Problem`/`FieldError` (Pydantic), exception handlers → `application/problem+json`; 500 uden intern tekst. |
| `app/api/dependencies.py` | DI for readiness-service. |
| `app/api/v1/router.py`, `app/api/v1/health.py` | Tynde routere med præcise `operation_id`. |
| `app/application/health.py` | Readiness use case (ingen ORM i router). |
| `app/infrastructure/database.py` | Async engine-factory og `ping()` med timeout. Ingen tenantkontekst endnu (Fase 2). |
| `alembic.ini`, `migrations/env.py`, `migrations/script.py.mako`, `migrations/versions/.gitkeep` | Alembic-skelet (async, psycopg). |
| `tests/unit/…`, `tests/contract/…`, `tests/security/…`, `tests/integration/…` | Se §5. |
| `Dockerfile`, `.dockerignore`, `.env.example` | Non-root image (UID 10001). |

### Frontend (`frontend/`)
| Fil | Formål |
|---|---|
| `package.json`, `package-lock.json`, `tsconfig*.json`, `vite.config.ts`, `eslint.config.js`, `index.html` | React 19 + TS + Vite, ESLint (flat), Vitest. |
| `src/api/generated/schema.d.ts` | Genereret med `openapi-typescript` fra `docs/04-api-spec.yaml` (aldrig håndredigeret). |
| `scripts/check-api-generated.mjs` | Reproducerbarhedstjek: regenererer og fejler ved diff. |
| `src/api/client.ts`, `src/api/problem.ts` | `openapi-fetch`-klient mod `/api/v1` og mapping af problem response til UX §13.3-kategorier. Idempotency-Key/If-Match-middleware udskydes til første muterende operation (Fase 3). |
| `src/app/` (`App.tsx`, `router.tsx`, `providers.tsx`) | React Router (data router), TanStack Query-provider, route error boundary. |
| `src/components/` | `AppShell`, `PageHeader`, `LanguageSwitcher`, `LoadingSkeleton`, `EmptyState`, `ErrorState`, `ForbiddenState`, `NotFoundState`. |
| `src/i18n/index.ts`, `src/i18n/da/common.json`, `src/i18n/en/common.json` | `react-i18next`; `<html lang>` opdateres ved sprogskift. |
| `src/styles/tokens.css`, `src/styles/global.css` | Neutrale design tokens (farver, spacing, typografi, fokus) – **ingen risikofarver/zoner**. |
| `src/test/setup.ts` + `*.test.ts(x)` | Se §5. |
| `Dockerfile`, `nginx.conf`, `.dockerignore` | Non-root image (`nginx-unprivileged`, UID 101). |

### Repository
| Fil | Formål |
|---|---|
| `.github/workflows/ci.yml` | CI: Gate A, backend (ruff, black, mypy, pytest, alembic mod PostgreSQL 16), frontend (api-check, lint, test, build), image-build + non-root-kontrol. |
| `docs/contract-register.md` | Nye fund `F1-01`–`F1-03` registreres (registeret er ikke hashlåst). |

**Ingen ændring** af hashbeskyttede dokumenter (`01`–`05`, `02b`, `06`, `07`) eller `CLAUDE.md`.

## 4. Transaktions- og autorisationsgrænser

- `getLiveness`/`getReadiness` er offentlige (`security: []`) og returnerer ingen tenant- eller forretningsdata.
- Readiness åbner én forbindelse, kører `SELECT 1` uden transaktion med forretningsdata og uden `app.tenant_id`; timeout 2 s.
- Ingen auth, tenant-header, RLS-session eller repositories i Fase 1 (Fase 2/3). Frontend har ingen login og ingen midlertidig password-login.

## 5. Planlagte tests

| Familie | Test |
|---|---|
| Unit (backend) | Problem-serialisering (påkrævede felter, `about:blank`, content-type), statuskode→kode-mapping, korrelations-ID-validering. |
| Contract (backend) | Alle FastAPI-routes findes i `04` med samme metode, path og `operationId`; ingen ekstra routes (`/docs`, `/openapi.json` = 404); `getLiveness`-svar valideres mod OpenAPI-schema; alle fejlsvar (404, 405, 422, 500, 503) valideres mod `Problem`. |
| Security (backend) | Overlangt/injiceret `X-Correlation-ID` erstattes; 500 lækker ikke exception-tekst; health kræver ikke token; secrets i settings vises ikke i `repr`. |
| Integration (backend) | Readiness 200 mod rigtig PostgreSQL 16 (docker-compose); 503 når DB er utilgængelig. `alembic upgrade head` mod tom database. |
| Frontend | i18n-paritet (da/en har identiske nøgler); sprogskift opdaterer tekst og `<html lang>`; ErrorState viser trace-ID og »Prøv igen«; NotFound/Forbidden er neutrale; problem-mapping (401/403/404/409/412/422/429/5xx/netværk); ukendt route → NotFound; ingen hex-farver uden for `tokens.css` og ingen risiko-/zone-tokens. |
| Build/CI | `api:check` (reproducerbar klient), lint, test, build, `docker build` af begge images + `Config.User` ≠ root. |

## 6. Konflikter og TODO-CONTRACT

| ID | Observation | Håndtering i Fase 1 |
|---|---|---|
| `F1-01` | **TODO-CONTRACT.** `Problem.code` er påkrævet, men `04` definerer intet katalog over fejlkoder (kun eksemplet `VALIDATION_FAILED`). | Midlertidige koder afledt 1:1 af navnene i `components.responses` (`BAD_REQUEST`, `UNAUTHORIZED`, `FORBIDDEN`, `NOT_FOUND`, `CONFLICT`, `PRECONDITION_FAILED`, `PAYLOAD_TOO_LARGE`, `UNSUPPORTED_MEDIA_TYPE`, `VALIDATION_FAILED`, `RATE_LIMITED`). Uden kontraktgrundlag: `METHOD_NOT_ALLOWED` (405), `INTERNAL_ERROR` (500), `SERVICE_UNAVAILABLE` (503). Samlet ét sted (`app/api/problem.py`) og markeret `TODO-CONTRACT: F1-01`. Produktejer skal godkende eller fastsætte katalog før Fase 3 (første forretningsfejl). |
| `F1-02` | `getReadiness` definerer `200`/`503` uden `content`. `X-Correlation-ID` er defineret som parameter, men refereres ikke af nogen operation og har ingen response-header. | 200 returneres uden body; 503 returneres som `Problem` (Gate C). `X-Correlation-ID` accepteres på alle requests og spejles i svaret; værdien bruges som `Problem.traceId`. Registreres som observation; ingen kontraktændring. |
| `F1-03` | Intet standardsprog før brugerens profilsprog kendes (05 §7.15 nævner kun profilsprog). | Før login: `en`, hvis browserens sprog er engelsk, ellers `da`. Erstattes af `MeContext.preferredLanguage` i Fase 3. Observation. |
| `F1-04` | Git-roden er `/Users/home/Desktop`, ikke projektmappen. | `.github/workflows/ci.yml` placeres i projektmappen og forudsætter, at projektet er repository-roden. Rapporteres; ingen ændring af git-struktur. |
| Værktøj | Node/npm er ikke installeret lokalt. | Frontend-kommandoer og Redocly køres i `node:22`-container med samme kommandoer som `CLAUDE.md` §5. |

---

## 7. Afslutningsrapport (06 §7.4) – 2026-12-12

### 7.1 Ændrede/oprettede filer
- **Ændret:** `docs/contract-register.md` (ny sektion 2a: `F1-01`–`F1-04`).
- **Repository:** `.gitignore` (projektrelative mønstre), `mypy.ini` (mypy-konfiguration i roden, da `CLAUDE.md` kører `mypy backend/app` derfra), `scripts/npm-docker.sh`, `.github/workflows/ci.yml`, `docs/change-requests/plan-Fase 1.md`.
- **Backend:** `pyproject.toml`, `uv.lock`, `alembic.ini`, `Dockerfile`, `.dockerignore`, `.env.example`; `app/{main.py, api/{problem.py, dependencies.py, v1/{router.py, health.py}}, application/health.py, core/{config.py, correlation.py, logging.py}, infrastructure/database.py, domain/__init__.py}` + `__init__.py`; `migrations/{env.py, script.py.mako, versions/.gitkeep}`; `tests/{conftest.py, unit/test_problem.py, unit/test_correlation.py, contract/test_openapi_contract.py, security/test_phase1_security.py, integration/test_readiness_postgres.py}`.
- **Frontend:** `package.json`, `package-lock.json`, `tsconfig{,.app,.node}.json`, `vite.config.ts`, `eslint.config.js`, `index.html`, `Dockerfile`, `nginx.conf`, `.dockerignore`, `scripts/check-api-generated.mjs`; `src/api/{generated/schema.d.ts, client.ts, problem.ts, problem.test.ts}`, `src/app/{App, RouteError, StartPage, providers, routes}.tsx`, `src/app/{queryClient, queryClient.test}.ts`, `src/app/routes.test.tsx`, `src/components/{AppShell, PageHeader, LanguageSwitcher, LoadingSkeleton, EmptyState, ErrorState, ForbiddenState, NotFoundState}.tsx`, `src/components/states.test.tsx`, `src/i18n/{index.ts, i18n.test.ts, da/common.json, en/common.json}`, `src/styles/{tokens.css, global.css, tokens.test.ts}`, `src/test/{setup.ts, render.tsx}`, `src/main.tsx`.

### 7.2 Migrations- og kontraktændringer
Ingen migrationer (Alembic-miljø uden revisioner). Ingen ændring af SQL, OpenAPI, krav, arkitektur, UX, 06/07 eller `CLAUDE.md`.

### 7.3 Testresultater
| Kontrol | Resultat |
|---|---|
| `scripts/verify-contracts.sh` (Gate A: hash, 78 entydige operationId, `$ref`, path-parametre, CP-01–05) | BESTÅET |
| `npx @redocly/cli lint docs/04-api-spec.yaml` (via Docker `redocly/cli:2.91.0`) | Gyldig; 0 fejl, 25 advarsler (eksisterende i spec: `license`, `no-illogical-composition-keywords` m.fl.) |
| `pytest scripts/tests` | 16 passed |
| `ruff check backend` / `black --check backend` / `mypy backend/app` (strict) | Bestået / bestået / 0 fejl i 17 filer |
| `pytest backend/tests` (unit, contract, security, integration mod PostgreSQL 16) | 42 passed |
| `alembic -c backend/alembic.ini upgrade head` mod tom PostgreSQL 16-database | Bestået (no-op; kun `alembic_version` oprettet) |
| `npm ci`, `run api:check`, `run lint`, `run test`, `run build` (via `node:22-alpine`) | Bestået; 44 tests i 6 filer |
| `docker build` backend/frontend + non-root | UID 10001 / UID 101; smoke-test af `/api/v1/health/live` og SPA-fallback OK |

**Ikke kørt:** GitHub Actions-workflowet er ikke eksekveret (ingen remote; se `F1-04`). Frontend og Redocly er kørt i container, ikke med lokal Node.

### 7.4 Afvigelser fra planen
- FastAPI 0.168 eksponerer inkluderede routere via en privat type; route-inventaret i contract-testen bruger derfor den offentlige `app.openapi()` (selve `/openapi.json` er stadig slået fra).
- TypeScript er låst til 5.9.3 (typescript-eslint og openapi-typescript understøtter ikke TS 7).
- Ekstra: `.gitignore` på projektniveau, da git-rodens mønstre (`frontend/dist/`) er relative til `/Users/home/Desktop`.
- Ekstra test: `queryClient.test.ts` (retry-politik for problem-kategorier).

### 7.5 Åbne TODO-CONTRACT
- `F1-01` – katalog over `Problem.code` (blokerer Fase 3). Øvrige: `F1-02`, `F1-03` (FORESLÅET), `F1-04` (ÅBEN), samt uændret `CP-02`.

### 7.6 Hashbeskyttede dokumenter
Uændrede – bekræftet af Gate A (`[A2] OK` for 01, 02, 02b, 03, 04, 05, 06, 07) og `git diff` (tom).

### 7.7 Rollback/recovery
Fasen er rent additiv uden databasemigration: fjern de nye filer (`git clean`/revert af Fase 1-committen) og rul `docs/contract-register.md` tilbage. Lokalt: `docker volume rm risk-mvp-frontend-node-modules`, `docker image rm risk-mvp-backend:phase1 risk-mvp-frontend:phase1`, `rm -rf backend/.venv`. Den lokale database `risk_mvp` er ikke ændret (Alembic-tests kørte i en midlertidig database, som blev slettet).
