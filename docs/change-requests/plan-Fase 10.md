# Plan – Fase 10: PDF- og PowerPoint-rapportering

Status: **Godkendt plan** – F10-01 til F10-03 afgjort af produktejer 2026-12-13 · Dato: 2026-12-13 · Gren: `phase-10-reports` (fra `main` `94c53d7`).

Kilder:
- 01 §18 (REP-001–REP-006), §19 (I18N-004 rapportoverskrifter), CAT-007, LNK-006/008/012, DEL-003, SYNC-001–SYNC-005 og acceptkriterierne 13, 19, 26 og 27.
- 02 `tenant_branding`, `reportable_risk_criteria()`, `effective_matrix_version_id()`, `audit_events` og `idempotency_keys`.
- 03 »Synchronous export«.
- 04 `createRiskReport`, `ReportRequest`, `Branding`, `getTenant` og `updateTenant`.
- 05 UX-015, UX-023, flow 8.8, §4.2/§4.3/§4.4, §7.5, §13.4 og UX-A32–UX-A34.
- 06 §6 Fase 10 og §9–§10 (testfamilien »Rapport«).

**Note om kilder:** `docs/ui-reference/` bruges kun som visuel inspiration: mørk navy-typografi, kort med afrundede hjørner, tabeller med lys header og badges. PDF-eksemplerne (`08-*.pdf`) kunne ikke renderes lokalt, fordi poppler mangler. Datafelter, kolonner og struktur følger alene 01/04/05.

## 1. Sporbarhed

| Krav | Leverance |
|---|---|
| REP-001, LNK-012 | Rapport for én valgt enhed (`/units/{unitType}/{unitId}/reports`); kun enhedens egne risici, aldrig projekternes under et program. |
| REP-002, REP-003, DEL-003, LNK-006 | Grundlag: `reportable_risk_criteria()` + `owner_unit_id = enhed` (aktiverede, ikke-slettede, inkl. lukkede; kladder ude). |
| REP-004, UX-A32 | Ingen filtre i API eller UI. |
| 01 §18.3 Del 1 | Residual-matrix (F10-02), register, farvefordeling og handlingsstatus. |
| 01 §18.3 Del 2 | Én risiko pr. side/slide med alle felter i §18.3. |
| REP-005, UX-A34, acceptkriterie 26 | Fortsættelsessider (PDF) og fortsættelsesslides (PPTX); intet afkortes. |
| REP-006, acceptkriterie 27 | Tenantnavn og primærfarve ensartet i PDF og PPTX; **intet logo** (F10-01). |
| 01 §18.1, UX-A33, acceptkriterie 13 | Fælles rapportmodel; PDF og PPTX bygges af samme snapshot og samme sektionsrækkefølge. |
| I18N-004 | Systemtekster på `language` (da/en); brugerindhold oversættes ikke. |
| SYNC-001–SYNC-004 | Generering i HTTP-requesten; grænser for antal risici og renderingstid. |
| 04 `createRiskReport` | 200 `application/pdf` / `…presentationml.presentation` med `Content-Disposition`; 401/403/404/409/422. |
| UX-015, flow 8.8 | `/u/:unitId/reports`, menupunkt »Rapporter« og sekundær knap »Generér rapport« i registeret (05 §7.5). |
| UX-023 | `/admin/branding` (kun TENANT_ADMIN), `logoUrl` og `primaryColor` via `updateTenant` med `If-Match` samt preview af PDF-forside og PPTX-titelslide. |

## 2. Tabeller og migration

Følgende tabeller læses, uden skemaændringer: `risks`, `risk_assessments`, `risk_assessment_values`, `matrix_*`, `mitigating_actions`, `risk_objectives`, `risk_categories`, `users`, `organizational_units`, `tenants` og `tenant_branding`.

Følgende tabeller skrives: `audit_events` (`report.generated`) og `idempotency_keys`.

**Ingen ny migration** (head forbliver `0006`).

## 3. Filer

- **Backend:**
  - `domain/reports.py`: rapportmodel, sortering, fordelinger, filnavn, kontrastfarve og systemtekster da/en.
  - `infrastructure/db/repositories/reports.py`: bulkforespørgsler til snapshot.
  - `infrastructure/reports/`:
    - `pdf.py`: Jinja2-skabelon + Playwright-Chromium.
    - `pptx.py`: python-pptx med layoutmotor til fortsættelsesslides.
    - `templates/report.html.j2`
  - `application/reports.py`
  - `api/v1/reports.py`
  - Schemas, router, dependencies, `main.py`, `config.py` og `Dockerfile` (Chromium).
- **Afhængigheder:** `jinja2`, `playwright`, `python-pptx`; dev: `pypdf`.
- **Frontend:**
  - `features/reports/` (UX-015).
  - `features/tenants/BrandingPage.tsx` (UX-023).
  - Ruter, SideNav, registerknap, i18n og CSS.
- **Docs:** denne plan, `CR-2026-12-13-fase10-reports.md` og `contract-register.md` §2j.

## 4. Transaktions- og autorisationsgrænser

- **Adgang (F10-04):** enheden skal være synlig for kalderen (medlem eller virksomhedsadministrator), ellers neutral 404, som F8-01. Fremmed tenant eller enhed giver også 404.
- **Snapshot (F10-05):** én transaktion med `REPEATABLE READ` læser alle data, skriver audit og gemmer idempotensnøglen.
  - Renderingen (Chromium/python-pptx) sker efter commit på den uforanderlige rapportmodel og holder derfor ingen databaseforbindelse.
- **Tenantisolering:** alle forespørgsler filtrerer på `tenant_id` og kører under FORCE RLS.

## 5. Beslutninger fra produktejer 2026-12-13

- **F10-01 Logo:** »Intet logo i rapporter«.
  - Backenden henter aldrig `logoUrl`.
  - Rapporterne viser tenantnavn og primærfarve.
  - Godkendt afvigelse fra REP-006 og acceptkriterie 27, for så vidt angår logoet.
  - UX-023 bevarer `logoUrl`-feltet, fordi det er i kontrakten. UI'et oplyser, at logoet ikke indgår i rapporter.
- **F10-02 Matrix:** Del 1 viser én Residual-matrix (dashboardets standard, DSH-004/005). Lukkede risici udelades (DSH-011).
- **F10-03 Chromium:** Playwright-styret headless Chromium (`playwright install chromium`).
  - Lokalt hentes Chromium til Playwrights cache.
  - Backend-imaget installerer Chromium og systemafhængigheder.

## 6. Fortolkninger (uden kontraktændring)

- **F10-04 Adgang:**
  - Alle med en synlig enhed må generere (05 UX-015 »Alle«), også virksomhedsadministrator uden medlemskab. Rapporten er kun læsning.
  - 403 bruges ikke ud over den generelle tenantvalidering.
- **F10-05 Konsistent snapshot:** `REPEATABLE READ`-transaktion. PDF og PPTX for samme snapshot har identiske risici og sektioner.
- **F10-06 Idempotency:**
  - `Idempotency-Key` er påkrævet.
  - Det gemte svar er metadata (`format`, `language`, `fileName`, `riskCount`), ikke filen, fordi `idempotency_keys.response_body` er jsonb.
  - Gentagelse med samme nøgle og payload genererer filen igen ud fra et nyt snapshot uden ny auditpost. Anden payload giver 409.
- **F10-07 Audit:**
  - `action_type = report.generated`, `object_type = organizational_unit` og `object_id`/`unit_id` = enheden.
  - Kun metadata (`format`, `language`, `riskCount`), aldrig rapportindhold.
- **F10-08 Del 1:**
  - **Matrix:** 5×5 i enhedens gældende matrix, med niveaulabels på det valgte sprog. Cellefarve fra matrixcellen. Antal og Risk ID'er pr. celle.
  - **Register:** alle rapporterede risici sorteret efter Risk ID. Kolonner: Risk ID, titel, status, kategori, ansvarlig, Inherent, Residual, Target og næste revurdering.
  - **Farvefordeling:** aktive risici (ikke Closed) efter Residual og aktuel zone, GRØN→RØD.
  - **Handlingsstatus:** fællesmængde og enhedens egne lokale handlinger på de rapporterede risici (F8-04), inkl. lukkede risici.
- **F10-09 Del 2 pr. risiko:**
  - Risk ID og titel, Risk Objective, Risk Event, Cause, Consequence.
  - Kategori, og ved en lokal kategori tillige den overordnede tenantkategori (CAT-007).
  - Status (lukket med lukkedato og begrundelse) og ansvarlig.
  - Inherent, Residual og eventuel Target med P, I, score, zonetekst og begrundelse fra ejerenhedens seneste vurdering.
  - Handlinger (F8-04-scope) med beskrivelse, ansvarlig, deadline og status, sorteret efter deadline.
  - Seneste vurdering (dato, version og vurderet af) og næste revurdering.
  - Farven ledsages altid af tekst (05 §11.1). Zonen er den aktuelle zone i gældende matrix, som dashboardet (DSH-010).
- **F10-10 Overflow (REP-005):**
  - **PDF:** hver risiko starter på en ny side. Indholdet flyder over på fortsættelsessider, og tabelrækker deles ikke.
  - **PPTX:** en layoutmotor estimerer tekstlinjer og fordeler blokke over slides med titlen »Risk ID – Titel (fortsat)«. Tekst, der er længere end en hel slide, deles ved ordgrænser. Registeret pagineres over flere slides.
  - Intet afkortes, hvilket testes med meget langt indhold.
- **F10-11 Branding:**
  - Primærfarven bruges til forside/titelslide, overskrifter og tabelheader.
  - Tekstfarven på primærfarven vælges som hvid eller mørk efter WCAG-kontrast.
  - Samme skrifttypefamilie og layout uanset tenant (UX-023).
- **F10-12 Filnavn:**
  - `risikorapport-<ENHEDSKODE>-<ÅÅÅÅ-MM-DD>.pdf|pptx` (da) eller `risk-report-<UNITCODE>-<YYYY-MM-DD>.pdf|pptx` (en).
  - `Content-Disposition: attachment` med både `filename` (ASCII) og `filename*` (UTF-8).
- **F10-13 Grænser (SYNC-004, konfigurerbare):**
  - Højst 1.000 risici. Over grænsen giver 409 `CONFLICT`, fordi enhedens tilstand forhindrer en rapport.
  - Chromium-timeout 60 s, og fejl giver standard-Problem 500.
  - Ingen gældende matrix giver 409 (som F8-03).
  - En enhed uden risici giver en gyldig rapport med tomt overblik.
- **F10-14 Ingen historik:** 05 §4.4 nævner »Rapportgenerering og historik«, men 03 forbyder permanente rapportartefakter, og 04 har intet historik-endpoint. Derfor vises ingen historik.
- **F10-15 UX-015:**
  - Enheden er read-only.
  - Format PDF/PowerPoint.
  - Sprog med profilsproget som standard.
  - Opsummering af omfang og indhold.
  - Brandingpreview med tenantnavn og primærfarve.
  - Ventetilstand, fejl med »Prøv igen«, som genbruger idempotensnøglen, og direkte download.
- **F10-16 UX-023:**
  - Kun TENANT_ADMIN, under menupunktet »Rapportbranding«.
  - `logoUrl` (https) og `primaryColor` (`#RRGGBB`) med `If-Match`.
  - 412 giver konfliktbesked med genindlæsning (05 §6.5).
  - Preview af PDF-forside og PPTX-titelslide som HTML-skitse.

## 7. Planlagte tests

- **Unit (domæne):**
  - sortering og fordelinger;
  - filnavn og Content-Disposition (inkl. æøå);
  - kontrastfarve;
  - PPTX-layoutmotorens opdeling (ingen tekst går tabt; sammenkædet tekst = original).
- **Renderer:**
  - PDF via Chromium: pypdf-tekstudtræk indeholder alle Risk ID'er og lange tekster ordret; antal sider > antal risici ved langt indhold.
  - PPTX: alle Risk ID'er og den fulde lange tekst findes på tværs af slides; fortsættelsesslides findes; primærfarven bruges.
- **Integration (PostgreSQL):**
  - kun ejede, aktiverede og ikke-slettede risici (inkl. lukkede); kladder, slettede og tilknyttede risici samt projektrisici under et program er udeladt;
  - samme risikosæt i PDF og PPTX;
  - Content-Type og Content-Disposition;
  - audit `report.generated`;
  - idempotent gentagelse uden ny audit og 409 ved anden payload;
  - 404 for outsider, fremmed tenant og ukendt enhed;
  - 409 uden matrix og over grænsen;
  - 422 ved ugyldigt format eller sprog;
  - svar valideret mod 04.
- **Kontrakt:** `PHASE10_OPERATIONS` og 401 for `createRiskReport`.
- **Frontend:**
  - UX-015: formular, standardsprog, omfangstekst, ingen filtre, ventetilstand, download, fejl/retry med samme nøgle, menupunkt og registerknap;
  - UX-023: adgang kun for admin, validering af URL og farve, PATCH med `If-Match`, 412-konflikt og preview.

## 8. Kvalitetsporte

Gate A–E jf. 06 §9; testfamilien »Rapport« i §10. Gate B: ingen ny migration.

## 9. Blokeringer

Ingen. F10-01 til F10-03 er afgjort af produktejer 2026-12-13.

## 10. Verifikation (2026-12-13)

- **Gate A:** `scripts/verify-contracts.sh` grøn. Redocly: 0 fejl og 25 kendte advarsler. `contract-lock.sha256` er OK for 06 og 07, og 01–07 er uændrede.
- **Gate B:** `alembic upgrade head` på en frisk database giver `0006 (head)`. Der er ingen ny migration.
- **Backend:**
  - `ruff check`, `black --check` og `mypy backend/app` er rene (119 filer).
  - `pytest backend/tests`: **818 passed**. Heraf er 18 unit-/renderertests i Fase 10 (rigtig Chromium) og 10 integrationstests mod PostgreSQL, inkl. en test af, at `REPEATABLE READ` er aktiv og ikke lækker til poolen.
- **Frontend:** `lint`, `test` (**173 passed**), `build` og `api:check` er grønne.
- **Docker:** backend-imaget bygger. Chromium genererer en PDF som bruger `app` (uid 10001).
- **Visuel kontrol:** PDF (forside, matrix, placeringsliste, fordelinger, register, detaljesider) og PPTX (forside, overblik, register, risiko, fortsættelsesslide) er gennemset som billeder.

## 11. Afvigelser fra planen

- **Matrixgengivelse (F10-08):** cellerne viser antal risici, og Risk ID'erne står i en separat liste, »Placering i matricen«, sorteret efter score. Begrundelse: lange Risk ID-lister kan ikke stå læsbart i en 5×5-celle på A4 eller på en slide uden afkortning (REP-005).
- **Audit (F10-07):** metadata indeholder også `fileName`. Det er stadig ikke rapportindhold.
- **Timeout:** Chromium-timeout giver standard-Problem 500 uden en særlig kode, fordi 04 ikke definerer 504/503 for `createRiskReport`.
- **ui-reference:** brugt alene til visuel inspiration (typografi, farvehierarki, kort- og tabelopbygning). PDF-eksemplerne i `docs/ui-reference/` kunne ikke rasteriseres lokalt (ingen poppler eller LibreOffice), så kun skærmbillederne er brugt.
- **Dockerfile:** kræver yderligere `libatomic1` til Playwrights Node-driver i `python:3.12-slim`.
- **Test af tom-matrix (409):** simuleres ved at stubbe `DashboardRepository.effective_matrix_version_id`, fordi alle tenants oprettes med en publiceret matrix.
