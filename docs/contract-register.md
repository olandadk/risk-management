# Kontraktregister – Risk Management MVP

**Oprettet:** 2026-12-12 (Fase 0)
**Kilde:** `docs/06-implementation-guide.md` §4, §6 Fase 0, §9 Gate A og §14
**Kontrol:** `scripts/verify-contracts.py` kræver, at CP-01–CP-05 findes med status, ejer, blokering og frist.

Statusværdier i dette register: `LØST`, `ÅBEN`, `FORESLÅET` (løsning beskrevet, ikke godkendt), `TODO-CONTRACT` (hul eller modstrid, som kræver change request).

Opdateret 2026-12-12 ved `CR-2026-12-12-fase0-closure`. Fase 1-punkter lukket 2026-12-12 ved `CR-2026-12-12-fase1-closure`. Fase 3-punkter F3-01–F3-06 lukket ved `CR-2026-12-12-fase3-identity` (inkl. tillæg). Fase 4-punkter registreret ved `CR-2026-12-12-fase4-organization`. Fase 5-punkter F5-01–F5-13 registreret ved `CR-2026-12-12-fase5-catalogs-matrix` (F5-11 allokeret til Fase 11). Fase 6-punkter F6-01–F6-18 registreret ved `CR-2026-12-12-fase6-risks` (F6-10 og F6-11 godkendt og lukket 2026-12-13). Fase 7-punkter F7-01–F7-17 registreret ved `CR-2026-12-13-fase7-crossunit` (F7-09 og F7-11 godkendt og lukket 2026-12-13 med ændring af 04 og 05). Fase 8-punkter F8-01–F8-12 registreret ved `CR-2026-12-13-fase8-dashboard-audit` (F8-06 afgjort af produktejer 2026-12-13; ingen kontraktændring). Fase 9-punkter F9-01–F9-13 registreret ved `CR-2026-12-13-fase9-excel-import` (F9-01–F9-04 afgjort af produktejer 2026-12-13; ingen kontraktændring). Fase 10-punkter F10-01–F10-16 registreret ved `CR-2026-12-13-fase10-reports` (F10-01–F10-03 afgjort af produktejer 2026-12-13; ingen kontraktændring). Fase 11-punkter F11-01–F11-07 registreret ved `CR-2026-12-13-fase11-ux-completion` (F11-01 godkendt og lukket 2026-12-13 med ændring af 04). Fase 12-punkter F12-01–F12-12 registreret ved `CR-2026-12-13-fase12-security-release` (afgjort af produktejer 2026-12-13: F12-01 med ændring af 04, F12-11 med ændring af 02 og migration `0007`; CP-02/F2-03 formelt lukket; F2-01 accepteret residualrisiko; Gate F lukket). F12-13 (ONB-007) registreret 2026-12-14; `CR-2026-12-14-onb007-tenant-provisioning` godkendt af produktejer samme dag (B1–B6) og implementeret i Fase 12b (lukket). Ejer »Produktejer« betyder, at beslutningen ikke kan træffes af kodegeneratoren. Frister markeret »Fastsættes af produktejer« er **ikke** fastsat, og punktet er derfor ikke lukket.

---

## 1. Kendte kontraktpunkter (06 §4)

| ID | Titel | Status | Ejer | Blokerer | Frist | Beslutning / næste skridt |
|---|---|---|---|---|---|---|
| `CP-01` | Program/projekt i én `organizational_units`-tabel | LØST | Produktejer (lukket i baseline) | Intet | Lukket | 03-architecture.md og SQL bruger én tabel med `unit_type`. Ingen `programs`/`projects`-tabeller. Verificeres i Fase 2 (Gate B). |
| `CP-02` | RLS som defense-in-depth, men 01-requirements.md §23.6 (linje 1253) beskriver RLS som »mulig senere forstærkning«, mens SQL v2 har `ENABLE/FORCE ROW LEVEL SECURITY` | LØST | Produktejer (lukket 2026-12-13) | Intet | Lukket 2026-12-13 | Fastsat ved `CR-2026-12-12-fase0-closure`. Kræver stadig PostgreSQL 15+-test af definer/resolver, SECURITY DEFINER, `security_invoker`-views og negative cross-tenant-tests. Fase 12: samlet katalogtest `tests/integration/test_cp02_database_privileges.py` (privilegier, SECURITY DEFINER, `search_path`, append-only, FORCE RLS-policies) bestået; se F12-08. Afventer produktejerens formelle lukning. **Lukket af produktejer 2026-12-13** (F12-08): RLS er obligatorisk defense-in-depth i MVP; 01 §23.6/§26 rettes ved næste kravrevision. |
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
| `F1-01` | Katalog over `Problem.code` | LØST | Produktejer (godkendt 2026-12-12) | Intet | Lukket | Godkendt ved `CR-2026-12-12-fase1-closure`: navneafledte koder fra `components.responses` samt `METHOD_NOT_ALLOWED`, `INTERNAL_ERROR` og `SERVICE_UNAVAILABLE` er officiel konvention. Implementeret i `backend/app/api/problem.py` (`PROBLEM_CODES`). Nye koder kræver ny CR. |
| `F1-02` | `getReadiness` uden response-body; `X-Correlation-ID` ikke refereret | LØST | Produktejer (godkendt 2026-12-12) | Intet | Lukket | Godkendt som implementeret ved `CR-2026-12-12-fase1-closure`: 200 uden body, 503 som `Problem`; `X-Correlation-ID` accepteres, spejles i svaret og bruges som `Problem.traceId`. |
| `F1-03` | Sprog før profilsprog kendes | LØST | Produktejer (godkendt 2026-12-12) | Intet | Lukket | Godkendt som implementeret ved `CR-2026-12-12-fase1-closure`: `da`, med `en` kun ved engelsk browsersprog (`frontend/src/i18n/index.ts`). Fra Fase 3 gælder `MeContext.preferredLanguage`. |
| `F1-04` | Git-rod er ikke projektmappen | LØST | Tech Lead | Intet | Lukket | Git-roden er flyttet til `risk-management-mvp/` (commit `cdccb3b`); `.github/workflows/ci.yml` ligger nu i repository-roden. Registreret ved `CR-2026-12-12-fase1-closure`. |

## 2b. Nye fund fra Fase 2

Registreret 2026-12-12 i `docs/change-requests/plan-2.md`.

| ID | Titel | Status | Ejer | Blokerer | Frist | Beskrivelse og reference |
|---|---|---|---|---|---|---|
| `F2-01` | Triggerfunktioner afhænger af sessionens `search_path` | LØST (accepteret residualrisiko) | Produktejer (accepteret 2026-12-13) | Intet | Lukket 2026-12-13 | De fleste funktioner i `02` (fx `validate_organizational_unit`, `assign_risk_business_id`, `effective_matrix_version_id`) bruger ukvalificerede tabelnavne uden `SET search_path`; kun `bump_row_version` og `resolve_identity_tenants` pinner den. Runtime-forbindelser sætter derfor `search_path=risk_management,public` (`backend/app/infrastructure/database.py`). Pinning i funktionerne kræver CR. Fase 12: runtime-/resolver-rollen har ingen CREATE på `risk_management`, `public` eller databasen (testet). Accept som risiko foreslået ved F12-09. **Accepteret af produktejer 2026-12-13** (F12-09). |
| `F2-02` | Rolle-bootstrap kræver privilegeret migrationsrolle; login-roller ukontraktsatte | ÅBEN (deploy-verifikation) | Produktejer / Tech Lead | Første udrulning til Azure Flexible Server | Ved første Azure-udrulning | `02b` køres som Alembic-revision `0002` og kræver `CREATEROLE` + ret til at tildele `BYPASSRLS` (managed PostgreSQL kan begrænse dette). LOGIN-roller med medlemskab af `risk_app`/`risk_identity_resolver` er deploy-konfiguration; tests opretter midlertidige. Fase 12: verifikationstrin på Azure Flexible Server beskrevet i `docs/operations/runbook.md`; kan ikke bevises lokalt. Produktejer 2026-12-13: forbliver deploy-verifikation i runbook §3.2; blokerer ikke Gate F. |
| `F2-03` | RLS »mulig senere forstærkning« (01 §26) vs. FORCE RLS i SQL | LØST | Produktejer (lukket 2026-12-13) | Intet | Lukket 2026-12-13 | Uændret `CP-02`. Fase 2 har kørt RLS fail-closed/cross-tenant-tests med runtime-rollen (bestået). Fase 12: se CP-02/F12-08. Lukket sammen med CP-02 (F12-08). |
| `F2-04` | `tenants`: `UNIQUE (id)` falder sammen med primærnøglen | LØST (observation) | Tech Lead | Intet | Lukket | PostgreSQL opretter kun én constraint (PK med navnet `uq_tenant_id_pair`). ORM spejler dette. Ingen funktionel betydning. |
| `F2-05` | Tvetydig variabel `row_version` i `prevent_published_matrix_component_change()` | LØST | Produktejer (godkendt 2026-12-12) | Intet | Lukket | Godkendt ved `CR-2026-12-12-fase2-matrix-trigger` (Løsning A): variablen hedder nu `v_row_version`, og kolonnerne er kvalificeret. `02-database-schema.sql` og hash i 06 §2.1 opdateret; rettelsen rulles ud med Alembic-revision `0003` (`CREATE OR REPLACE FUNCTION`) til både nye og eksisterende databaser. Matrixcelle- og labelskrivning med runtime-rollen er dækket af almindelige tests. |

## 2c. Nye fund fra Fase 3

Registreret 2026-12-12 i `docs/change-requests/plan-Fase 3.md`; beslutninger i `docs/change-requests/CR-2026-12-12-fase3-identity.md`.

| ID | Titel | Status | Ejer | Blokerer | Frist | Beskrivelse og reference |
|---|---|---|---|---|---|---|
| `F3-01` | `MeContext` kræver profilfelter, som `resolve_identity_tenants` ikke returnerede | LØST | Produktejer (godkendt 2026-12-12) | Intet | Lukket | Resolveren returnerer også `display_name`, `email`, `preferred_language` (Alembic `0004`; 02 + hash opdateret). `risk_identity_resolver` har fortsat ingen tabelprivilegier. |
| `F3-02` | Én `MeContext.user` vs. én profil pr. tenant; tenantless `updateMyPreferences` | LØST | Produktejer (godkendt 2026-12-12) | Intet | Lukket | Primær profil = første efter `tenant_name ASC, user_id ASC`. Ny `update_identity_preferred_language` (SECURITY DEFINER, ejer `risk_identity_definer` med kun `UPDATE (preferred_language)` på `users`; EXECUTE kun `risk_identity_resolver`) synkroniserer alle aktive profiler. 02/02b + hashes opdateret. |
| `F3-03` | Ingen aktiv profil kan ikke udtrykkes i `MeContext` | LØST | Produktejer (godkendt 2026-12-12) | Intet | Lukket | `403` tilføjet på `getMe` i 04; `Problem.code` `NO_ACTIVE_PROFILE` optaget i kodekataloget (`backend/app/api/problem.py`). |
| `F3-04` | Læseadgang til tenant; `branding.primaryColor: null` mod `NOT NULL` | LØST | Produktejer (godkendt 2026-12-12) | Intet | Lukket | `getTenant`: alle aktive medlemmer; `updateTenant`: kun `TENANT_ADMIN`; `primaryColor: null` → `422`. |
| `F3-05` | `updateMyPreferences` deklarerede ikke `403` | LØST | Produktejer (godkendt 2026-12-12) | Intet | Lukket | Tillæg til `CR-2026-12-12-fase3-identity`: `'403': Forbidden` tilføjet på `updateMyPreferences` i 04 (`NO_ACTIVE_PROFILE`, som `getMe`); hash opdateret i 06 §2.1 og lockfilen. TODO-CONTRACT-markering fjernet. |
| `F3-06` | `getTenant` deklarerer ikke `422` | LØST (accepteret standardadfærd) | Produktejer (godkendt 2026-12-12) | Intet | Lukket | Noteret som standard FastAPI/OpenAPI-validering: manglende/ugyldigt `X-Tenant-ID` eller ikke-UUID `tenantId` giver `422` som Problem. Velformet, men fremmed tenant giver `404`. Ingen spec-ændring. |
| `F3-07` | Mangler CSP for Entra og eksternt tenantlogo | LØST | Tech Lead | Intet | Lukket (Fase 12) | Ingen CSP er konfigureret endnu (03 »Security and operations«). En kommende CSP skal tillade `connect-src` til Entra-login og `img-src` for tenantens https-logo-URL. Fase 12: CSP i `frontend/nginx/templates/security-headers.inc.template` (`connect-src`/`frame-src`/`form-action` Entra-origin, `img-src https:`); API-CSP `default-src 'none'`. |

## 2d. Nye fund fra Fase 4

Registreret 2026-12-12 i `docs/change-requests/plan-fase-4.md`; beslutninger i `docs/change-requests/CR-2026-12-12-fase4-organization.md`.

| ID | Titel | Status | Ejer | Blokerer | Frist | Beskrivelse og reference |
|---|---|---|---|---|---|---|
| `F4-01` | `TenantMember`/`UnitMember` uden `version`, men PATCH kræver `If-Match` | LØST | Produktejer (godkendt 2026-12-12) | Intet | Lukket | Påkrævet `version` tilføjet i 04 (= `users.row_version` hhv. `unit_memberships.row_version`); hash opdateret i 06 §2.1. |
| `F4-02` | `memberId` uden modsvarende kolonne | LØST (fortolkning) | Tech Lead | Intet | Lukket | `id` = `users.id` for tenant- og enhedsmedlemmer; én rollerække pr. tenantmedlem. |
| `F4-03` | `users.entra_tenant_id` NOT NULL, ikke i `TenantMemberCreate` | LØST | Produktejer (godkendt 2026-12-12) | Intet | Lukket | `tenants.entra_directory_id`, ellers administratorens eget Entra tenant-ID. |
| `F4-04` | UX-017 »administrator«/»medlemsantal« og UX-003 »rolle i enheden« findes ikke i `Program`/`Project` | LØST (accepteret MVP-adfærd) | Produktejer | Intet (udeladt i UI) | Lukket 2026-12-12 | Produktejer accepterer, at kolonnerne/rollen udelades uden ændring af 04. Backend håndhæver autorisationen med 403; UI viser 403 neutralt. |
| `F4-05` | Læseadgang til enheder og medlemslister uspecificeret | LØST | Produktejer (godkendt 2026-12-12) | Intet | Lukket | Medlemsbaseret læseadgang (CR pkt. 3). |
| `F4-06` | `anonymizeTenantUser` ikke allokeret til en fase | LØST (allokeret) | Produktejer | Intet | Lukket 2026-12-12 | Produktejer har placeret `anonymizeTenantUser` i Fase 12 (sikkerhed, GDPR og drift), jf. 06 §6. Ikke implementeret i Fase 4. |
| `F4-07` | Tab af administratoradgang | LØST | Produktejer (godkendt 2026-12-12) | Intet | Lukket | 409 ved sidste aktive `TENANT_ADMIN` og ved primær enhedsadministrator. |
| `F4-08` | Idempotency-replay-semantik ikke beskrevet | LØST (fortolkning) | Tech Lead | Intet | Lukket | Samme hash → gemt svar; anden hash → 409; udløbne nøgler ignoreres; advisory lock. |
| `F4-09` | Deaktivering uden begrundelse vs. `user_anonymization_events.reason` | LØST (observation) | Tech Lead | Intet | Lukket | Kun `audit_events`. |
| `F4-10` | Genaktivering af inaktivt enhedsmedlemskab | LØST (fortolkning) | Tech Lead | Intet | Lukket | `createUnitMember` → 409; genaktivering via `updateUnitMember`. |
| `F4-11` | Kode-pattern 04 strengere end 02 | LØST (observation) | Tech Lead | Intet | Lukket | API-validering er delmængde af databasens. |
| `F4-12` | `Project.program` bruger `nullable: true` sammen med `allOf` (UnitRef); strenge OAS 3.0-validatorer afviser `null` | LØST (fortolkning) | Tech Lead | Intet | Lukket | `null` er tilladt (intentionen med `nullable`). Kontrakttesten oversætter `nullable`+`allOf` til `anyOf[…, null]`. Samme mønster giver Redocly-advarslen `no-illogical-composition-keywords` (uændret antal advarsler). |

## 2e. Nye fund fra Fase 5

Registreret 2026-12-12 i `docs/change-requests/plan-fase-5.md`; beslutninger i `docs/change-requests/CR-2026-12-12-fase5-catalogs-matrix.md`.

| ID | Titel | Status | Ejer | Blokerer | Frist | Beskrivelse og reference |
|---|---|---|---|---|---|---|
| `F5-01` | Ingen operation instantierer tenantens standardmatrix og -kataloger fra produktskabelonen | LØST | Produktejer (godkendt 2026-12-12) | Intet | Lukket | Lazy instantiering ved første Fase 5-kald uden tenantkonfiguration: matrix v1 + skabelonens kategorier/objectives, advisory lock, audit `tenant_template.instantiated`. |
| `F5-02` | Skabelonens katalognavne er tosprogede; `risk_categories.name` er ét felt | LØST | Produktejer (godkendt 2026-12-12) | Intet | Lukket | Navne på opretterens profilsprog (`users.preferred_language`); skabelonkoden gemmes i `code`. |
| `F5-03` | `UnitMatrixCommand`-semantik for gentagne/ugyldige kommandoer | LØST | Produktejer (godkendt 2026-12-12) | Intet | Lukket | Kopi uden matrix på lokal enhed → 409; med matrix → ny lokal version; retur ved arvende enhed → 409. |
| `F5-04` | Læse-/skriveadgang til kataloger og matrix uspecificeret i 04 | LØST (fortolkning) | Tech Lead | Intet | Lukket | Læsning: alle medlemmer (enhed: synlig enhed, ellers 404). Skrivning: tenantscope TENANT_ADMIN; enhedsscope TENANT_ADMIN eller enhedens UNIT_ADMIN (ellers 403). |
| `F5-05` | PATCH på katalogelement uden scope i path | LØST (fortolkning) | Tech Lead | Intet | Lukket | Elementets eget scope afgør adgang; lokalt element i usynlig enhed → 404. |
| `F5-06` | Indhold og sortering af enhedslister | LØST (fortolkning) | Tech Lead | Intet | Lukket | Fælles + lokale, aktive og inaktive; sorteret scope, normaliseret navn, id. |
| `F5-07` | Regler for `parentTenantCategoryId` | LØST (fortolkning) | Tech Lead | Intet | Lukket | Kun lokale kategorier; forælder skal være aktiv tenantkategori; ellers 422. |
| `F5-08` | Konflikter og sletning i kataloger | LØST (fortolkning) | Tech Lead | Intet | Lukket | Dubletnavn i samme scope → 409; ingen sletning, kun deaktivering. |
| `F5-09` | Validering og felter i `MatrixVersionCreate`/`MatrixVersion` | LØST (fortolkning) | Tech Lead | Intet | Lukket | Niveau 1–5 og 25 unikke celler (ellers 422); `score` readOnly/ignoreret; `versionNumber` = `version_no`; `effectiveFrom` = `published_at`. |
| `F5-10` | Exit-kriteriet om uændret historisk vurderingsfarve | LØST (fortolkning) | Tech Lead | Intet | Lukket | Testet på DB-niveau; vurderings-API'et hører til Fase 6. |
| `F5-11` | UX-022 opsætningsguide og `completeTenantOnboarding` er ikke allokeret til en fase | LØST (allokeret) | Produktejer | Intet | Lukket 2026-12-12 | Produktejer har placeret opsætningsguiden (UX-022) og `completeTenantOnboarding` i Fase 11 (UX-komplettering, lokalisering og tilgængelighed), jf. 06 §6. Fase 5 leverer de genbrugelige editorer; guideflow, menupunkt og operation implementeres ikke i Fase 5. |
| `F5-12` | `tokens.test.ts` forbyder zonefarver; 05 §11.3 kræver zonepræsentation | LØST (fortolkning) | Tech Lead | Intet | Lukket | Dedikeret `src/styles/zones.css`, nøglet på API-zonen; ingen scoreintervaller (testet). |
| `F5-13` | `effective_matrix_version_id()` valgte altid tenantmatricen frem for enhedens lokale matrix (NULL sorterer først ved DESC) | LØST | Produktejer (godkendt 2026-12-12) | Intet | Lukket | Rettet i 02 (hash i 06 §2.1) og rullet ud med Alembic `0005`; påvirkede også `validate_assessment_scope`. |

## 2f. Nye fund fra Fase 6

Registreret 2026-12-13 i `docs/change-requests/plan-Fase 6.md`; detaljer i `docs/change-requests/CR-2026-12-12-fase6-risks.md`.

| ID | Titel | Status | Ejer | Blokerer | Frist | Beskrivelse og reference |
|---|---|---|---|---|---|---|
| `F6-01` | Læse-/skriveadgang til risici uspecificeret i 04 | LØST (fortolkning) | Tech Lead | Intet | Lukket | Læsning: ejer- eller tilknyttet enhed synlig, ellers 404. Skrivning: TENANT_ADMIN eller aktivt medlem af ejerenheden, ellers 403. |
| `F6-02` | Adgang til vurderinger og kladder | LØST (fortolkning) | Tech Lead | Intet | Lukket | Vurderingsenhed = ejer eller tilknyttet (ellers 404); TENANT_ADMIN eller aktivt medlem af vurderingsenheden (ellers 403). Tilknyttet kontekst testes i Fase 7. |
| `F6-03` | Tilladte statusovergange | LØST (fortolkning) | Tech Lead | Intet | Lukket | Status kun mellem OPEN/MITIGATING/ACCEPTED; luk fra aktive; genåbn CLOSED→OPEN; aktivér DRAFT→OPEN; ellers 409. |
| `F6-04` | `closedOn` (dato) vs. `closed_at` (tidspunkt) | LØST (fortolkning) | Tech Lead | Intet | Lukket | I dag/udeladt = transaktionstid; tidligere dato = 00:00 UTC; fremtid = 422. |
| `F6-05` | Operationer på soft-deletede risici | LØST (fortolkning) | Tech Lead | Intet | Lukket | `getRisk` viser `isDeleted`; mutationer 409 undtagen gendan; kladder 404; status bevares (DEL-008). |
| `F6-06` | Aktivering uden body | LØST (fortolkning) | Tech Lead | Intet | Lukket | 422 med én `FieldError` pr. manglende checklistepunkt (05 §7.8). |
| `F6-07` | Katalog- og ansvarligvalidering | LØST (fortolkning) | Tech Lead | Intet | Lukket | Aktive tenant-/ejerkatalogværdier; ansvarlig = aktivt medlem af ejerenheden; ellers 422. |
| `F6-08` | Registerets søgning, sortering og cursor | LØST (fortolkning) | Tech Lead | Intet | Lukket | Se CR; keyset-cursor; slettede udelades; kladder/lukkede vises. |
| `F6-09` | Ratings på `RiskSummary`/`RiskDetail` | LØST (fortolkning) | Tech Lead | Intet | Lukket | Ejerenhedens seneste vurdering; `savedColor` gemt, `currentColor` fra aktuel matrix. |
| `F6-10` | `v_effective_matrix_versions` har samme NULL-først-fejl som F5-13 | LØST | Produktejer (godkendt 2026-12-13) | Intet | Lukket | Rettet i 02 (hash i 06 §2.1) og rullet ud med Alembic `0006`; `current_zone` i `v_current_risk_assessment_values` følger nu den lokale matrix (testet). |
| `F6-11` | UX-016 kræver »slettet af/tidspunkt«; `RiskSummary` mangler felterne | LØST | Produktejer (godkendt 2026-12-13) | Intet | Lukket | 04: nullable `deletedAt`/`deletedBy` på `RiskSummary` (arves af `RiskDetail`; hash i 06 §2.1). Leveres af `listDeletedRisks` og `getRisk`; papirkurven viser begge kolonner. Ingen `includeDeleted`-parameter findes i 04, og ingen er opfundet. |
| `F6-12` | Kladdesemantik (`PUT`, `If-Match: *`) | LØST (fortolkning) | Tech Lead | Intet | Lukket | Fuld erstatning; `*` kun ved oprettelse; forældet matrix 422; klienten kasserer kladden efter gemt vurdering. |
| `F6-13` | `saveRiskAssessment`-regler | LØST (fortolkning) | Tech Lead | Intet | Lukket | Serveren vælger matrix (409 hvis ingen); Target kræver ≥1 handling (422). |
| `F6-14` | Audit-handlingstyper | LØST (fortolkning) | Tech Lead | Intet | Lukket | `risk.*` og `risk_assessment.saved` i samme transaktion. |
| `F6-15` | Exit-kriterium om dashboard/rapport | LØST (fortolkning) | Tech Lead | Intet | Lukket | `reportable_risk_criteria()` testet; genbruges i Fase 8/10. |
| `F6-16` | UX-afgrænsning | LØST (fortolkning) | Tech Lead | Intet | Lukket | Tilknyttede risici, handlinger, opfølgning, dokumenter, overførsel og auditspor i Fase 7/8; neutral tom tilstand. |
| `F6-17` | `createRiskDraft` 409 | LØST (fortolkning) | Tech Lead | Intet | Lukket | Kun ved genbrugt `Idempotency-Key`; Risk ID tildeles af DB. |
| `F6-18` | Target Risk i UI før handlinger findes | LØST (fortolkning) | Tech Lead | Intet | Lukket | Target kan gemmes i kladde; »Gem vurdering« deaktiveret med forklaring, til handlingsvælgeren kommer i Fase 7. **Ophævet af F7-12** (Fase 7). |

## 2g. Nye fund fra Fase 7

Registreret 2026-12-13 i `docs/change-requests/plan-Fase 7.md`; detaljer i `docs/change-requests/CR-2026-12-13-fase7-crossunit.md`.

| ID | Titel | Status | Ejer | Blokerer | Frist | Beskrivelse og reference |
|---|---|---|---|---|---|---|
| `F7-01` | Adgangsmatrix for tværgående risici | LØST (fortolkning) | Tech Lead | Intet | Lukket | Læs: ejer eller tilknyttet enhed synlig (ellers 404). Fælles data, links, ejerskifte, opfølgning og dokumenter: ejerenheden. Lokale handlinger og tilknyttet vurdering: den pågældende enhed. Ellers 403. |
| `F7-02` | `createRiskUnitLink`-regler | LØST (fortolkning) | Tech Lead | Intet | Lukket | Målenhed aktiv, synlig og ≠ ejer (422 `body.unitId`); dublet 409; slettet risiko 409. |
| `F7-03` | `deleteRiskUnitLink`-effekt | LØST (fortolkning) | Tech Lead | Intet | Lukket | Vurderinger og lokale handlinger bevares; fælles handlingers relevans for enheden fjernes (02); ingen `If-Match` (CLAUDE.md §3). |
| `F7-04` | Ejerskifte (RSK-027) | LØST (fortolkning) | Tech Lead | Intet | Lukket | Ny ejer aktiv/synlig/≠ nuværende; katalog gyldigt for ny ejer (422); link til ny ejer fjernes; ansvarlig bevares kun ved medlemskab; `reason` i audit. |
| `F7-05` | Handlingsregler (ACT-001–ACT-006, ACT-008) | LØST (fortolkning) | Tech Lead | Intet | Lukket | COMMON/LOCAL-scope, relevante enheder, ansvarlig medlem, `completed_at`, uforanderligt scope; vurderinger røres aldrig. |
| `F7-06` | Opfølgningslog | LØST (fortolkning) | Tech Lead | Intet | Lukket | Kun ejerenheden skriver; omvendt kronologisk; slettet risiko 404 (ingen 409 deklareret). |
| `F7-07` | Dokumentlinks | LØST (fortolkning) | Tech Lead | Intet | Lukket | Absolut https, værtsnavn, ingen brugerinfo/whitespace, ≤2048 tegn (422); fysisk sletning med audit; slettet risiko 404. |
| `F7-08` | Tilknyttet vurdering | LØST (fortolkning) | Tech Lead | Intet | Lukket | Path-enhed skal være tilknyttet (404); body skal matche path (422); `NOT_ASSESSED` indtil enheden selv gemmer; ejerens vurdering kopieres aldrig. |
| `F7-09` | Udeklarerede 409-svar | LØST | Produktejer (godkendt 2026-12-13) | Intet | Lukket | `409` (`Conflict`) tilføjet i 04 på `createFollowUpEntry`, `createDocumentLink` og `saveLinkedUnitAssessment` (hash i 06 §2.1). |
| `F7-10` | `listLinkedRisks` | LØST (fortolkning) | Tech Lead | Intet | Lukket | Ikke-slettede risici, hvor enheden er tilknyttet; søgning/sortering som F6-08; vurderingsfelter er ejerens. |
| `F7-11` | »Næste lokale revurdering« uden datakilde | LØST | Produktejer (godkendt 2026-12-13) | Intet | Lukket | Kolonnen fjernet fra UX-006 i 05 (hash i 06 §2.1); ingen lokal revurderingsdato i MVP-datamodellen. |
| `F7-12` | Target-handlingsvælger (ophæver F6-18) | LØST (fortolkning) | Tech Lead | Intet | Lukket | Fælles + vurderingsenhedens lokale handlinger, ikke CANCELLED; ≥1 valgt for at gemme Target. |
| `F7-13` | UX-008 »Tilknyttede enheder« | LØST (fortolkning) | Tech Lead | Intet | Lukket | Panel med `createRiskUnitLink`/`deleteRiskUnitLink`; valg blandt synlige enheder. |
| `F7-14` | Auditkoder | LØST (fortolkning) | Tech Lead | Intet | Lukket | `risk_unit_link.*`, `risk.ownership_transferred`, `mitigating_action.*`, `follow_up_entry.created` (uden fritekst), `document_link.*`. |
| `F7-15` | Opfølgningslog i Historik | LØST (fortolkning) | Tech Lead | Intet | Lukket | Read-only visning i UX-013; auditspor i Fase 8. |
| `F7-16` | Ejer- vs. tilknyttet kontekst | LØST (fortolkning) | Tech Lead | Intet | Lukket | Bestemmes af enheden i URL'en; fælles kontroller skjules; API håndhæver. |
| `F7-17` | Ejerskifte af aktiv risiko | LØST (fortolkning) | Tech Lead | Intet | Lukket | Ny ejer skal selv have gemt Inherent+Residual (02 `validate_risk_activation_assessment`); ellers 422 `body.newOwnerUnitId`. |

## 2h. Nye fund fra Fase 8

Registreret 2026-12-13 i `docs/change-requests/plan-Fase 8.md`; detaljer i `docs/change-requests/CR-2026-12-13-fase8-dashboard-audit.md`.

| ID | Titel | Status | Ejer | Blokerer | Frist | Beskrivelse og reference |
|---|---|---|---|---|---|---|
| `F8-01` | Dashboardadgang | LØST (fortolkning) | Tech Lead | Intet | Lukket | Synlig enhed påkrævet; ellers neutral 404 (UX-A03). |
| `F8-02` | Dashboardgrundlag (DSH-002/003/011) | LØST (fortolkning) | Tech Lead | Intet | Lukket | Egne, aktiverede, ikke-slettede risici; CLOSED kun i statusfordeling; tilknyttede tælles aldrig; seneste vurdering tæller én gang. |
| `F8-03` | `riskType` og aktuel farve | LØST (fortolkning) | Tech Lead | Intet | Lukket | Ejerenhedens seneste vurdering; farve fra gældende matrix (DSH-010); manglende type udelades; ingen matrix → 409. |
| `F8-04` | Handlingsscope | LØST (fortolkning) | Tech Lead | Intet | Lukket | Fælles + enhedens egne lokale handlinger; statusfordeling inkl. lukkede risici. |
| `F8-05` | Forfald | LØST (fortolkning) | Tech Lead | Intet | Lukket | Åbne handlinger/revurderinger på aktive, ikke-lukkede risici; overskredet = dato < i dag (UTC). |
| `F8-06` | »Kommende« deadlines/revurderinger uden vindue | LØST | Produktejer (afgjort 2026-12-13) | Intet | Lukket | »Alle fremtidige«: dato ≥ i dag, ingen øvre grænse. Intet vindue opfundet. |
| `F8-07` | Sortering af forfaldslister | LØST (fortolkning) | Tech Lead | Intet | Lukket | Overskredne først, nærmeste dato, Risk ID, id; ingen paginering. |
| `F8-08` | `listAuditEvents` | LØST (fortolkning) | Tech Lead | Intet | Lukket | Nyeste først, keyset-cursor; `from` inkl., `to` ekskl.; `from` > `to` → 422 (jf. F3-06); `correlationId`-reserve. |
| `F8-09` | Ingen secrets i audit | LØST (fortolkning) | Tech Lead | Intet | Lukket | `source_ip`/`user_agent`/`request_id` udelades; følsomme nøgler maskeres `***`. |
| `F8-10` | UX-013 Auditspor | LØST (fortolkning) | Tech Lead | Intet | Lukket | `objectType=risk`, kun `TENANT_ADMIN`. |
| `F8-11` | Import/rapport på dashboard | LØST (fortolkning) | Tech Lead | Intet | Lukket | Leveres i Fase 9/10. |
| `F8-12` | Svartidsmåling | LØST (fortolkning) | Tech Lead | Intet | Lukket | Request-timing-log (rute-template, status, `durationMs`); p95-verifikation i Fase 12. Fase 12: p95 målt med `backend/perf` (se `docs/operations/performance-report-2026-12-13.md`). |

## 2i. Nye fund fra Fase 9

Registreret 2026-12-13 i `docs/change-requests/plan-Fase 9.md`; detaljer i `docs/change-requests/CR-2026-12-13-fase9-excel-import.md`.

| ID | Titel | Status | Ejer | Blokerer | Frist | Beskrivelse og reference |
|---|---|---|---|---|---|---|
| `F9-01` | Begrundelse for importerede vurderinger | LØST | Produktejer (afgjort 2026-12-13) | Intet | Lukket | Standardtekst »Importeret fra Excel / Imported from Excel«; godkendt afvigelse fra 05 UX-014 for dette felt. |
| `F9-02` | Importerbare statusser | LØST | Produktejer (afgjort 2026-12-13) | Intet | Lukket | Open/Mitigating/Accepted; tom = Open; Closed og ukendte → `ERROR`. |
| `F9-03` | Ansvarlig ved import | LØST | Produktejer (afgjort 2026-12-13) | Intet | Lukket | Den, der importerer, bliver ansvarlig; ansvarlig-kolonne ignoreres (`WARNING`). |
| `F9-03a` | Importør uden enhedsmedlemskab | LØST (fortolkning) | Tech Lead | Intet | Lukket | Risici uden ejer (F7-05); handlinger → `ERROR IMPORTER_NOT_UNIT_MEMBER`. |
| `F9-04` | Target-kobling | LØST | Produktejer (afgjort 2026-12-13) | Intet | Lukket | Alle risikoens ikke-aflyste handlinger; ingen → `ERROR TARGET_WITHOUT_ACTIONS`. |
| `F9-05` | Skabelonformat | LØST (fortolkning) | Tech Lead | Intet | Lukket | Ark `Risks`/`Mitigating Actions` + vejledning; separate P/I; da/en-overskrifter; intet versionsmærke. |
| `F9-06` | Uploadgrænser og sikker indlæsning | LØST (fortolkning) | Tech Lead | Intet | Lukket | 5 MB → 413; ikke-XLSX/makro → 415; ZIP-bombe → 422 `VALIDATION_FAILED`; formler/rækkegrænser → `ERROR`; konfigurerbart. |
| `F9-07` | Udløb | LØST (fortolkning) | Tech Lead | Intet | Lukket | 24 t (DB-standard); confirm efter udløb → 409. |
| `F9-08` | Dubletfil | LØST (fortolkning) | Tech Lead | Intet | Lukket | Samme enhed + SHA-256 + tidligere `completed`; 409 uden `acceptDuplicate`; aldrig fletning. |
| `F9-09` | Kladderegel (IMP-004) | LØST (fortolkning) | Tech Lead | Intet | Lukket | Manglende aktiveringsdata → kladde med `WARNING`; ingen vurderinger gemmes. |
| `F9-10` | Katalogmatching | LØST (fortolkning) | Tech Lead | Intet | Lukket | Case-/mellemrumsuafhængig; ukendt/tvetydig kræver resolution; tvetydig kun `MAP_EXISTING`; tenantkatalog uændret. |
| `F9-11` | Importerede handlinger | LØST (fortolkning) | Tech Lead | Intet | Lukket | `COMMON`, ejet af ansvarlig enhed; reference skal findes i `Risks`. |
| `F9-12` | Audit for import | LØST (fortolkning) | Tech Lead | Intet | Lukket | `import_batch.previewed/completed` (kun metadata) + eksisterende objektkoder. |
| `F9-13` | Tidligere importdato i dubletvisning | LØST (fortolkning) | Tech Lead | Intet | Lukket | Vises ikke; 04 leverer den ikke. |

## 2j. Nye fund fra Fase 10

Registreret 2026-12-13 i `docs/change-requests/plan-Fase 10.md`; detaljer i `docs/change-requests/CR-2026-12-13-fase10-reports.md`.

| ID | Titel | Status | Ejer | Blokerer | Frist | Beskrivelse og reference |
|---|---|---|---|---|---|---|
| `F10-01` | Logo i rapporter | LØST | Produktejer (afgjort 2026-12-13) | Intet | Lukket | Logo hentes aldrig; tenantnavn + primærfarve. Godkendt afvigelse fra REP-006 for logoet. |
| `F10-02` | Matrixtype i rapport | LØST | Produktejer (afgjort 2026-12-13) | Intet | Lukket | Residual; lukkede udeladt af matrix og farvefordeling. |
| `F10-03` | Chromium-kilde | LØST | Produktejer (afgjort 2026-12-13) | Intet | Lukket | Playwright-Chromium lokalt og i Dockerfile. |
| `F10-04` | Adgang til rapport | LØST (fortolkning) | Tech Lead | Intet | Lukket | Synlig enhed; ellers 404; virksomhedsadmin uden medlemskab må generere. |
| `F10-05` | Konsistent snapshot | LØST (fortolkning) | Tech Lead | Intet | Lukket | `REPEATABLE READ`; rendering efter commit. |
| `F10-06` | Idempotency for binære svar | LØST (fortolkning) | Tech Lead | Intet | Lukket | Kun metadata gemmes; gentagelse regenererer uden ny audit; anden payload → 409. |
| `F10-07` | Audit for rapport | LØST (fortolkning) | Tech Lead | Intet | Lukket | `report.generated` på enheden; kun metadata. |
| `F10-08` | Indhold i del 1 | LØST (fortolkning) | Tech Lead | Intet | Lukket | Residual-matrix med antal pr. celle + placeringsliste; register; fordelinger. |
| `F10-09` | Indhold i del 2 | LØST (fortolkning) | Tech Lead | Intet | Lukket | Fast feltrækkefølge; CAT-007-forælder; aktuel zone; handlinger efter deadline. |
| `F10-10` | Overflow | LØST (fortolkning) | Tech Lead | Intet | Lukket | Fortsættelsessider/-slides; intet afkortes. |
| `F10-11` | Brandingkontrast | LØST (fortolkning) | Tech Lead | Intet | Lukket | Tekstfarve efter WCAG-kontrast. |
| `F10-12` | Filnavn | LØST (fortolkning) | Tech Lead | Intet | Lukket | `risikorapport-`/`risk-report-<KODE>-<dato>`; `filename` + `filename*`. |
| `F10-13` | Grænser | LØST (fortolkning) | Tech Lead | Intet | Lukket | 1.000 risici → 409; 60 s → 500; ingen matrix → 409. |
| `F10-14` | Rapporthistorik | LØST (fortolkning) | Tech Lead | Intet | Lukket | Ingen historik (03 forbyder artefakter; 04 har intet endpoint). |
| `F10-15` | UX-015 detaljer | LØST (fortolkning) | Tech Lead | Intet | Lukket | Se plan §6. |
| `F10-16` | UX-023 detaljer | LØST (fortolkning) | Tech Lead | Intet | Lukket | `If-Match`; 412-konflikt; HTML-preview; logo-note. |

## 2k. Nye fund fra Fase 11

Registreret 2026-12-13 i `docs/change-requests/plan-Fase 11.md`; detaljer i `docs/change-requests/CR-2026-12-13-fase11-ux-completion.md`.

| ID | Titel | Status | Ejer | Blokerer | Frist | Beskrivelse og reference |
|---|---|---|---|---|---|---|
| `F11-01` | Onboardingstatus ikke eksponeret i 04 – guiden kunne ikke tilbydes automatisk ved første login (ONB-002, 05 §8.1 pkt. 8) | LØST | Produktejer (godkendt 2026-12-13) | Intet | Lukket 2026-12-13 | `onboardingCompletedAt` (date-time, nullable, readOnly) tilføjet på 04 `Tenant`; hash opdateret i 06 §2.1 og lockfilen. `TenantSummary`/`MeContext` uændrede, da `getTenant` allerede kaldes ved tenantvalg (topbjælken). `OnboardingOffer` tilbyder guiden til TENANT_ADMIN, når feltet er `null`. Ingen SQL-ændring. |
| `F11-02` | Afslut vs. spring over | LØST (fortolkning) | Tech Lead | Intet | Lukket | Begge sætter `onboarding_completed_at`; skelnes i audit (`tenant.onboarding_completed`/`_skipped`). |
| `F11-03` | Trinvis gemning i guiden | LØST (fortolkning) | Tech Lead | Intet | Lukket | Eksplicit gem pr. trin; matrixtrin publicerer ny version; genbrug af Fase 5-editorer. |
| `F11-04` | Trin i URL | LØST (fortolkning) | Tech Lead | Intet | Lukket | `?step=1..7`; ikke autoritativ. |
| `F11-05` | Tenantoplysninger | LØST (fortolkning) | Tech Lead | Intet | Lukket | Kun `name`; branding på UX-023. |
| `F11-06` | UnsavedChangesGuard | LØST (fortolkning) | Tech Lead | Intet | Lukket | `useBlocker` + `beforeunload`; risikooverblik, opret kladde, branding, matrixeditor, guidens trin 1. |
| `F11-07` | Navigations-drawer | LØST (fortolkning) | Tech Lead | Intet | Lukket | ≤ 48rem; `aria-expanded`, Escape, luk ved navigation. |

## 2l. Nye fund fra Fase 12

Registreret 2026-12-13 i `docs/change-requests/plan-Fase 12.md`; detaljer i `docs/change-requests/CR-2026-12-13-fase12-security-release.md`.

| ID | Titel | Status | Ejer | Blokerer | Frist | Beskrivelse og reference |
|---|---|---|---|---|---|---|
| `F12-01` | `anonymizeTenantUser` manglede statuskode for allerede anonymiseret profil og sidste aktive administrator | LØST | Produktejer (godkendt 2026-12-13) | Intet | Lukket 2026-12-13 | `'409': Conflict` tilføjet i 04; hash opdateret i 06 §2.1 og lockfilen; klient regenereret. |
| `F12-02` | Visningsnavn efter anonymisering | LØST (beslutning) | Produktejer (2026-12-13) | Intet | Lukket | `Anonymiseret bruger <8 hex af users.id>`. |
| `F12-03` | Kobling til Entra efter anonymisering | LØST (beslutning) | Produktejer (2026-12-13) | Intet | Lukket | `entra_object_id` erstattes med tilfældig UUID; personen kan tilføjes igen. |
| `F12-04` | Anonymiseringsforløb | LØST (fortolkning) | Tech Lead | Intet | Lukket | Én transaktion; `user_anonymization_events` med begrundelse; audit uden personoplysninger; idempotenssvar renses; selvanonymisering kun med anden aktiv admin. |
| `F12-05` | Rate limits | LØST (fortolkning) | Tech Lead | Intet | Lukket | Kun de tre operationer med deklareret 429; pr. identitet og proces; `Retry-After`; øvrig throttling i ingress/WAF. |
| `F12-06` | Fail-fast-konfiguration | LØST (fortolkning) | Tech Lead | Intet | Lukket | test/prod kræver audience, DB-URL'er, https-CORS og HSTS ≥ 1 år; ingen inputværdier i fejl. |
| `F12-07` | Performance-måling | LØST (fortolkning) | Tech Lead | Gentagelse i Azure-testmiljø før produktion (drift) | Før produktion | Lokal måling ved fuld kapacitet; se performance-rapporten. |
| `F12-08` | Lukning af CP-02/F2-03 | LØST | Produktejer (2026-12-13) | Intet | Lukket 2026-12-13 | RLS obligatorisk defense-in-depth; bevist af tests; 01-formulering rettes ved næste kravrevision. Besluttet: CP-02/F2-03 lukket. |
| `F12-09` | Accept af F2-01 | LØST | Produktejer (2026-12-13) | Intet | Lukket 2026-12-13 | Ingen CREATE-rettighed for runtime-roller; `search_path` pinnet pr. forbindelse. Besluttet: accepteret residualrisiko. |
| `F12-10` | Periodisk testfejl (PDF-tekstudtræk) | LØST | Tech Lead | Intet | Lukket | pypdf-mellemrum inde i Risk ID; matchning gjort robust; stresskørsel bestået. |
| `F12-11` | Risk ID afkortes ved 1.000. risiko i en enhed | LØST | Produktejer (godkendt 2026-12-13) | Intet | Lukket 2026-12-13 | 02 `assign_risk_business_id()` bruger `lpad(allocated::text, 3, '0')`; PostgreSQL afkorter til 3 tegn, så nr. 1000 bliver `…-100` og `INSERT` fejler med unik-brud (`uq_risk_business_id`), reproduceret under perf-seeding. Forslag: `CASE WHEN allocated < 1000 THEN lpad(…, 3, '0') ELSE allocated::text END` i 02 + ny Alembic-revision `0007`. Ikke rettet (kræver CR, 06 §11). **Godkendt og rettet:** `lpad(allocated::text, GREATEST(3, length(allocated::text)), '0')` i 02 + migration `0007` (med downgrade); hash i 06 §2.1 og lockfil; test af nr. 1000+. |
| `F12-12` | Advisory locks pr. gemt vurdering | LØST (driftsanbefaling) | Tech Lead | Intet | Lukket | `assign_assessment_version()` tager én lås pr. vurdering i transaktionen; maksimal Excel-import ~1.000 låse. Bicep sætter `max_locks_per_transaction = 256` (kræver genstart af serveren). Samtidige maksimale imports testes i Azure-testmiljøet. |
| `F12-13` | ONB-007: ingen leverandørfunktion til oprettelse af tenant og første TENANT_ADMIN | LØST | Produktejer (godkendt 2026-12-14) / Tech Lead | Intet | Lukket 2026-12-14 (Fase 12b) | Fundet ved forberedelse af Azure-udrulning 2026-12-14. ONB-007 og 01 §2 kræver leverandørstyret tenantoprettelse. 04 har ingen operation til det, 03 beskriver ingen komponent, og der findes ingen kommando. Et nyt miljø ender derfor i `GET /me → 403 NO_ACTIVE_PROFILE`. Forslag: `CR-2026-12-14-onb007-tenant-provisioning` (operatørjob med runtime-rollen under FORCE RLS; ingen HTTP-flade, ingen ny rolle, ingen SQL- eller 04-ændring; kun en linje i 03). **Produktejer 2026-12-14: B1–B6 godkendt som anbefalet** (operatørjob, `tid`+`oid`, valgfri e-mail, fastlåst skabelonversion, dedikeret tilstand, Fase 12b). **Leveret i Fase 12b:** `python -m app.provisioning provision-tenant` som job `job-risk-<env>-provision` (Bicep `provisionJob.bicep`, runbook §3.4); 03 og 06 opdateret med nye hashes. Gate A–E er bestået, med 31 nye tests. Exitkontrol i dev (Olanda) sker efter Azure-bootstrap. Manuel SQL i VNet må ikke bruges som erstatning. |

## 3. Gate A-status ved Fase 0-afslutning

Se afslutningsrapporten i `docs/change-requests/plan-Fase 0.md` og output fra `scripts/verify-contracts.sh`.
