# CR-2026-12-13-fase7-crossunit

Status: **Godkendt** af produktejer 2026-12-13 · Fase: 7 · Dato: 2026-12-13 · Plan: `docs/change-requests/plan-Fase 7.md`.

Kontraktændringer: **ja** (04 og 05, godkendt af produktejer 2026-12-13; se F7-09 og F7-11). 01, 02, 02b og 03 er uændrede; 06 er kun opdateret i §2.1 (hashes og provenans), og lockfilen `scripts/contract-lock.sha256` er opdateret. Der er ingen ny Alembic-migration, fordi alle tabeller, triggere og grants til Fase 7 findes i baseline `0001`.

- **F7-09:** `'409': $ref: '#/components/responses/Conflict'` er tilføjet på `createFollowUpEntry`, `createDocumentLink` og `saveLinkedUnitAssessment` i 04. Den genererede frontendklient er regenereret.
- **F7-11:** Kolonnen »Næste lokale revurdering« er fjernet fra UX-006 i 05, da MVP-datamodellen ikke har en lokal revurderingsdato pr. tilknyttet enhed.

Fase 7 implementerer de 15 operationer under tværgående risici, handlinger, opfølgning og dokumentlinks i 04:
`listLinkedRisks`, `transferRiskOwnership`, `listRiskUnitLinks`, `createRiskUnitLink`, `deleteRiskUnitLink`, `listMitigatingActions`, `createMitigatingAction`, `updateMitigatingAction`, `listFollowUpEntries`, `createFollowUpEntry`, `listDocumentLinks`, `createDocumentLink`, `deleteDocumentLink`, `getLinkedUnitAssessment` og `saveLinkedUnitAssessment`.

## Fund, der krævede beslutning (godkendt og lukket 2026-12-13)

| ID | Hul | Beslutning |
|---|---|---|
| `F7-09` | `createFollowUpEntry`, `createDocumentLink` og `saveLinkedUnitAssessment` deklarerer ikke 409. Genbrug af `Idempotency-Key` med en anden body giver alligevel 409 (F4-08). `saveLinkedUnitAssessment` uden gældende matrix giver 409 (F6-13). | Implementeret som 409 (`application/problem+json`). **Godkendt:** `409` tilføjet til de tre operationer i 04. LØST. |
| `F7-11` | UX-006 nævner kolonnen »Næste lokale revurdering« for tilknyttede risici. 02/04 har kun `risks.next_review_date` (fælles), ingen lokal revurderingsdato. | Kolonnen er udeladt, og intet felt er opfundet. **Godkendt:** kolonnen fjernet fra UX-006 i 05. LØST. |

## Fortolkninger registreret uden kontraktændring

- **F7-01** Adgangsmatrix som §4.
- **F7-02** `createRiskUnitLink`: målenheden skal være aktiv, synlig for kalderen og ≠ ejer, ellers 422 `body.unitId`. Dublet → 409. Slettet risiko → 409.
- **F7-03** `deleteRiskUnitLink`: fjerner linket. Vurderinger og lokale handlinger bevares (historik). Fælles handlingers relevans for enheden (`action_unit_links`) fjernes, fordi 02 kun tillader relevans for ejer/tilknyttede. Ukendt link → 404, slettet risiko → 409.
- **F7-04** Ejerskifte (RSK-027): ny ejer aktiv, synlig, ≠ nuværende og med korrekt `newOwnerUnitType`, ellers 422. Objective/kategori skal være aktive og på tenantniveau eller lokale for den nye ejer, ellers 422.
  - Var den nye ejer tilknyttet, fjernes linket i samme transaktion (02: ejer ≠ tilknyttet).
  - Risikoansvarlig bevares kun, hvis personen er aktivt medlem af den nye ejer; ellers nulstilles feltet (02 `validate_risk_write`).
  - `reason` gemmes i auditposten. Slettet risiko → 409.
- **F7-05** Handlinger (ACT-001–ACT-006, ACT-008):
  - `COMMON` må ikke have `localUnit*`. `LOCAL` kræver `localUnitType`/`localUnitId` (ejer eller tilknyttet) og må ikke have `relevantUnitIds`. Ellers 422.
  - `relevantUnitIds` skal være ejer eller tilknyttede enheder (422).
  - Ansvarlig er aktivt medlem af ejerenheden eller en tilknyttet enhed (fælles) hhv. af den lokale enhed (lokal); ellers 422.
  - `COMPLETED` sætter `completed_at`, og anden status rydder det.
  - PATCH: scope kan ikke ændres. `relevantUnitIds` erstatter sættet og er kun tilladt for fælles handlinger.
  - Listen indeholder alle risikoens handlinger, sorteret efter deadline, oprettelse og id. Slettet risiko → 409.
  - Vurderinger røres aldrig (ACT-006).
- **F7-06** Opfølgning: kun ejerenheden skriver. Listen er omvendt kronologisk. Slettet risiko → 404, fordi `createFollowUpEntry` ikke deklarerer 409 (samme mønster som F6-05).
- **F7-07** Dokumentlinks: kun ejerenheden skriver.
  - URL: absolut `https`, værtsnavn påkrævet, ingen brugerinfo, ingen whitespace eller kontroltegn, højst 2048 tegn. Ellers 422.
  - Fjernelse er fysisk sletning med audit (DOC-005). Dokumentlinks er ikke historik i 06 §7.3's forstand.
  - Slettet risiko → 404 (ingen 409 deklareret). Backend henter aldrig URL'en.
- **F7-08** Tilknyttet vurdering:
  - Path-enheden skal være tilknyttet, ellers 404; ejerenheden bruger `saveRiskAssessment`.
  - Body-felterne `assessmentUnitType`/`assessmentUnitId` skal matche path, ellers 422.
  - Øvrige regler som F6-13. `NOT_ASSESSED` returneres, indtil enheden selv har gemt (LNK-010). Ejerens vurdering kopieres aldrig.
- **F7-09** **LØST (godkendt 2026-12-13):** `createFollowUpEntry`, `createDocumentLink` og `saveLinkedUnitAssessment` kan give 409 (genbrugt `Idempotency-Key` med anden body, F4-08; manglende matrix ved tilknyttet vurdering, F6-13). `409` er tilføjet til de tre operationer i 04.
- **F7-10** `listLinkedRisks`: ikke-slettede risici, hvor enheden er tilknyttet (inkl. kladder og lukkede). Søgning og sortering som F6-08. `residual` og øvrige vurderingsfelter er ejerens (F6-09).
- **F7-11** **LØST (godkendt 2026-12-13):** Kolonnen »Næste lokale revurdering« er fjernet fra UX-006 i 05, da 02/04 kun har `risks.next_review_date` (fælles). Kolonnen »Lokal vurdering« hentes via `getLinkedUnitAssessment` pr. række.
- **F7-12** Target-handlingsvælger (ophæver F6-18): »Gem vurdering« med Target kræver mindst én valgt handling. Vælgeren viser fælles handlinger og vurderingsenhedens lokale handlinger, undtagen `CANCELLED`. Serveren validerer fortsat F6-13.
- **F7-13** UX-008 »Tilknyttede enheder« vises som et panel, der kalder `createRiskUnitLink`/`deleteRiskUnitLink` (ikke `updateRisk`). Valgmuligheder er de enheder, kalderen kan se.
- **F7-14** Auditkoder:
  - `risk_unit_link.created` og `.deleted`;
  - `risk.ownership_transferred`;
  - `mitigating_action.created` og `.updated`;
  - `follow_up_entry.created` (uden fritekst);
  - `document_link.created` og `.deleted`.
- **F7-15** Opfølgningsloggen vises også i Historik (UX-013 visning 2) som read-only. Auditspor kommer i Fase 8.
- **F7-16** Ejer- eller tilknyttet kontekst bestemmes af den valgte enhed i URL'en. Kontroller til fælles data skjules i tilknyttet kontekst (UX-006), og API'et håndhæver det.
- **F7-17** Ejerskifte af en aktiv (ikke-kladde) risiko kræver, at den nye ejer allerede har gemt sin egen vurdering med Inherent og Residual, typisk som tilknyttet enhed. Ellers 422 `body.newOwnerUnitId`. Kilde: 02's deferred trigger `validate_risk_activation_assessment` kræver en ejer-vurdering for ikke-kladder. Uden forhåndstjek ville databasen give en generisk 409. Ejerens vurdering kopieres ikke (LNK-010). UI'et forklarer kravet i overførselsdialogen.

## Verifikation

Se §7.4-rapporten i plan og commit. Backend-integrationstests mod PostgreSQL 16 med FORCE RLS: `backend/tests/integration/test_phase7_api.py`. Unit: `backend/tests/unit/test_phase7_rules.py`. Kontrakt: `backend/tests/contract/test_openapi_contract.py` (`PHASE7_OPERATIONS`). Frontend: `frontend/src/features/actions/phase7.test.tsx` samt opdaterede Fase 6-tests.
