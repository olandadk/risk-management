# 03-architecture.md – Risk Management MVP

**Version:** 3.1 – contract revision, 2026-12-03
**Status:** Candidate baseline; not production validated.

## Binding decisions
- React + TypeScript frontend, Python 3.12+ FastAPI backend, Pydantic, SQLAlchemy, Alembic, PostgreSQL 15+.
- Microsoft Entra ID OAuth2 Authorization Code with PKCE; validated Bearer tokens, never BFF cookies. `X-Tenant-ID` is an untrusted tenant selector.
- One physical `organizational_units` table with `unit_type` and optional `parent_program_id`; `/programs` and `/projects` are logical API resources.
- SaaS multi-tenancy and dedicated customer deployment from one codebase. Business permissions enforced server-side and by tenant-scoped database queries.
- **No background worker, message queue, Service Bus, outbox, asynchronous job tables, job polling, or permanent report artifacts in MVP.**
- Excel preview and confirmed atomic import are synchronous FastAPI requests. PDF and editable PPTX are generated and downloaded directly in a synchronous response.

## Components and flows
Browser React SPA -> HTTPS FastAPI -> PostgreSQL. Excel parser, report rendering, authorization, risk domain and audit are FastAPI modules, not separate services. SharePoint documents are external HTTPS links; no file upload storage.

### Initial identity resolution (before tenant selection)
1. Validate Entra JWT signature, issuer, audience, tid and oid.
2. `GET /me` uses only a dedicated, restricted identity resolver role to call `resolve_identity_tenants(tid,oid)`; never trust caller-supplied identity parameters.
3. Resolver returns only active tenant memberships and no risk data. Its function EXECUTE privilege is revoked from PUBLIC and the ordinary tenant runtime role.
4. User selects a tenant. All later requests validate membership, set transaction-local `app.tenant_id` and enforce PostgreSQL RLS.
5. Deployment must test SECURITY DEFINER ownership, FORCE RLS interactions, DB role grants and no tenant context leakage across pooled connections. A trusted privileged resolver is an explicit exception, not a general bypass.

### Domain and data
- `users`, `tenant_user_roles`, `unit_memberships` represent separate company profiles and per-unit roles; SQL tenant_role `tenant_admin`/`member` maps to API TENANT_ADMIN/MEMBER. No Viewer role.
- `tenants.row_version` and row versions on mutable entities support compare-and-swap `If-Match` updates; verify atomically in SQL and HTTP contract tests.
- `organizational_units.description`, `unit_memberships.is_active`, and `risk_unit_links.id` are part of the contract.
- `assessment_drafts` store incomplete work; explicit save creates immutable assessment versions. Linked units may be `NOT_ASSESSED` until their own assessment is saved.
- Current matrix colors follow current effective risk appetite; saved assessment snapshots retain historical color/version.
- Audit events are written server-side in the same transaction as business mutations.

### Synchronous import
- `POST /units/{unitType}/{unitId}/imports/preview` validates XLSX and persists tenant-scoped normalized `import_staging_rows` associated with `import_batches`; returns JSON preview in the same request.
- `POST /imports/batches/{batchId}/confirm` rereads staged data, resolves catalogs, checks access, then creates risks and actions atomically; no partial batch.
- Validate file type, size, row count, spreadsheet formulas/macros, duplicate hashes, expiration and replay. Enforce request timeouts and clear errors.

### Synchronous export
- `POST /units/{unitType}/{unitId}/reports` returns PDF or editable PPTX bytes with correct Content-Type and Content-Disposition, using a consistent authorized risk snapshot.
- Reports include owned activated risks including closed; closed risks are excluded from active matrix. Long content flows to additional pages/slides.
- Enforce bounded report size/time/memory. No worker, queue, job status, polling or blob download route.

### Dashboard and UX
- Interactive 5×5 matrix and owned/linked risk tabs.
- Dashboard summary plus lists of due/overdue mitigating actions and risk reviews.
- Linked risks expose local unit-specific assessments and an explicit Not Assessed state.
- Optional onboarding wizard can be completed/skipped; administrator-only anonymization is audited.
- Danish and English localized system text; user-authored risk content is not auto-translated.

## Security and operations
- Runtime database role is not table owner, superuser or BYPASSRLS. Use FORCE RLS on tenant tables; secure `security_invoker` views and SECURITY DEFINER functions.
- Test cross-tenant IDOR/BOLA, RLS fail-closed, revoked memberships, role escalation, invalid tokens, Excel payloads, XSS and unsafe external URLs.
- CSP, HSTS, CORS allowlist, rate limits, secrets management, least-privilege identities and redacted logs.
- Containerized deployment to vendor Azure or customer infrastructure; isolated dev/test/prod, CI/CD, Alembic migrations, dependency scanning and audit observability.
- Backup/PITR, RPO/RTO, residency, retention and customer responsibilities are deployment-specific and require approval before production.
- Supplier tenant provisioning (ONB-007) is an operator-run container job using the runtime role under FORCE RLS; no HTTP surface and no supplier role.

## Release gates
1. Run SQL against clean PostgreSQL 15+; test FK, triggers, RLS, security definer grants, `GET /me` and concurrent updates.
2. Validate OpenAPI references, all path parameters, exact request/response fields and permissions.
3. End-to-end test draft CRUD, onboarding, anonymization, due lists, linked assessments, import rollback and direct PDF/PPTX download.
4. No code generation until unresolved high/critical contract issues are explicitly approved or fixed.

## Sikkerhedspræcisering 2026-12-03
- FORCE RLS gælder også table owner. Identity-definer må derfor være en dedikeret NOLOGIN-rolle med BYPASSRLS og mindst mulige SELECT-rettigheder, adskilt fra runtime API-rolle. EXECUTE gives kun til begrænset resolver-rolle. Dette er en deploy-forudsætning og skal bevises i PostgreSQL 15+ tests.
- Synchronous import batches har `expires_at` og afvises ved overskredet deadline.
- Ingen worker, queue, outbox eller blob-download til rapporter.
