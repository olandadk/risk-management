# CR-2026-12-12-fase4-organization – Medlemsversion, Entra-tenant, læseadgang og administratorværn (F4-01, F4-03, F4-05, F4-07)

```text
CR-ID: CR-2026-12-12-fase4-organization
Status: GODKENDT – produktejer 2026-12-12 (før kodeændringer i Fase 4); implementeret ved
  Fase 4-koden (docs/change-requests/plan-fase-4.md). Ingen Alembic-revision.
Titel: version på TenantMember/UnitMember, Entra tenant-ID for nye tenantbrugere,
  læseadgang til enheder og medlemslister samt værn mod tab af administratoradgang
Baggrund:
  Fase 4 skal implementere tenantmedlemmer, programmer, projekter og enhedsmedlemmer (06 §6).
  - F4-01: updateTenantMember og updateUnitMember kræver If-Match (04 parameters.IfMatch,
    required), men TenantMember og UnitMember eksponerede intet `version`. ADR-0001 pkt. 2:
    klienten læser `version` fra seneste respons-body. Klienten kunne derfor ikke kende
    versionen, og operationerne kunne ikke implementeres kontraktmæssigt.
  - F4-03: users.entra_tenant_id er NOT NULL (02), men TenantMemberCreate har kun
    entraObjectId, displayName, email og role.
  - F4-05: Rettighedsmatrixen (05 §3.3) dækker kun administration – ikke læsning af enheder,
    tenantmedlemmer og enhedsmedlemmer for ikke-administratorer (UX-003, UX-018 »tilføj
    eksisterende tenantbruger til enhed«, 05 §6.3 personvælgere).
  - F4-07: Ingen regel forhindrer, at tenanten mister sin sidste virksomhedsadministrator. SQL-
    invarianten »primary_admin_user_id must be a unit_admin for the unit« (02
    validate_unit_primary_admin) kontrolleres kun ved ændring af organizational_units, ikke
    ved ændring af unit_memberships.
Beslutninger (produktejer):
  1. F4-01: Påkrævet `version: integer` tilføjes på TenantMember og UnitMember i 04.
     TenantMember.version = users.row_version (hver updateTenantMember opdaterer users-rækken
     atomisk med CAS, også ved ren rolleændring). UnitMember.version =
     unit_memberships.row_version. 412 ved forkert version jf. ADR-0001.
  2. F4-03: users.entra_tenant_id for en ny tenantbruger = tenants.entra_directory_id; er den
     tom, bruges den oprettende administrators eget (validerede) Entra tenant-ID.
  3. F4-05: Medlemsbaseret læseadgang:
     - listPrograms/listProjects/getProgram/getProject: TENANT_ADMIN ser alle tenantens enheder
       (også inaktive); andre ser kun aktive enheder, hvor de har et aktivt medlemskab. Andre
       enheder giver 404 (ingen lækage).
     - listUnitMembers: TENANT_ADMIN og enhedens aktive medlemmer (aktiv enhed); ellers 404.
     - listTenantMembers: TENANT_ADMIN og brugere med aktivt UNIT_ADMIN-medlemskab i mindst én
       enhed; ellers 403.
     - Mutationer: create/updateTenantMember, create/updateProgram, create/updateProject kun
       TENANT_ADMIN (ORG-012, 05 §3.3); create/updateUnitMember TENANT_ADMIN eller enhedens
       aktive UNIT_ADMIN (05 §3.3); ellers 403 (medlem af enheden) eller 404 (ikke medlem).
  4. F4-07: 409 Conflict, hvis en ændring ville efterlade tenanten uden aktiv TENANT_ADMIN
     (nedgradering eller deaktivering af sidste aktive administrator), og 409, hvis enhedens
     primære administrator (organizational_units.primary_admin_user_id) nedgraderes til USER
     eller får sit medlemskab deaktiveret.
Berørte krav-ID'er: ORG-005, ORG-006, ORG-010–ORG-013, IAM-002–IAM-006, IAM-009, IAM-010,
  IAM-011, IAM-013.
Berørte SQL-objekter: ingen ændringer. version mapper til eksisterende row_version-kolonner
  med bump_row_version-triggere (02 linje 1867/1873).
Berørte OpenAPI-operationer/schemas: components.schemas.TenantMember og UnitMember
  (+ required `version: integer`). Ingen paths, parametre, statuskoder eller enums ændret.
  Påvirker svar fra listTenantMembers, createTenantMember, updateTenantMember,
  listUnitMembers, createUnitMember og updateUnitMember.
Berørte UX-ID'er: UX-003, UX-017, UX-018; 05 §6.5 (samtidige ændringer).
Sikkerheds- og tenantkonsekvens:
  - Læseadgang følger aktivt medlemskab, valideret i samme transaktion som use casen. Fremmede
    eller ikke-tilgængelige enheder giver 404 uden metadata (UX-A03).
  - Entra tenant-ID kommer aldrig fra klienten; kun fra tenantens registrering eller fra
    administratorens validerede token.
Datamigration og rollback: ingen migration. Rollback = revert af 04-ændringen og Fase 4-koden.
Godkendelse: produktejer 2026-12-12 (svar på F4-01, F4-03, F4-05, F4-07 i Fase 4-sessionen).
```

## Fortolkninger registreret uden kontraktændring

| ID | Observation | Håndtering |
|---|---|---|
| `F4-02` | `TenantMember.id`/`UnitMember.id` og path-parameteren `memberId` har ingen modsvarende kolonne: `tenant_user_roles` har PK (`tenant_id`, `user_id`, `role`), `unit_memberships` PK (`tenant_id`, `unit_id`, `user_id`). | `id` = `users.id` for begge. `memberId` er dermed brugerens profil-ID (entydigt i tenanten hhv. i enheden). `TenantMember.role` = `TENANT_ADMIN`, hvis der findes en `tenant_admin`-række, ellers `MEMBER` (samme regel som `resolve_identity_tenants`). Backend vedligeholder præcis én rollerække pr. medlem. |
| `F4-04` | UX-017-listen kræver »administrator« og »medlemsantal«, og UX-003 kræver »brugerens rolle i enheden«; `Program`/`Project` indeholder ingen af delene. | **Lukket af produktejer 2026-12-12 som accepteret MVP-adfærd uden ændring af 04** (backend håndhæver autorisation med 403). Kolonnerne/rollen vises ikke. Kræver CR (fx felter på `Program`/`Project`). Følge i frontend: UI'et kan ikke afgøre, om brugeren er enhedsadministrator i *den aktuelle* enhed. Administrationskontroller for enhedsmedlemmer vises for tenantadmin og for brugere, hvor `listTenantMembers` lykkes (UNIT_ADMIN i ≥ 1 enhed, F4-05); API'et afviser fortsat med 403 i enheder, hvor de kun er USER. |
| `F4-06` | `anonymizeTenantUser` er ikke fordelt til nogen fase i 06 §6; UX-018 nævner »understøt anonymisering«. | **Afgjort af produktejer 2026-12-12:** placeres i Fase 12 (sikkerhed, GDPR og drift); 06 §6 Fase 12 er opdateret. Ikke implementeret i Fase 4. |
| `F4-08` | 02 `idempotency_keys` definerer persistens, men ikke replay-semantik. | Første POST-operationer: nøgle pr. (`tenant_id`, `Idempotency-Key`); request-hash = SHA-256 over `operationId`, aktør, path-parametre og kanonisk JSON-body. Samme hash → det gemte 2xx-svar returneres uændret uden ny mutation; anden hash → `409 Conflict`. Udløbne nøgler (`expires_at`) behandles som fraværende. Samtidige requests med samme nøgle serialiseres med `pg_advisory_xact_lock`. Fejlsvar gemmes ikke (02 CHECK 200–299), så en mislykket handling kan forsøges igen. |
| `F4-09` | Deaktivering via `updateTenantMember` har ingen begrundelse, mens `user_anonymization_events.reason` er NOT NULL. | Deaktivering auditlogges i `audit_events` (IAM-010); der skrives ikke i `user_anonymization_events`. |
| `F4-10` | Ingen operation genaktiverer et eksisterende, inaktivt enhedsmedlemskab via `createUnitMember` (PK forhindrer ny række). | `createUnitMember` for en bruger, der allerede har et (aktivt eller inaktivt) medlemskab → `409`; genaktivering sker med `updateUnitMember` `isActive: true`. Tilsvarende giver `createTenantMember` for en eksisterende Entra-identitet `409`. |
| `F4-12` | `Project.program` er `nullable: true` + `allOf: [UnitRef]`; en streng OAS 3.0-validator afviser `null`, fordi `nullable` ikke gælder for `allOf`-grenen. | `null` betyder »intet program« (intentionen med `nullable`). Kontrakttesten fortolker mønstret som `anyOf[UnitRef, null]`. Ingen kontraktændring. |
| `F4-11` | Kode-pattern i 04 (`^[A-Z0-9][A-Z0-9_-]{1,19}$`) er strengere end 02 (`{1,30}`). | Ingen konflikt: API-valideringen er en delmængde af databasens. |

## Produktejerafgørelser ved fasens lukning (2026-12-12)

- F4-04: accepteret MVP-adfærd uden ændring af `04-api-spec.yaml`; lukket.
- F4-06: `anonymizeTenantUser` allokeret til Fase 12 (sikkerhed, performance, drift og release); 06 §6 og dens hash i `scripts/contract-lock.sha256` er opdateret.
