# CR-2026-12-13-fase9-excel-import

Status: **Registreret** (F9-01–F9-04 afgjort af produktejer 2026-12-13; øvrige er fortolkninger) · Fase: 9 · Dato: 2026-12-13 · Plan: `docs/change-requests/plan-Fase 9.md`.

Kontraktændringer: **nej**.
- 01, 02, 02b, 03, 04, 05, 06 og 07 er uændrede, og `scripts/contract-lock.sha256` er uændret.
- Der er ingen ny Alembic-migration. `import_batches`, `import_staging_rows`, `import_issues` og `import_catalog_resolutions` findes allerede (head `0006`).

Fase 9 implementerer de fire operationer under Imports i 04: `downloadImportTemplate`, `previewRiskImport`, `getImportPreview` og `confirmRiskImport`. Preview og bekræftelse kører synkront i HTTP-requesten (SYNC-001–SYNC-005). Bekræftelsen er én databasetransaktion (IMP-008): lokale katalogposter, risici, vurderinger, statusskift, handlinger, audit og batchstatus committes samlet eller slet ikke.

Frontend: UX-014 som firetrinsguide på `/u/:unitId/imports/new` og `/u/:unitId/imports/:batchId`. Navigationspunktet hedder »Import«, og registeret har sekundærhandlingen »Importér Excel« (05 §7.5).

Nye afhængigheder: `openpyxl` (læsning med `read_only`, `data_only=False`; formler evalueres aldrig), `python-multipart` (multipart-upload i FastAPI), `defusedxml` (openpyxl bruger den automatisk mod XML-angreb) og `types-openpyxl` (dev).

## Fund afgjort af produktejer 2026-12-13

| ID | Hul | Beslutning |
|---|---|---|
| `F9-01` | Vurderinger kræver `rationale` (02), men skabelonen har ingen begrundelseskolonne, og 05 UX-014 forbyder »automatisk udfyldning«. | **»Standardtekst«:** importerede vurderinger får begrundelsen »Importeret fra Excel / Imported from Excel«. Godkendt afvigelse fra 05 UX-014 for netop dette felt. |
| `F9-02` | Hvilke statusser må importeres? | Open, Mitigating og Accepted. Tom = Open. `Closed` og ukendte værdier giver blokerende `ERROR`. |
| `F9-03` | Ansvarlig for risici og handlinger, når filen ikke kan pege på brugere. | **»Den, der importerer, bliver ansvarlig«** for alle risici og handlinger. En ansvarlig-kolonne i filen ignoreres (`WARNING RESPONSIBLE_IGNORED`). |
| `F9-04` | Target kræver handlinger (02), men filen har ingen eksplicit kobling. | Target kobles til alle risikoens importerede, ikke-aflyste handlinger. Er der ingen, giver det blokerende `ERROR TARGET_WITHOUT_ACTIONS`. |

## Fortolkninger registreret uden kontraktændring

- **F9-03a** Importøren er ikke aktivt medlem af enheden (fx virksomhedsadministrator): risici oprettes uden ejer, jf. `validate_risk_write` og F7-05. Handlinger kræver et medlem som ansvarlig, så filer med handlinger giver blokerende `ERROR IMPORTER_NOT_UNIT_MEMBER`.
- **F9-05** Skabelon:
  - Ark `Risks` og `Mitigating Actions` samt et vejledningsark. Separate P- og I-kolonner.
  - Overskrifterne følger `language`; parseren accepterer både dansk og engelsk. Intet versionsmærke.
- **F9-06** Grænser (konfigurerbare i `Settings`):
  - Filstørrelse: 5 MB → 413.
  - Ikke-XLSX, forkert MIME-type, manglende ZIP-signatur og makroer → 415.
  - Mere end 50 MB udpakket, kompressionsforhold over 100 eller over 1.000 ZIP-poster → 422 `VALIDATION_FAILED` (`path=file`).
  - Over 1.000 risici eller 5.000 handlinger, samt formler → `ERROR`.
- **F9-07** Udløb: 24 timer (DB-standard). Confirm efter udløb → 409.
- **F9-08** Dublet: et tidligere `completed` batch for samme enhed med samme SHA-256. Confirm uden `acceptDuplicate` → 409; med accept oprettes alle som nye (IMP-013).
- **F9-09** Kladde, når objective, kategori, cause, consequence, Inherent eller Residual mangler (IMP-004). Status ignoreres med `WARNING`, og vurderinger gemmes ikke for kladder.
- **F9-10** Katalogmatching:
  - Matching sker på aktive tenantposter og enhedens aktive lokale poster. Store/små bogstaver og mellemrum ignoreres.
  - Ukendte og tvetydige værdier kræver en resolution ved confirm. Tvetydige kræver `MAP_EXISTING`, ellers 422.
  - `CREATE_LOCAL` opretter en lokal post for enheden; tenantkataloget ændres ikke (IMP-016).
- **F9-11** Handlinger er `COMMON` og ejes af den ansvarlige enhed. Importreferencen skal findes i `Risks`.
- **F9-12** Audit:
  - Batchen auditeres som `import_batch.previewed` og `import_batch.completed`, kun med metadata og uden filindhold.
  - Hvert objekt får de eksisterende auditkoder `risk.created`, `risk_assessment.saved`, `risk.activated`, `risk.status_changed`, `mitigating_action.created` og `risk_objective/risk_category.created`.
- **F9-13** Dubletvisningen viser ikke tidligere importdato, fordi 04 ikke leverer den (05: »hvis API'et leverer det«).

## Kilder, der ikke findes

Opgaveteksten henviste til `docs/07-import-export-spec.md` og til importskærmbilleder i `docs/ui-reference/`. Ingen af delene findes. Skabelonkolonner, valideringsregler og importadfærd bygger alene på 01–05 og beslutningerne ovenfor. UI'et genbruger appens eksisterende kort-, tabel- og notice-mønstre samt designtokens.

## Rollback

- Kode: `git revert` af Fase 9-commit'et på `phase-9-excel-import`.
- Database: ingen migration at rulle tilbage. Importtabellerne fandtes i forvejen.
- Afhængigheder: `uv remove openpyxl python-multipart defusedxml` og `uv remove --dev types-openpyxl`, hvis revert ikke bruges.
