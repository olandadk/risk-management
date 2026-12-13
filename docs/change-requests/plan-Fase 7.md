# Implementeringsplan – Fase 7: Tværgående risici, handlinger, opfølgning og dokumentlinks

**Dato:** 2026-12-13 · **Gren:** `phase-7-crossunit-actions-followup` · **Grundlag:** 06 §6 Fase 7, §7.2, §9; 01 §5.3, §8, §9, §11–§13; 02 (`risk_unit_links`, `risk_ownership_history`, `mitigating_actions`, `action_unit_links`, `mitigating_action_history`, `assessment_target_actions`, `follow_up_entries`, `document_links`); 03; 04; 05 §3, §7.6, §7.8–§7.12.

Kontraktændringer: **04 og 05** efter produktejergodkendelse af F7-09/F7-11 (2026-12-13); oprindeligt planlagt uden ændring af 01–06, ingen ny migration (alle tabeller, triggere og grants findes i baseline `0001`). Fortolkninger registreres som F7-01–F7-17 i `CR-2026-12-13-fase7-crossunit.md` og i `contract-register.md` §2g.

## 1. Sporbarhed

| Område | Med i Fase 7 | Ikke med (fase) |
|---|---|---|
| Krav (`01`) | `LNK-001`–`LNK-005`, `LNK-009`–`LNK-011`, `LNK-006`/`LNK-007` (kun register: linked risici tælles ikke i egne lister), `IAM-008`, `IAM-009`, `RSK-027` (ejerskifte), `ACT-001`–`ACT-006`, `ACT-008`, `ACT-007` (kun markering i handlingslisten), `ASM-008`, `ASM-010`, 01 §9.1 (Target henviser til handlinger), `FOL-010`, `FOL-011`, 01 §12.2, 01 §12.3 (audit), `DOC-001`–`DOC-005` | `LNK-008`/`LNK-012` (rapport, Fase 10), dashboards `ACT-007`/`FOL-003` (Fase 8), auditvisning (Fase 8) |
| UX (`05`) | `UX-006`, `UX-008` (badge ejet/tilknyttet, »Tilknyttede enheder«, »Overfør ejerskab«), `UX-009` (tilknyttet kontekst + Target-handlingsvælger, ophæver F6-18), `UX-010`, `UX-011`, `UX-012`, `UX-013` (opfølgningslog som visning i Historik), §3.2, §6.2–§6.5 | `UX-013` auditspor (Fase 8) |
| API (`04`) – 15 operationer | `listLinkedRisks`, `transferRiskOwnership`, `listRiskUnitLinks`, `createRiskUnitLink`, `deleteRiskUnitLink`, `listMitigatingActions`, `createMitigatingAction`, `updateMitigatingAction`, `listFollowUpEntries`, `createFollowUpEntry`, `listDocumentLinks`, `createDocumentLink`, `deleteDocumentLink`, `getLinkedUnitAssessment`, `saveLinkedUnitAssessment` | Dashboard, import, rapport, audit, onboarding, anonymisering |

## 2. Tabeller, constraints og triggere (uændret baseline)

- `risk_unit_links` (PK `(tenant_id, risk_id, unit_id)`, `uq_risk_link_id`, trigger `validate_risk_unit_link`: ejeren må ikke være tilknyttet).
- `risks.owner_unit_id` + `record_risk_history()` → `risk_ownership_history` (RSK-027: UUID/Risk ID/historik bevares). `validate_risk_write` kræver, at `owner_user_id` er medlem af (ny) ejerenhed, og at Objective/kategori er aktive.
- `mitigating_actions` (`ck_action_scope_unit`, `ck_action_completion`, `validate_action_scope`), `action_unit_links` (`validate_action_unit_link`), `mitigating_action_history` (trigger `record_action_history`, immutable – ACT-005).
- `assessment_target_actions` (`validate_assessment_target_action`; samme risiko).
- `follow_up_entries` (append-only trigger), `document_links` (`url ~* '^https://'`).
- Grants (02b): `risk_app` har SELECT/INSERT/UPDATE/DELETE; RLS FORCE på alle tabeller.

## 3. Filer

**Backend (nye):** `app/domain/actions.py`, `app/domain/document_links.py`, `app/application/risk_links.py` (links, linked list, transfer), `app/application/actions.py`, `app/application/follow_up.py` (opfølgning + dokumentlinks), `app/infrastructure/db/repositories/actions.py`, `app/infrastructure/db/repositories/records.py`, `app/api/v1/risk_links.py`, `app/api/v1/actions.py`, `app/api/v1/follow_up.py`.
**Backend (ændrede):** `domain/policy.py` (F7-01), `application/audit.py` (F7-14), `application/assessments.py` (+ tilknyttet vurdering), `application/risks.py` (fælles helpers), `repositories/risks.py` (`list_linked`, links, ejerskifte), `api/v1/assessments.py`, `api/v1/schemas.py`, `api/v1/router.py`, `api/dependencies.py`.
**Tests:** `tests/unit/test_phase7_rules.py`, `tests/integration/test_phase7_api.py`, `tests/contract/test_openapi_contract.py` (Fase 7-operationer + 401-tabel).
**Frontend (nye):** `features/actions/{api.ts,ActionsSection.tsx,ActionDialog.tsx,actions.test.tsx}`, `features/followup/{api.ts,FollowUpSection.tsx,DocumentsSection.tsx,followup.test.tsx}`, `features/risks/{LinkedUnitsPanel.tsx,TransferDialog.tsx,LinkedRisksTable.tsx}`.
**Frontend (ændrede):** `RiskDetailPage.tsx` (faner, tilknyttet kontekst), `RiskRegisterPage.tsx` (fanen Tilknyttede risici), `AssessmentSection.tsx` (tilknyttet vurdering + Target-handlingsvælger), `assessments/api.ts`, `risks/api.ts`, `contexts/session.ts` (query keys), i18n da/en, `global.css`, test-fixtures.
**Dokumentation:** denne plan, `CR-2026-12-13-fase7-crossunit.md`, `contract-register.md` §2g.

## 4. Transaktions- og autorisationsgrænser

Hver operation kører i én tenanttransaktion (`SET LOCAL app.tenant_id`, FORCE RLS). Rækkefølge: læseadgang (404) → policy (403) → idempotens (POST) → lås/If-Match (412) → regler (409/422) → skrivning → audit i samme transaktion.

| Operation | Læs (ellers 404) | Skriv (ellers 403) |
|---|---|---|
| Alle GET | Risikoen er læsbar (F6-01: synlig ejer- eller tilknyttet enhed) | – |
| `listLinkedRisks` | Enheden er synlig (F4-05) | – |
| `create/deleteRiskUnitLink`, `transferRiskOwnership`, fælles handlinger, `createFollowUpEntry`, `create/deleteDocumentLink` | Læsbar risiko | TENANT_ADMIN eller aktivt medlem af **ejerenheden** (LNK-003, IAM-008, 05 §3.2) |
| Lokale handlinger | Læsbar risiko; lokal enhed er ejer/tilknyttet og synlig | TENANT_ADMIN eller aktivt medlem af **den lokale enhed** (LNK-005, 05 §3.3) |
| `get/saveLinkedUnitAssessment` | Enheden er **tilknyttet** risikoen og synlig | TENANT_ADMIN eller aktivt medlem af den tilknyttede enhed (LNK-004, F6-02) |

## 5. Fortolkninger (F7-01–F7-17)

Se `CR-2026-12-13-fase7-crossunit.md` for fuld tekst. Kort:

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

## 6. Planlagte tests

- **Unit:** URL-validering (gyldige/ugyldige), handlings-scopevalidering, completed_at-regel, policy-funktioner for ejer/lokal/tilknyttet.
- **Integration (PostgreSQL 16, RLS):**
  - links: CRUD, dublet, ejer som mål, usynlig enhed, slettet risiko og audit;
  - `listLinkedRisks`: tæller kun hos ejeren, filtrering og cursor;
  - ejerskifte: historik, Risk ID og UUID bevares, lokalt katalog afvises, link fjernes, ansvarlig nulstilles, If-Match og idempotens;
  - handlinger: fælles/lokal, tilknyttet må ikke oprette fælles (403), lokal handling for anden enhed (403), historik pr. ændring, completed rører ikke vurderinger (ACT-006/ASM-008), If-Match 412;
  - opfølgning: append-only og ingen statusændring (FOL-010);
  - dokumentlinks: https-krav, sletning med audit;
  - tilknyttet vurdering: `NOT_ASSESSED` → `ASSESSED`, ejerens vurdering kopieres ikke, tilknyttet bruger kan ikke ændre fælles data (403), læse-/skriveforskel;
  - Target med handling gemmes;
  - cross-tenant: fremmed tenant og fremmede UUID'er → 404.
- **Kontrakt:** Fase 7-operationer er implementeret med korrekt path/metode/operationId; 401-tabel; svar valideres mod 04-schemaer i integrationstestene.
- **Frontend (Vitest):**
  - tilknyttet-fanen viser »Ikke vurderet«;
  - handlingsliste med overskredet deadline (ikke for Completed/Cancelled);
  - info ved Completed;
  - opfølgningsformular;
  - dokumentlink med `rel="noopener noreferrer"` og https-validering;
  - Target-vælger aktiverer »Gem vurdering«;
  - kontroller til fælles data skjult i tilknyttet kontekst.

## 7. Konflikter

Ingen blokerende. F7-09 og F7-11 blev rapporteret som ikke-blokerende TODO-CONTRACT og er godkendt og lukket af produktejer 2026-12-13 (04 og 05 rettet, hashes opdateret).

## 9. Verifikation (2026-12-13)

| Kontrol | Resultat |
|---|---|
| Gate A (`scripts/verify-contracts.sh`): hashes, operationId, `$ref`, path-parametre, register | OK. Efter godkendelsen af F7-09/F7-11 er 04 og 05 ændret med nye hashes i 06 §2.1 og lockfil; 01, 02, 02b, 03 og 07 er uændrede |
| `npx @redocly/cli lint docs/04-api-spec.yaml` | Gyldig, 25 advarsler (uændret baseline) |
| `alembic upgrade head` på tom database | OK (0001 → 0006). Ingen ny migration. Databasen blev slettet bagefter |
| `ruff check backend`, `black --check backend`, `mypy backend/app` | OK (97 filer) |
| `pytest backend/tests` (PostgreSQL 16, FORCE RLS) | 685 bestået (Fase 6: 597), inkl. 409-kontrakttest for F7-09 |
| `npm run lint`, `npm run test`, `npm run build`, `npm run api:check` | OK. 137 tests (Fase 6: 119). Den genererede klient er regenereret og matcher 04 |

**Rollback:** `git reset --hard 1527fcb` på `main` (lokal, intet pushet), eller `git revert` af de to Fase 7-commits. Der er ingen migration eller dataændring at rulle tilbage.
