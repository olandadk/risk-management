# Kontraktregister – Risk Management MVP

**Oprettet:** 2026-12-12 (Fase 0)
**Kilde:** `docs/06-implementation-guide.md` §4, §6 Fase 0, §9 Gate A og §14
**Kontrol:** `scripts/verify-contracts.py` kræver, at CP-01–CP-05 findes med status, ejer, blokering og frist.

Statusværdier i dette register: `LØST`, `ÅBEN`, `FORESLÅET` (løsning beskrevet, ikke godkendt), `TODO-CONTRACT` (hul eller modstrid, som kræver change request).

Opdateret 2026-12-12 ved `CR-2026-12-12-fase0-closure`. Ejer »Produktejer« betyder, at beslutningen ikke kan træffes af kodegeneratoren. Frister markeret »Fastsættes af produktejer« er **ikke** fastsat, og punktet er derfor ikke lukket.

---

## 1. Kendte kontraktpunkter (06 §4)

| ID | Titel | Status | Ejer | Blokerer | Frist | Beslutning / næste skridt |
|---|---|---|---|---|---|---|
| `CP-01` | Program/projekt i én `organizational_units`-tabel | LØST | Produktejer (lukket i baseline) | Intet | Lukket | 03-architecture.md og SQL bruger én tabel med `unit_type`. Ingen `programs`/`projects`-tabeller. Verificeres i Fase 2 (Gate B). |
| `CP-02` | RLS som defense-in-depth, men 01-requirements.md §23.6 (linje 1253) beskriver RLS som »mulig senere forstærkning«, mens SQL v2 har `ENABLE/FORCE ROW LEVEL SECURITY` | ÅBEN (ejer og frist fastsat) | Produktejer / Tech Lead | Produktionsrelease (Gate F). Fase 2-integrationstests af RLS skal køre, men blokeres ikke. | Før Fase 12 (Release og drift) | Fastsat ved `CR-2026-12-12-fase0-closure`. Kræver stadig PostgreSQL 15+-test af definer/resolver, SECURITY DEFINER, `security_invoker`-views og negative cross-tenant-tests. |
| `CP-03` | `If-Match`/`version` (API) ↔ `row_version` (SQL) | LØST | Produktejer (godkendt 2026-12-12); backend-lead (implementering) | Intet (løsning godkendt) | Lukket | `docs/adr/ADR-0001-optimistic-concurrency.md` godkendt ved `CR-2026-12-12-fase0-closure`. Implementeres og testes fra Fase 3. |
| `CP-04` | Udgået | LØST (udgået) | Produktejer | Intet | Lukket | Historisk løst i revisionen 2026-12-03; dokumenteret i 06 §4 ved `CR-2026-12-12-fase0-closure`. |
| `CP-05` | Arkitekturfilnavn normaliseret; `operationId` uændrede | LØST | Produktejer (lukket i baseline) | Intet | Lukket | Filnavnet er `03-architecture.md`. `operationId`-værdier bevares præcist; omdøbning er særskilt kontraktændring. Kontrolleret af verify-contracts (entydighed). |

## 2. Nye fund fra Fase 0

| ID | Titel | Status | Ejer | Blokerer | Frist | Beskrivelse og reference |
|---|---|---|---|---|---|---|
| `F0-01` | Dubleret schema-nøgle `CatalogUpdate` i OpenAPI | LØST | Produktejer | Intet | Lukket | Dublet fjernet ved `CR-2026-12-12-fase0-closure`. |
| `F0-02` | Antal `operationId` afviger fra 06 §14 | LØST | Produktejer | Intet | Lukket | 06 §14 opdateret til 78 operationer. |
| `F0-03` | Antal krav-ID'er afviger fra 06 §2.2 | LØST | Produktejer | Intet | Lukket | 06 §2.2 opdateret til 189 krav-ID'er (inkl. `SYNC-*`/`DCR-*`). |
| `F0-04` | `If-Match` ikke konsekvent på muterende operationer | LØST | Produktejer | Intet | Lukket | `412` tilføjet på `upsertAssessmentDraft`/`deleteAssessmentDraft`; `CLAUDE.md` §3 præciseret med de tre undtagelser. |
| `F0-05` | `02b-database-roles.sql` uden for manifest; afvigende rodkopi | LØST | Produktejer | Intet | Lukket | Optaget i 06 §2.1; rodkopi slettet (SQL identisk, kun kommentarer/CRLF afveg). |
| `F0-06` | `07-consistency-review.md` »NOT READY FOR IMPLEMENTATION« | LØST (beslutning) | Produktejer | Runtime-stopkriterier blokerer fortsat de faser, de er flyttet til (se 07) | Lukket | 07 sat til READY FOR IMPLEMENTATION; runtime-tests er ikke udført, men flyttet til Fase 2/3/8/9/12-porte. |
| `F0-07` | Rolle-formulering i `CLAUDE.md` vs. OpenAPI | LØST | Produktejer | Intet | Lukket | `CLAUDE.md` §2 nævner nu `TENANT_ADMIN`/`MEMBER` (tenant) og `UNIT_ADMIN`/`USER` (enhed). |
| `F0-08` | Redocly-lint: `nullable` uden `type`-søster (20 fejl) | LØST | Produktejer | Intet | Lukket | 19 felter fik `type: object`; `MitigatingActionInput.localUnitType` (F0-08b) fik `type: string`, da `UnitType` er en string-enum. Begge ved `CR-2026-12-12-fase0-closure` (tillæg). |

## 2a. Nye fund fra Fase 1

| ID | Titel | Status | Ejer | Blokerer | Frist | Beskrivelse og reference |
|---|---|---|---|---|---|---|
| `F1-01` | Intet katalog over `Problem.code` i OpenAPI | TODO-CONTRACT | Produktejer | Fase 3 (første forretningsfejl) | Før Fase 3 | `04` `components.schemas.Problem.code` er påkrævet, men kun eksemplet `VALIDATION_FAILED` findes. Midlertidigt: koder afledt af `components.responses`-navnene (`BAD_REQUEST`, `UNAUTHORIZED`, `FORBIDDEN`, `NOT_FOUND`, `CONFLICT`, `PRECONDITION_FAILED`, `PAYLOAD_TOO_LARGE`, `UNSUPPORTED_MEDIA_TYPE`, `VALIDATION_FAILED`, `RATE_LIMITED`) samt tre uden kontraktgrundlag: `METHOD_NOT_ALLOWED`, `INTERNAL_ERROR`, `SERVICE_UNAVAILABLE`. Samlet i `backend/app/api/problem.py` (`PROBLEM_CODES`). Kræver godkendelse eller et fastsat katalog (CR mod `04`). |
| `F1-02` | `getReadiness` uden response-body; `X-Correlation-ID` ikke refereret | FORESLÅET | Produktejer | Intet | Før Fase 12 | `04` `/health/ready` har `200`/`503` uden `content`; `components.parameters.CorrelationId` bruges ikke af nogen operation og har ingen response-header. Implementeret: 200 uden body, 503 som `Problem`; `X-Correlation-ID` accepteres på alle requests, spejles i svaret og bruges som `Problem.traceId`. Kan formaliseres i `04` ved næste CR. |
| `F1-03` | Sprog før profilsprog kendes | FORESLÅET | Produktejer | Intet | Før Fase 3 | `05` §7.15 nævner kun profilsprog. Implementeret: engelsk browser → `en`, ellers `da` (`frontend/src/i18n/index.ts`). Erstattes af `MeContext.preferredLanguage` i Fase 3. |
| `F1-04` | Git-rod er ikke projektmappen | ÅBEN | Tech Lead | CI kører ikke på GitHub, før det er løst | Før første push | `git rev-parse --show-toplevel` = `/Users/home/Desktop`. `.github/workflows/ci.yml` ligger i projektmappen og forudsætter, at den er repository-roden. |

## 3. Gate A-status ved Fase 0-afslutning

Se afslutningsrapporten i `docs/change-requests/plan-Fase 0.md` og output fra `scripts/verify-contracts.sh`.
