#!/usr/bin/env bash
set -euo pipefail

echo "🚀 Klargør Risk Management MVP projektstruktur på macOS..."

# 1. Opret mappestruktur jf. 06-implementation-guide.md §5
mkdir -p .claude/commands
mkdir -p docs/adr
mkdir -p docs/change-requests
mkdir -p docs/ui-reference
mkdir -p backend
mkdir -p frontend
mkdir -p infra
mkdir -p scripts

# Flyt evt. eksisterende 01-06 filer fra roden ind i docs/
for f in 01-requirements.md 02-database-schema.sql 03-architecture.md 04-api-spec.yaml 05-ux-spec.md 06-implementation-guide.md; do
  if [ -f "$f" ]; then
    mv "$f" "docs/$f"
    echo "📁 Flyttede $f -> docs/$f"
  fi
done

# 2. Opret .gitignore
cat << 'GITIGNORE' > .gitignore
# Python / Backend
.venv/
__pycache__/
*.py[cod]
*$py.class
.pytest_cache/
.mypy_cache/
.ruff_cache/
htmlcov/
.coverage

# Node / Frontend
node_modules/
frontend/dist/
frontend/.vite/
*.tsbuildinfo

# Miljøvariabler & Secrets
.env
.env.*
!.env.example

# macOS & IDE
.DS_Store
.vscode/
.idea/
GITIGNORE

# 3. Opret docker-compose.yml (PostgreSQL 16 til lokal udvikling og RLS-tests)
cat << 'COMPOSE' > docker-compose.yml
services:
  postgres:
    image: postgres:16-alpine
    container_name: risk-mvp-postgres
    environment:
      POSTGRES_DB: risk_mvp
      POSTGRES_USER: risk_owner
      POSTGRES_PASSWORD: local_dev_password
    ports:
      - "5432:5432"
    volumes:
      - risk_mvp_pgdata:/var/lib/postgresql/data
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U risk_owner -d risk_mvp"]
      interval: 5s
      timeout: 5s
      retries: 5

volumes:
  risk_mvp_pgdata:
COMPOSE

# 4. Opret CLAUDE.md
cat << 'CLAUDEMD' > CLAUDE.md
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
  - Roller er kun `TENANT_ADMIN`, `UNIT_ADMIN` og `USER` (ingen Viewer-rolle, ingen selvregistrering).
  - Gemte risikovurderinger (`risk_assessments`) og publicerede matricer (`matrix_versions`) er 100% immutable (append-only).
  - Farvezoner slås altid op i den gældende 5×5-matrixcelle – aldrig hårdkodede scoreintervaller.
  - Afslutning af en mitigerende handling ændrer aldrig automatisk Residual eller Target Risk.
  - Dokumenter lagres ikke i appen (kun eksterne HTTPS-links).

## 3. Repository-struktur og lagdeling
- `backend/app/api/v1/`: Tynde FastAPI-routere. **Forbudt** at kalde SQLAlchemy direkte fra routere.
- `backend/app/application/`: Use cases, transaktionsstyring, `If-Match` (`row_version`) CAS-tjek, `Idempotency-Key` håndtering og auditlogning i samme transaktion.
- `backend/app/domain/`: Rene domæneregler og validering.
- `backend/app/infrastructure/`: SQLAlchemy-modeller, repositories (skal altid modtage valideret `tenant_id`), Excel-parser (`openpyxl`), PDF-generator (Jinja2 + Chromium) og PPTX-generator (`python-pptx`).
- `frontend/src/api/generated/`: Auto-genereret TypeScript-klient fra `docs/04-api-spec.yaml` (må aldrig håndredigeres). Klienten skal automatisk sende `Idempotency-Key` (UUID v4) på muterende `POST`-kald og `If-Match` på `PATCH`/`PUT`/`DELETE`.

## 4. Visuelle referenceeksempler (`docs/ui-reference/`)
- Brug filer i `docs/ui-reference/` udelukkende til visuelt hierarki, spacing, kortdesign, 5×5-matrixlayout og PDF/PPTX-sidestruktur.
- Brug dem **aldrig** til datafelter, kolonner, statusnavne eller filtre. Funktioner uden for MVP (fx rapportfiltre, inline-redigering i tabeller, filupload) skal udelades.

## 5. Obligatorisk arbejdsform og verifikationskommandoer
Implementér kun **én fase ad gangen** jf. `docs/06-implementation-guide.md` §6–§8. Lever altid en kort plan før kodeændringer, og kør disse checks før en fase meldes færdig:
- OpenAPI lint: `npx @redocly/cli lint docs/04-api-spec.yaml`
- DB migration: `alembic -c backend/alembic.ini upgrade head`
- Backend lint/types/test: `ruff check backend && black --check backend && mypy backend/app && pytest backend/tests`
- Frontend lint/test/build: `npm --prefix frontend run lint && npm --prefix frontend run test && npm --prefix frontend run build`
CLAUDEMD

# 5. Opret .claude/settings.json
cat << 'SETTINGS' > .claude/settings.json
{
  "permissions": {
    "allow": [
      "Bash(pytest*)",
      "Bash(ruff*)",
      "Bash(black*)",
      "Bash(mypy*)",
      "Bash(alembic*)",
      "Bash(npm*)",
      "Bash(npx @redocly/cli*)",
      "Bash(docker compose*)",
      "Bash(shasum*)",
      "Bash(git status)",
      "Bash(git diff*)"
    ]
  }
}
SETTINGS

# 6. Opret .claude/commands/implement-phase.md
cat << 'CMD' > .claude/commands/implement-phase.md
Implementér kun **$ARGUMENTS** i Risk Management MVP.

1. Læs `docs/06-implementation-guide.md` (specifikt afsnit 6, 7 og 9 for denne fase) samt de relevante dele af `docs/01-requirements.md`, `docs/02-database-schema.sql`, `docs/02b-database-roles.sql`, `docs/03-architecture.md`, `docs/04-api-spec.yaml` og `docs/05-ux-spec.md`.
2. Skriv først din implementeringsplan til `docs/change-requests/plan-$ARGUMENTS.md` med sporbarhed (krav-ID'er, UX-ID'er, OpenAPI operationIds), berørte tabeller/filer, autorisationsgrænser og planlagte tests.
3. Implementér derefter kode og tests samlet inden for fasens tilladte omfang.
4. Kør alle relevante verifikationskommandoer fra `CLAUDE.md` og fasens kvalitetsporte i `docs/06-implementation-guide.md` §9.
5. Afslut med den obligatoriske afslutningsrapport fra `docs/06-implementation-guide.md` §7.4.
CMD

# 7. Opret docs/02b-database-roles.sql (REV-007)
cat << 'ROLES' > docs/02b-database-roles.sql
-- Risk Management MVP - PostgreSQL Role Bootstrap (REV-007)
-- Run once per database cluster/instance before starting FastAPI.

BEGIN;

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'risk_identity_definer') THEN
        CREATE ROLE risk_identity_definer NOLOGIN BYPASSRLS;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'risk_identity_resolver') THEN
        CREATE ROLE risk_identity_resolver NOLOGIN;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'risk_app') THEN
        CREATE ROLE risk_app NOLOGIN;
    END IF;
END $$;

GRANT USAGE ON SCHEMA risk_management TO risk_identity_definer;
GRANT SELECT ON risk_management.users,
                risk_management.tenants,
                risk_management.tenant_user_roles
    TO risk_identity_definer;

ALTER FUNCTION risk_management.resolve_identity_tenants(uuid, uuid)
    OWNER TO risk_identity_definer;

REVOKE ALL ON ALL TABLES IN SCHEMA risk_management FROM risk_identity_resolver;
GRANT USAGE ON SCHEMA risk_management TO risk_identity_resolver;
GRANT EXECUTE ON FUNCTION risk_management.resolve_identity_tenants(uuid, uuid)
    TO risk_identity_resolver;

GRANT USAGE ON SCHEMA risk_management TO risk_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA risk_management TO risk_app;
GRANT SELECT ON risk_management.product_template_versions,
                risk_management.product_template_level_labels,
                risk_management.product_template_matrix_cells,
                risk_management.product_template_catalog_items
    TO risk_app;
REVOKE INSERT, UPDATE, DELETE ON risk_management.product_template_versions,
                                  risk_management.product_template_level_labels,
                                  risk_management.product_template_matrix_cells,
                                  risk_management.product_template_catalog_items
    FROM risk_app;
REVOKE UPDATE, DELETE ON risk_management.audit_events,
                          risk_management.risk_assessments,
                          risk_management.risk_assessment_values,
                          risk_management.risk_status_history,
                          risk_management.risk_ownership_history,
                          risk_management.mitigating_action_history,
                          risk_management.follow_up_entries,
                          risk_management.user_anonymization_events
    FROM risk_app;
REVOKE EXECUTE ON FUNCTION risk_management.resolve_identity_tenants(uuid, uuid)
    FROM risk_app, PUBLIC;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA risk_management TO risk_app;

COMMIT;
ROLES

# 8. Beregn og vis SHA-256 hashes til 06-implementation-guide.md §2.1
echo ""
echo "🔐 Beregner SHA-256 hashes (opdatér tabellen i docs/06-implementation-guide.md §2.1 med disse):"
for f in docs/01-requirements.md docs/02-database-schema.sql docs/03-architecture.md docs/04-api-spec.yaml docs/05-ux-spec.md; do
  if [ -f "$f" ]; then
    shasum -a 256 "$f"
  else
    echo "⚠️  MANGLER: $f (husk at lægge den i docs/)"
  fi
done

# 9. Initialisér Git hvis ikke allerede gjort
if [ ! -d .git ]; then
  git init
  echo "✅ Git repository initialiseret."
fi

echo ""
echo "🎉 Klargøring færdig!"
echo "Næste skridt:"
echo "  1. Læg dine gamle UI-skærmbilleder og rapporteksempel i docs/ui-reference/"
echo "  2. Indsæt de opdaterede SHA-256 hashes ovenfor i docs/06-implementation-guide.md §2.1"
echo "  3. Kør: docker compose up -d"
echo "  4. Kør: git add . && git commit -m 'chore: initial specification baseline'"
echo "  5. Start Claude Code med kommandoen: claude"
