# CLAUDE.md – Risk Management MVP

## 1. Autoritativt kildegrundlag (Læs altid før ændringer)
Dette projekt er kontraktstyret. Ved enhver tvivl eller konflikt har dokumenterne i `docs/` forrang i denne rækkefølge:
- Forretningskrav og MVP-scope: `docs/01-requirements.md`
- Fysisk database og RLS: `docs/02-database-schema.sql` og `docs/02b-database-roles.sql`
- Teknisk arkitektur og sikkerhed: `docs/03-architecture.md`
- HTTP-kontrakt, paths, schemas og enums: `docs/04-api-spec.yaml`
- Skærmstruktur, UX-regler og flows: `docs/05-ux-spec.md`
- Faser, kvalitetsporte og arbejdsprotokol: `docs/06-implementation-guide.md`

**STOP-REGEL:** Opfind aldrig nye tabeller, kolonner, endpoints, statusser, roller eller forretningsregler. Hvis du opdager et hul eller en modstrid mellem dokumenterne, STOP den berørte funktion, opret en `TODO-CONTRACT` kommentar og rapporter det til brugeren.

## 2. Ufravigelige arkitektur- og MVP-grænser
- **Stack:** Frontend er React 19 + TypeScript + Vite (`frontend/`). Backend er Python 3.12 + FastAPI + Pydantic v2 + SQLAlchemy 2.x async + Alembic + psycopg 3 (`backend/`). Database er PostgreSQL 15+.
- **Synkron arkitektur:** Excel-preview, atomisk Excel-import og PDF/PowerPoint-generering kører **synkront** i FastAPI HTTP-requesten. Ingen background worker, Celery, message queue, Service Bus, transactional outbox, job-tabeller eller polling.
- **Auth & Tenantisolering:** Microsoft Entra ID OAuth2 PKCE (Bearer tokens, aldrig BFF cookies). `X-Tenant-ID` er kun en selector; backend validerer altid medlemskab og sætter `SET LOCAL app.tenant_id` i en eksplicit transaktion for PostgreSQL `FORCE ROW LEVEL SECURITY`.
- **Tenantless bootstrap:** `GET /me` bruger udelukkende den begrænsede `risk_identity_resolver`-rolle til at kalde `resolve_identity_tenants(tid, oid)`.
- **Domæneinvarianter:**
  - Programmer og projekter ligger i én fælles tabel (`organizational_units`).
  - Roller er kun tenant-rollerne `TENANT_ADMIN` og `MEMBER` samt enhedsrollerne `UNIT_ADMIN` og `USER` (ingen Viewer-rolle, ingen selvregistrering).
  - Gemte risikovurderinger (`risk_assessments`) og publicerede matricer (`matrix_versions`) er 100% immutable (append-only).
  - Farvezoner slås altid op i den gældende 5×5-matrixcelle – aldrig hårdkodede scoreintervaller.
  - Afslutning af en mitigerende handling ændrer aldrig automatisk Residual eller Target Risk.
  - Dokumenter lagres ikke i appen (kun eksterne HTTPS-links).

## 3. Repository-struktur og lagdeling
- `backend/app/api/v1/`: Tynde FastAPI-routere. **Forbudt** at kalde SQLAlchemy direkte fra routere.
- `backend/app/application/`: Use cases, transaktionsstyring, `If-Match` (`row_version`) CAS-tjek, `Idempotency-Key` håndtering og auditlogning i samme transaktion.
- `backend/app/domain/`: Rene domæneregler og validering.
- `backend/app/infrastructure/`: SQLAlchemy-modeller, repositories (skal altid modtage valideret `tenant_id`), Excel-parser (`openpyxl`), PDF-generator (Jinja2 + Chromium) og PPTX-generator (`python-pptx`).
- `frontend/src/api/generated/`: Auto-genereret TypeScript-klient fra `docs/04-api-spec.yaml` (må aldrig håndredigeres). Klienten skal automatisk sende `Idempotency-Key` (UUID v4) på muterende `POST`-kald og `If-Match` på alle `PATCH`/`PUT`/`DELETE`-endpoints, der definerer `If-Match` i `04-api-spec.yaml`. Undtaget (ingen `If-Match` i kontrakten): `updateMyPreferences`, `deleteRiskUnitLink` og `deleteDocumentLink`.

## 4. Visuelle referenceeksempler (`docs/ui-reference/`)
- Brug filer i `docs/ui-reference/` udelukkende til visuelt hierarki, spacing, kortdesign, 5×5-matrixlayout og PDF/PPTX-sidestruktur.
- Brug dem **aldrig** til datafelter, kolonner, statusnavne eller filtre. Funktioner uden for MVP (fx rapportfiltre, inline-redigering i tabeller, filupload) skal udelades.

## 5. Obligatorisk arbejdsform og verifikationskommandoer
Implementér kun **én fase ad gangen** jf. `docs/06-implementation-guide.md` §6–§8. Lever altid en kort plan før kodeændringer, og kør disse checks før en fase meldes færdig:
- OpenAPI lint: `npx @redocly/cli lint docs/04-api-spec.yaml`
- DB migration: `alembic -c backend/alembic.ini upgrade head`
- Backend lint/types/test: `ruff check backend && black --check backend && mypy backend/app && pytest backend/tests`
- Frontend lint/test/build: `npm --prefix frontend run lint && npm --prefix frontend run test && npm --prefix frontend run build`

## Lokal verifikation før afslutning
Kør altid `./scripts/verify.sh` (og med kørende database `docker compose up -d db`, hvis databaselag eller migrationer er ændret) før en kodeændring afsluttes eller committes.
