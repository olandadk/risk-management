# CR-2026-12-13-fase8-dashboard-audit

Status: **Registreret** (fortolkninger; F8-06 afgjort af produktejer 2026-12-13) · Fase: 8 · Dato: 2026-12-13 · Plan: `docs/change-requests/plan-Fase 8.md`.

Kontraktændringer: **nej**.
- 01, 02, 02b, 03, 04, 05 og 06 er uændrede, og `scripts/contract-lock.sha256` er uændret.
- Der er ingen ny Alembic-migration. Tabeller, `effective_matrix_version_id()`, `audit_events` og grants findes allerede (head `0006`).

Fase 8 implementerer de fem operationer under Dashboard og Audit i 04: `getDashboardSummary`, `getDashboardMatrix`, `listDashboardActionsDue`, `listDashboardReviewsDue` og `listAuditEvents`.

Frontend:
- UX-004 Dashboard på `/u/:unitId/dashboard` erstatter pladsholderen.
- UX-024 Auditlog på `/admin/audit`, kun for virksomhedsadministrator.
- UX-013 visning 3, »Auditspor«, under Historik.

## Fund, der krævede beslutning

| ID | Hul | Beslutning |
|---|---|---|
| `F8-06` | `upcomingActions`/`upcomingReviews` (04) og »kommende« deadlines/revurderinger (DSH-008, 05 UX-004) har intet tidsvindue i 01–05. | **Produktejer 2026-12-13: »Alle fremtidige«**: dato ≥ i dag (UTC), ingen øvre grænse. Intet vindue er opfundet. LØST. |

## Fortolkninger registreret uden kontraktændring

- **F8-01** Adgang: dashboardet kræver en synlig enhed (medlem eller virksomhedsadministrator). Ellers, ved ukendt enhed, forkert `unitType` eller fremmed tenant → neutral 404.
- **F8-02** Datagrundlag (DSH-002/003/011):
  - Kun enhedens egne, aktiverede og ikke-slettede risici; kladder og tilknyttede risici indgår aldrig.
  - Matrix, farver og forfald udelader `CLOSED`. Statusfordelingen viser altid OPEN, MITIGATING, ACCEPTED og CLOSED, også med 0.
  - Seneste vurdering pr. risiko tæller én gang.
- **F8-03** `riskType`:
  - Værdien kommer fra ejerenhedens seneste gemte vurdering. Farven slås op i den aktuelt gældende matrix (DSH-010, MAT-021); snapshot ændres ikke.
  - Mangler typen (fx Target), udelades risikoen (DSH-006).
  - Farvefordelingen viser altid GREEN, YELLOW, ORANGE og RED.
  - Uden gældende matrix → 409 `NoEffectiveMatrix`.
- **F8-04** Handlinger i scope: fælles handlinger og enhedens egne lokale handlinger. Andre enheders lokale handlinger udelades. Handlingsstatusfordelingen omfatter også lukkede risikoers handlinger og viser alle fire statusser.
- **F8-05** Forfald:
  - Handlinger: kun åbne (NOT_STARTED, IN_PROGRESS) på aktive, ikke-lukkede risici.
  - Revurderinger: kun aktive, ikke-lukkede risici med `nextReviewDate`.
  - Overskredet = dato < i dag (UTC).
- **F8-07** Lister sorteres med overskredne først, derefter nærmeste dato, derefter Risk ID og id. Der er ingen paginering (04 deklarerer ingen).
- **F8-08** `listAuditEvents`:
  - Sorteres nyeste først med keyset-cursor.
  - Filtre: `objectType` (eksakt), `objectId`, `from` (inklusiv) og `to` (eksklusiv). `from` > `to` giver 422 som standardvalidering (jf. F3-06).
  - `id` returneres som streng. `correlationId` falder tilbage til `request_id` og derefter `""`.
  - Poster uden `object_id` udelades.
- **F8-09** Ingen secrets i auditvisningen:
  - `source_ip`, `user_agent` og `request_id` eksponeres aldrig.
  - Følsomme nøgler i `before`/`after` maskeres rekursivt som `"***"`.
- **F8-10** UX-013 Auditspor: `objectType=risk` og `objectId`. Vises kun for `TENANT_ADMIN`, fordi `listAuditEvents` er tenant-admin-only.
- **F8-11** Import- og rapportknapper på dashboardet følger i Fase 9/10.
- **F8-12** p95 kan måles: `RequestTimingMiddleware` logger metode, rute-template, status, `durationMs` og korrelations-ID. Selve p95-målingen med realistiske data hører til Fase 12.

## Rollback

`git revert` af Fase 8-commit'en. Der er ingen migration eller kontraktændring at rulle tilbage.
