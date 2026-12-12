```text
CR-ID: CR-2026-12-12-fase0-closure
Titel: Lukning af åbne Fase 0-kontraktpunkter (CP-02, CP-03, CP-04, F0-01–F0-07)
Baggrund: Fase 0 (docs/change-requests/plan-Fase 0.md) fandt kontraktfejl og uafklarede punkter, som
  registreret i docs/contract-register.md. Produktejer har besluttet lukningen 2026-12-12.
Berørte krav-ID'er: Ingen adfærdsændring. Kontroltal opdateret: 189 krav-ID'er (inkl. SYNC-* og DCR-*
  fra kontraktrevisionen 2026-12-03).
Berørte SQL-objekter: Ingen. 02b-database-roles.sql optaget i kildemanifestet (uændret indhold).
Berørte OpenAPI-operationer/schemas:
  - components.schemas.CatalogUpdate: dubleret, byte-identisk definition fjernet (F0-01).
  - upsertAssessmentDraft, deleteAssessmentDraft: '412' -> #/components/responses/PreconditionFailed (F0-04).
  - Kontroltal: 78 operationer.
Berørte UX-ID'er: Ingen.
Sikkerheds- og tenantkonsekvens: Ingen ny adgang. 412 gør versionskonflikt på assessment drafts
  eksplicit (ADR-0001). CP-02 (RLS) har nu ejer og frist.
Datamigration og rollback: Ingen migration. Rollback = git revert af denne ændring.
Testændringer: scripts/tests/test_verify_contracts.py – 02b låst via manifest; ny test for drift i
  02b; reel baseline skal bestå Gate A uden fejl.
Dokumenter der opdateres: 04-api-spec.yaml, 06-implementation-guide.md (§2.1, §2.2, §4, §14),
  07-consistency-review.md, CLAUDE.md (§2, §3), ADR-0001, contract-register.md,
  scripts/contract-lock.sha256. Slettet: ./02b-database-roles.sql (rodkopi).
Godkendt af / dato: Produktejer / 2026-12-12
```

## Beslutninger

| # | Punkt | Beslutning | Gennemført i |
|---|---|---|---|
| 1 | `CP-04` | Udgået; historisk løst i revisionen 2026-12-03. ID genbruges ikke. | 06 §4 |
| 2 | `CP-02` | Ejer: Produktejer / Tech Lead. Frist: før Fase 12 (Release og drift). | 06 §4, kontraktregister |
| 3 | `F0-01` | Dubleret `CatalogUpdate` fjernet. | 04 |
| 4 | `F0-04` | `412` på `upsertAssessmentDraft` og `deleteAssessmentDraft`. `CLAUDE.md` §3: `If-Match` sendes på alle `PATCH`/`PUT`/`DELETE`, der definerer den i 04; undtaget `updateMyPreferences`, `deleteRiskUnitLink` og `deleteDocumentLink`. | 04, `CLAUDE.md` |
| 5 | `F0-02` / `F0-03` | Kontroltal: 189 krav-ID'er, 78 OpenAPI-operationer. | 06 §2.2, §14 |
| 6 | `F0-05` | Rodkopi af `02b-database-roles.sql` slettet (SQL-sætninger var identiske; kun kommentarer og CRLF afveg). `docs/02b-database-roles.sql` optaget i manifestet. | 06 §2.1 |
| 7 | `F0-07` / `F0-06` | `CLAUDE.md` §2 nævner tenant-rollen `MEMBER`. 07 sat til READY FOR IMPLEMENTATION; runtime-stopkriterier flyttet til fasernes porte. | `CLAUDE.md`, 07 |
| 8 | Hashes | Genberegnet for alle manifestdokumenter. 06 og 07 låst i `scripts/contract-lock.sha256`. | 06 §2.1, lockfil |
| – | `CP-03` | `ADR-0001` eksplicit godkendt af produktejer som del af Fase 0-lukningen (tillæg 2026-12-12). | ADR-0001 |

## Nye hashes (06 §2.1)

| Fil | SHA-256 |
|---|---|
| `01-requirements.md` | `83f44be461d3d4010d48ed11968a94a03abbcd70a428705aa4997a16aedf9aff` (uændret) |
| `02-database-schema.sql` | `4a93a7f098f13b05fdaff179ece2436c25e763d1cb925b3b4ed234835ae68a44` (uændret) |
| `02b-database-roles.sql` | `8824097aa2d74a8ec634ed0678672ce2a8717e028f30dcd431597bf5e05fd030` (ny i manifest) |
| `03-architecture.md` | `43fae6cd1c7f4651e31bf710e9f30bfb642d92711921af8409f9802e44e240af` (uændret) |
| `04-api-spec.yaml` | `42656940ea043b6fcd1f5b20cde579748fe15441baa1257e7fff697e5a770b54` (ændret; inkl. F0-08 og F0-08b) |
| `05-ux-spec.md` | `6c5dc878c46b02b396bce056232c1b86678db75865a0a288b56c917b2ce3498f` (uændret) |

## Tillæg 2026-12-12 – F0-08 (Redocly `nullable-type-sibling`)

**Godkendt af produktejer:** Tilføj `type: object` ved alle 20 `allOf` + `nullable: true`-felter i `04-api-spec.yaml`.

**Gennemført (19 af 20)**, alle med objekt-schema som mål:
`Project.program` (UnitRef), `UnitMatrixCommand.matrix` (MatrixVersionCreate), `RiskSummary.objective` (RiskObjective), `RiskSummary.category` (RiskCategory), `RiskSummary.owner` (UserSummary), `RiskSummary.residual` (Rating), `RiskDetail.inherent` / `RiskDetail.target` (Rating), `AssessmentCreate.target` (RatingInput), `Assessment.target` (Rating), `AuditEvent.actor` (UserSummary), `AssessmentDraft.inherent/residual/target` og `AssessmentDraftUpsert.inherent/residual/target` (PartialRatingInput), `LinkedUnitAssessment.assessment` (Assessment), `DashboardActionItem.responsible` (UserSummary).

**Ikke gennemført – TODO-CONTRACT `F0-08b`:** `MitigatingActionInput.localUnitType` refererer `UnitType`, som er en string-enum (`PROGRAM`/`PROJECT`). `type: object` sammen med `allOf: [UnitType]` ville gøre feltet umuligt at opfylde (ingen værdi er både object og string). Produktejer skal vælge en anden rettelse, fx `type: string` (anbefalet) eller `nullable` flyttet/fjernet.

## Tillæg 2026-12-12 – F0-08b

**Godkendt af produktejer:** `type: string` tilføjet ved `MitigatingActionInput.localUnitType` (`allOf: [UnitType]`, `nullable: true`). `UnitType` er en string-enum, så feltet er nu en nullable `PROGRAM`/`PROJECT`-værdi. Dermed er alle 20 `nullable-type-sibling`-fejl fra Redocly rettet.
