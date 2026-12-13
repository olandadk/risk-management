# CR-2026-12-13-fase10-reports

Status: **Registreret** (F10-01–F10-03 afgjort af produktejer 2026-12-13; øvrige er fortolkninger) · Fase: 10 · Dato: 2026-12-13 · Plan: `docs/change-requests/plan-Fase 10.md`.

Kontraktændringer: **nej**.
- 01, 02, 02b, 03, 04, 05, 06 og 07 er uændrede, og `scripts/contract-lock.sha256` er uændret.
- Der er ingen ny Alembic-migration (head `0006`). Rapporter gemmes ikke (03: ingen permanente rapportartefakter).

Fase 10 implementerer `createRiskReport` (POST `/units/{unitType}/{unitId}/reports`). Både PDF (HTML/Jinja2 → headless Chromium via Playwright) og PPTX (python-pptx) genereres synkront i HTTP-requesten ud fra ét `REPEATABLE READ`-snapshot (SYNC-001–SYNC-005, REP-001–REP-005).

Frontend:
- UX-015 på `/u/:unitId/reports`. Navigationspunktet hedder »Rapporter«, og registeret har sekundærhandlingen »Generér rapport« (05 §7.5).
- UX-023 på `/admin/branding`. Admin-navigationspunktet hedder »Rapportbranding«, og siden bruger den eksisterende `updateTenant` med `If-Match`.

Nye afhængigheder:
- `jinja2` (HTML-skabelon med autoescape);
- `playwright` (headless Chromium; F10-03);
- `python-pptx` (inkl. pillow og xlsxwriter som transitive);
- `pypdf` (dev; tekstudtræk i tests).

Backend-imaget installerer `libatomic1` og `playwright install --with-deps --only-shell chromium` i `/opt/ms-playwright`, læsbart for app-brugeren 10001.

## Fund afgjort af produktejer 2026-12-13

| ID | Hul | Beslutning |
|---|---|---|
| `F10-01` | REP-006/UX-023 nævner logo, men 04 har kun `logoUrl`, og 03 forbyder upload. Hentning af en ekstern URL server-side er et SSRF-/tilgængelighedsproblem, som kontrakten ikke regulerer. | **»Intet logo i rapporter«:** backend henter aldrig `logoUrl`. Rapporterne viser tenantnavn og primærfarve. Godkendt afvigelse fra REP-006 for logoet. UX-023 bevarer feltet og oplyser, at det ikke bruges i rapporter. |
| `F10-02` | Hvilken vurderingstype skal rapportens matrix vise? | **Residual** (som dashboardets standard). Lukkede risici udelades af matrix og farvefordeling. |
| `F10-03` | Kilde til Chromium (03 nævner Chromium uden at fastlægge installation). | **Playwright-styret Chromium** (`playwright install chromium`), også i Dockerfile. |

## Fortolkninger registreret uden kontraktændring

Detaljer: plan §6.
- **F10-04** Adgang: enhver med synlig enhed (inkl. virksomhedsadministrator); ellers neutral 404.
- **F10-05** Snapshot i `REPEATABLE READ`; rendering efter commit.
- **F10-06** Idempotency: der gemmes kun metadata. Gentagelse regenererer uden ny audit; en anden payload giver 409.
- **F10-07** Audit `report.generated` med metadata (`format`, `language`, `riskCount`, `fileName`).
- **F10-08** Del 1: Residual-matrix med antal pr. celle plus en separat placeringsliste med Risk ID'er; register; farve-, status- og handlingsfordeling.
- **F10-09** Del 2 pr. risiko med felter i fast rækkefølge og forældrekategori (CAT-007).
- **F10-10** Overflow: fortsættelsessider og -slides; intet afkortes.
- **F10-11** Branding: tekstfarven vælges efter WCAG-kontrast.
- **F10-12** Filnavn `risikorapport-`/`risk-report-<KODE>-<dato>` med `filename` og `filename*`.
- **F10-13** Grænser: højst 1.000 risici (→ 409). Chromium-timeout 60 s (→ 500). Ingen matrix → 409.
- **F10-14** Ingen rapporthistorik.
- **F10-15** UX-015: detaljer i plan §6.
- **F10-16** UX-023: detaljer i plan §6.

## Rollback

Revertér fase-commit'en. Der er ingen migration og ingen data at rydde op i, ud over auditposter `report.generated`, som er append-only og må blive. Dockerfile-trinnet for Chromium forsvinder med revert.
