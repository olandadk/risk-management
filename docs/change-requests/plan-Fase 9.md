# Plan – Fase 9: Excel-import

Status: **Implementeret** – F9-01 til F9-04 afgjort af produktejer 2026-12-13 · Dato: 2026-12-13 · Gren: `phase-9-excel-import` (fra `main` `259a058`).

Kilder: 01 §17 (IMP-001–IMP-017), SYNC-001–SYNC-005, CR-2026-12-03; 02 (`import_batches`, `import_staging_rows`, `import_issues`, `import_catalog_resolutions`, enums `import_*`); 03 »Synchronous import« og sikkerhed; 04 tag Imports; 05 UX-014, flow 8.7, §3.3, §13.4, UX-A28–UX-A31; 06 §6 Fase 9 og §9.

**Note om kilder:** Opgaveteksten henviser til `docs/07-import-export-spec.md`, men den fil findes ikke; `docs/07` er `07-consistency-review.md`. `docs/ui-reference/` har ingen skærmbilleder af import eller upload. Skabelonkolonner og valideringsregler udledes derfor alene af 01–05 og registreres som fortolkninger (F9-05 ff.).

## 1. Sporbarhed

| Krav | Leveres af |
|---|---|
| 01 §17.1 skabelon (`Risks`, `Mitigating Actions`) | `downloadImportTemplate` (lokaliseret, `language`) |
| IMP-001 ansvarlig enhed | path `unitType`/`unitId` på `previewRiskImport` |
| IMP-002/003 validering, blokerende fejl | parser og validator → `ImportIssue` (`ERROR`), `canConfirm=false` |
| IMP-004 kladde ved manglende aktiveringsdata | `ImportPreviewRow.willBeDraft`, `draftCount` |
| IMP-005 forhåndsvisning | `ImportPreview` |
| IMP-006/008 eksplicit, atomisk bekræftelse | `confirmRiskImport` i én transaktion |
| IMP-007 Risk ID | DB-trigger `assign_risk_business_id()` |
| IMP-010/011/012 registrering, hash og dubletadvarsel | `import_batches` (`content_sha256`), `isDuplicate`, `acceptDuplicate` |
| IMP-013 ingen fletning | confirm opretter altid nye risici og handlinger |
| IMP-014/015/017 katalogmatching | normaliseret navn (`lower(btrim())`, som `import_catalog_resolutions.normalized_value`); `unknownObjectives`/`unknownCategories`; `CatalogResolution` |
| IMP-016 lokale katalogposter under import | `CREATE_LOCAL` for alle med importret; tenantkatalog ændres aldrig |
| SYNC-001–004, `expires_at` | synkron preview/confirm, grænser, udløb → 409 |
| 05 UX-014, flow 8.7, UX-A28–A31 | `/u/:unitId/imports/new` og `/u/:unitId/imports/:batchId` |
| 06 Gate E upload | MIME-, størrelses-, makro-, formel- og ZIP-bombekontrol |

OperationIds: `downloadImportTemplate`, `previewRiskImport`, `getImportPreview`, `confirmRiskImport`.

## 2. Tabeller og migration

Tabeller: `import_batches`, `import_staging_rows`, `import_issues` og `import_catalog_resolutions`. Der skrives også til `risks`, `risk_assessments`, `risk_assessment_values`, `assessment_target_actions`, `mitigating_actions`, `risk_objectives`/`risk_categories` (kun lokale), `audit_events` og `idempotency_keys`.

**Ingen ny migration.** Alt findes i baseline `0001`, og ORM-modellerne tjekkes mod 02.

## 3. Filer

- **Backend:**
  - `domain/imports.py`: kolonnedefinitioner, normalisering og valideringsregler.
  - `infrastructure/excel/`: sikker indlæsning (ZIP-, makro- og formelkontrol), parser (`openpyxl`, read-only) og skabelongenerator.
  - `infrastructure/db/repositories/imports.py`.
  - `application/imports.py`: preview, get og confirm.
  - `api/v1/imports.py`.
  - Ændringer i `schemas.py`, `policy.py`, `dependencies.py`, `main.py`, `router.py` og `core/config.py` (grænser).
  - Afhængigheder: `openpyxl` og `python-multipart` (`pyproject.toml`, `uv.lock`).
- **Frontend:**
  - `features/imports/`: api, `ImportWizardPage` (fire trin med `ImportStepper`) og `ImportResultPage`.
  - Navigation »Import«, routes, i18n (da/en) og CSS.
- **Tests:**
  - Backend: unit (parser/validator/sikkerhed), integration (`test_phase9_api.py`) og kontrakt.
  - Frontend: Vitest.

## 4. Transaktions- og autorisationsgrænser

- **Preview:**
  - Én tenant-transaktion: batch med status `validated`, staging-rækker, issues og audit `import_batch.previewed`.
  - Ingen forretningsdata oprettes.
  - Filen gemmes ikke; kun hash og normaliserede rækker.
- **Confirm:**
  - Én tenant-transaktion: lås batchen (`FOR UPDATE`), tjek udløb, status og dublet, og opløs kataloger.
  - Opret lokale katalogposter, risici, vurderinger, handlinger og target-koblinger, aktivér risici og sæt status.
  - Sæt batchen til `completed` og skriv audit.
  - Ved enhver fejl rulles alt tilbage.
- **Adgang:**
  - Enheden skal være synlig (ellers 404).
  - Kalderen skal have ret til at oprette risici i enheden (TENANT_ADMIN, UNIT_ADMIN og USER på enheden).
  - Batch fra anden tenant eller utilgængelig enhed → 404.
  - `CREATE_LOCAL` er tilladt for alle med importret (IMP-016, 05 §3.3); tenantkatalog ændres aldrig.
- **Idempotency:** `Idempotency-Key` på preview (hash af filindhold og enhed) og confirm (hash af body og batch) via den eksisterende `run_idempotent`.

## 5. Fund afgjort af produktejer 2026-12-13

| ID | Hul | Afgørelse |
|---|---|---|
| `F9-01` | 02/04 kræver `rationale` pr. vurdering; 01 §17.1 har ingen begrundelseskolonner; 05 forbyder automatisk udfyldning. | **Standardtekst:** Systemet sætter begrundelsen til »Importeret fra Excel / Imported from Excel« for hver importeret vurdering. Godkendt afvigelse fra 05 UX-014 trin 3 for netop dette felt. |
| `F9-02` | `CLOSED` kræver `closure_reason`, som skabelonen ikke har. | **OPEN, MITIGATING og ACCEPTED** kan importeres; tom = OPEN. `CLOSED` og ukendte værdier giver blokerende `ERROR`. |
| `F9-03` | Identifikation af ansvarlig i Excel. | **Den, der importerer, bliver ansvarlig** for alle importerede risici og handlinger. Skabelonen har ingen ansvarlig-kolonne (godkendt afvigelse fra 01 §17.1). En ansvarlig-kolonne i filen ignoreres med `WARNING`. |
| `F9-03a` | Konsekvens af F9-03: 02 `validate_risk_write` kræver, at risikoejeren er medlem af ejerenheden; handlinger kræver en ansvarlig, der er medlem (F7-05). | Fortolkning: Er den, der importerer, ikke aktivt medlem af enheden (fx en virksomhedsadministrator uden medlemskab), oprettes risici uden ansvarlig (`WARNING`), og handlinger giver blokerende `ERROR`. |
| `F9-04` | Target kræver ≥1 tilknyttet handling. | **Target kobles til alle risikoens importerede, ikke-aflyste handlinger.** Findes ingen, giver Target blokerende `ERROR`. |

## 6. Fortolkninger (uden kontraktændring)

- **F9-05 Skabelon:**
  - Arkene `Risks` og `Mitigating Actions` med én kolonne pr. felt i 01 §17.1.
  - Vurderinger i separate P- og I-kolonner (1–5) pr. type.
  - Kolonneoverskrifter lokaliseres efter `language`; parseren accepterer både danske og engelske overskrifter.
  - Arknavne er altid engelske, jf. 01.
  - Skabelonen har et instruktionsark (»Vejledning«/»Instructions«). *Afvigelse fra planen:* intet skjult versionsmærke – parseren genkender kolonner på overskrift, så et mærke ville ikke blive brugt (se §11).
- **F9-06 Grænser (konfigurerbare):**
  - Højst 5 MB fil, 1.000 risici og 5.000 handlinger, ellers 413/422.
  - Udpakket højst 50 MB med kompressionsforhold ≤ 100 (og højst 1.000 ZIP-poster), ellers 422 `VALIDATION_FAILED` med `errors[].path = "file"`. *Afvigelse fra planen:* `ZIP_BOMB` findes ikke i 04's fejlkoder og er ikke opfundet (se §11).
  - Makroer (`vbaProject.bin`, `.xlsm`) → 415.
  - Formler i celler → `ERROR` pr. celle; formler udføres aldrig.
  - Ikke-XLSX (MIME og ZIP-signatur) → 415.
- **F9-07 Udløb:** `expires_at` = DB-standarden (24 timer). Confirm efter udløb → 409, og batchen markeres ikke completed.
- **F9-08 Dublet:**
  - `isDuplicate`, når et tidligere `completed` batch for samme enhed har samme `content_sha256`.
  - Confirm med `isDuplicate=true` og `acceptDuplicate=false` → 409.
- **F9-09 Kladde vs. aktiv (IMP-004):** Rækken bliver kladde, hvis ét af følgende mangler: objective, kategori, cause, consequence, Inherent eller Residual. Hvis status er angivet, gives en `WARNING`.
- **F9-10 Katalogmatching:**
  - Gyldige kataloger er aktive tenantposter plus enhedens aktive lokale poster.
  - 0 match = ukendt, og confirm kræver en `CREATE_LOCAL`- eller `MAP_EXISTING`-resolution.
  - Flere match (fx tenant og lokal med samme navn) = tvetydig værdi: `WARNING` `AMBIGUOUS_CATALOG_VALUE` i preview; confirm kræver `MAP_EXISTING` og afviser `CREATE_LOCAL` med 422. *Afvigelse fra planen:* `WARNING` i stedet for `ERROR`, fordi en `ERROR` gør `canConfirm=false`, så værdien aldrig kunne løses (se §11).
- **F9-11 Handlinger:**
  - Scope `COMMON`, ejet af den ansvarlige enhed.
  - Importreferencen skal matche en risiko i samme fil, ellers `ERROR`.
- **F9-12 Audit:** `import_batch.previewed`, `import_batch.completed`, plus de eksisterende `risk.*`-, `risk_assessment.saved`- og `mitigating_action.created`-poster pr. oprettet objekt.
- **F9-13 UI:** Dubletvisningen viser ikke tidligere importdato og resultat, fordi 04 ikke leverer dem (05: »hvis API'et leverer det«).

## 7. Planlagte tests

- **Unit:**
  - normalisering;
  - kolonne- og overskriftsgenkendelse (da/en);
  - typevalidering (P/I 1–5, datoer, statusser);
  - kladderegel;
  - sikker indlæsning: makro, formel, ZIP-bombe, ikke-XLSX og for stor fil.
- **Integration:**
  - preview → confirm opretter risici, handlinger, kladder og lokale kataloger;
  - atomisk rollback (forceret fejl midt i confirm efterlader 0 rækker);
  - dublet (409 uden accept, 200 med);
  - udløb (409);
  - tvetydig match;
  - CREATE_LOCAL ændrer ikke tenantkataloget;
  - roller (outsider 404, cross-tenant 404);
  - idempotency;
  - svar valideret mod 04.
- **Kontrakt:** `PHASE9_OPERATIONS` og 401.
- **Frontend:**
  - trin 1–4;
  - filtypeafvisning;
  - fejl- og advarselsgrupper;
  - resolution af ukendte værdier;
  - dubletvalg;
  - resultat og fejltilstand (»ingen data oprettet«).

## 8. Kvalitetsporte

Gate A–E jf. 06 §9, særligt Gate E (upload) og Gate B (ingen ny migration).

## 9. Blokeringer

Ingen. F9-01 til F9-04 er afgjort af produktejer 2026-12-13.

## 10. Verifikation (2026-12-13)

| Kontrol | Kommando | Resultat |
|---|---|---|
| Gate A – OpenAPI | `npx @redocly/cli lint docs/04-api-spec.yaml` via `scripts/verify-contracts.sh` | Gyldig; 25 kendte advarsler (uændret) |
| Gate A – kontraktlås | `scripts/verify-contracts.sh` | OK; 01–07 og `scripts/contract-lock.sha256` uændrede |
| Gate B – migration | `alembic -c backend/alembic.ini upgrade head` på ny, tom database | OK; head `0006` (ingen ny migration) |
| Backend lint/format/typer | `ruff check backend && black --check backend && mypy backend/app` | OK (112 kildefiler) |
| Backend test | `pytest backend/tests` | 786 bestået (40 nye unit, 9 nye integration, kontrakttests udvidet) |
| Frontend lint/test/build | `npm --prefix frontend run lint && … test && … build` | OK; 162 bestået (13 nye) |
| Genereret klient | `npm --prefix frontend run api:check` | Matcher 04 |

## 11. Afvigelser fra planen

- **Intet skjult versionsmærke i skabelonen (F9-05).** Overskrifterne identificerer kolonnerne, og et mærke ville ikke blive valideret. Kan tilføjes uden kontraktændring, hvis produktejeren ønsker det.
- **422 for ZIP-bombe bruger standardkoden `VALIDATION_FAILED` (F9-06).** `ZIP_BOMB` står ikke i 04 og er derfor ikke indført.
- **Tvetydig katalogværdi er `WARNING`, ikke `ERROR` (F9-10).** Blokeringen sker i confirm (422 uden `MAP_EXISTING`), så værdien stadig kan løses i guiden.
- **Klientforhåndstjek af størrelse (05 §10).** Frontenden afviser filer over 5 MB før upload (F9-06's standardgrænse). Serveren er autoritativ og svarer 413 ved en lavere konfigureret grænse.
- **Kilder:** `docs/07-import-export-spec.md` og importskærmbilleder i `docs/ui-reference/` findes ikke. Trinindikator, dropzone og fejltabeller følger appens eksisterende kort-, tabel- og notice-stil og designtokens.
