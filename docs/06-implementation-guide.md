# Implementeringsvejledning – Risk Management MVP

**Fil:** `06-implementation-guide.md`  
**Version:** 1.0  
**Status:** Bindende implementerings- og ændringskontrol  
**Dato:** 2. december 2026  
**Målgruppe:** Produktejer, kodegenerator, udviklere, testere og driftsansvarlige  
**Formål:** At omsætte de fem eksisterende specifikationer til en kontrolleret udviklingsrækkefølge, entydige instruktioner og godkendelsesporte, så arkitektur, datamodel og kontrakter ikke ændres utilsigtet.

---

## 1. Sådan skal vejledningen anvendes

Denne vejledning er den fælles indgang til implementeringen. Den erstatter ikke kildedokumenterne og må ikke bruges som begrundelse for at springe dem over.

Implementeringen skal udføres i små, afsluttede faser. For hver fase skal kodegeneratoren:

1. læse denne vejledning og de relevante dele af alle fem kildedokumenter;
2. beskrive planlagte ændringer, berørte kontrakter og forventede tests **før** kodeændringer;
3. holde sig inden for fasens tilladte omfang;
4. stoppe ved en reel konflikt eller et manglende kontraktpunkt;
5. levere kode, migrationer og tests samlet;
6. dokumentere resultatet og bestå fasens exit-kriterier, før næste fase startes.

Det er ikke tilladt at bede en kodegenerator om at »bygge hele MVP'en« i én kørsel. Én kørsel må kun implementere én godkendt fase eller én klart afgrænset rettelse.

---

## 2. Bindende kildegrundlag

### 2.1 Kildemanifest

Følgende filer udgør den godkendte baseline for denne vejledning:

| Fil | Ansvarsområde | Baseline SHA-256 |
|---|---|---|
| `01-requirements.md` | Forretningskrav, scope, acceptscenarier og domæneregler | `83f44be461d3d4010d48ed11968a94a03abbcd70a428705aa4997a16aedf9aff` |
| `02-database-schema.sql` | Fysisk PostgreSQL-model, typer, relationer, constraints, triggers og views | `29bc3c4d6a196945b4cf63687e55201615a0c0c672d801a1c21bf64d5b180864` |
| `02b-database-roles.sql` | PostgreSQL-rollebootstrap: identity definer/resolver og runtime-rolle | `ebcfb24af4c47fd1bfac8e404cd713a7db8f379b00c5a7e63eb9d9a1e5dfa1ed` |
| `03-architecture.md` | Teknologistak, komponenter, sikkerhed, drift og deployment | `83a8bd0db466e3e03691d0b0fb47b4052b62109a91b064393fbb7a0c8ab8b6e5` |
| `04-api-spec.yaml` | Autoritativ HTTP-kontrakt: paths, operationer, schemas, enums og statuskoder | `15fb388442e822cef86de70747384a745d701ebe153601a1674496b1347ec93a` |
| `05-ux-spec.md` | Informationsarkitektur, skærme, interaktioner, brugerflows og UX-accept | `33dd5067afc78a43b9c2d2e743a279734db157a03833f2cd7c00fc7caee70ef9` |

Den konsoliderede `03-architecture.md` er eneste gældende arkitekturbaseline. De to tidligere versioner er historiske og må ikke bruges til kodegenerering. Referencer og hash er opdateret ved denne revision.

Manifestet er opdateret ved `CR-2026-12-12-fase0-closure`: `02b-database-roles.sql` er optaget, og hashes er genberegnet efter rettelserne i `04-api-spec.yaml`. `06-implementation-guide.md` og `07-consistency-review.md` kan ikke hashe sig selv her og er i stedet låst i `scripts/contract-lock.sha256`.

Hash for `02-database-schema.sql` er genberegnet ved `CR-2026-12-12-fase2-matrix-trigger` (F2-05, Løsning A: `prevent_published_matrix_component_change()`). Rettelsen rulles ud med Alembic-revision `0003`; revision `0001` er uændret og bevarer den tidligere baseline-hash `4a93a7f0…68a44`.

Hashes for `02-database-schema.sql`, `02b-database-roles.sql` og `04-api-spec.yaml` er genberegnet ved `CR-2026-12-12-fase3-identity` (F3-01–F3-04: udvidet `resolve_identity_tenants`, ny `update_identity_preferred_language`, `403` på `getMe`). Rettelsen rulles ud med Alembic-revision `0004`; revision `0001`–`0003` er uændrede.

Hash for `04-api-spec.yaml` er genberegnet igen ved tillæg til `CR-2026-12-12-fase3-identity` (F3-05: `403` på `updateMyPreferences`).

Hash for `04-api-spec.yaml` er genberegnet ved `CR-2026-12-12-fase4-organization` (F4-01: påkrævet `version` på `TenantMember` og `UnitMember`). Ingen SQL- eller migrationsændring. Samme CR allokerer `anonymizeTenantUser` til Fase 12 (F4-06).

Hash for `02-database-schema.sql` er genberegnet ved `CR-2026-12-12-fase5-catalogs-matrix` (F5-13: `effective_matrix_version_id()` prioriterer en aktiv lokal matrixkonfiguration før tenantstandarden). Rettelsen rulles ud med Alembic-revision `0005`; revision `0001`–`0004` er uændrede. Samme CR allokerer opsætningsguiden (`UX-022`) og `completeTenantOnboarding` til Fase 11 (F5-11).

Hashes for `02-database-schema.sql` og `04-api-spec.yaml` er genberegnet ved `CR-2026-12-12-fase6-risks` (godkendt af produktejer 2026-12-13). F6-10: `v_effective_matrix_versions` prioriterer en aktiv lokal matrixkonfiguration før tenantstandarden (samme logik som F5-13). Rettelsen rulles ud med Alembic-revision `0006`; revision `0001`–`0005` er uændrede. F6-11: valgfrie, nullable `deletedAt` og `deletedBy` på `RiskSummary` (arves af `RiskDetail`) til papirkurven (UX-016).

Hashes for `04-api-spec.yaml` og `05-ux-spec.md` er genberegnet ved `CR-2026-12-13-fase7-crossunit` (godkendt af produktejer 2026-12-13). F7-09: `409` (`Conflict`) er tilføjet som fejlrespons på `createFollowUpEntry`, `createDocumentLink` og `saveLinkedUnitAssessment` (genbrugt `Idempotency-Key` med anden body; manglende gældende matrix ved tilknyttet vurdering). F7-11: kolonnen »Næste lokale revurdering« er fjernet fra UX-006, da MVP-datamodellen ikke har en lokal revurderingsdato pr. tilknyttet enhed. Ingen SQL- eller migrationsændring.

Hash for `04-api-spec.yaml` er genberegnet ved `CR-2026-12-13-fase11-ux-completion` (F11-01, godkendt af produktejer 2026-12-13): valgfrit, nullable og readOnly `onboardingCompletedAt` på `Tenant`, så opsætningsguiden kan tilbydes virksomhedsadministratoren ved første login (ONB-002). Feltet læses fra den eksisterende kolonne `tenants.onboarding_completed_at`; ingen SQL- eller migrationsændring. `TenantSummary`/`MeContext` er uændrede, da `getTenant` allerede kaldes ved tenantvalg.

Hash for `04-api-spec.yaml` er genberegnet ved `CR-2026-12-13-fase12-security-release` (F12-01, godkendt af produktejer 2026-12-13): `'409': Conflict` er tilføjet som fejlrespons på `anonymizeTenantUser` (profilen er allerede anonymiseret, eller anonymiseringen ville fjerne tenantens sidste aktive virksomhedsadministrator, jf. F4-07). Ingen SQL- eller migrationsændring.

Hash for `02-database-schema.sql` er genberegnet ved tillæg til `CR-2026-12-13-fase12-security-release` (F12-11, godkendt af produktejer 2026-12-13): `assign_risk_business_id()` bruger `lpad(allocated::text, GREATEST(3, length(allocated::text)), '0')`, så Risk ID ikke afkortes ved enhedens risiko nr. 1000+ (001–999 uændrede). Rettelsen rulles ud med Alembic-revision `0007` (med downgrade); revision `0001`–`0006` er uændrede.

Hash for `03-architecture.md` er genberegnet ved `CR-2026-12-14-onb007-tenant-provisioning` (F12-13, godkendt af produktejer 2026-12-14, B1–B6): én linje under »Security and operations« fastlægger, at leverandørens tenantprovisionering (ONB-007) er et operatørkørt containerjob med runtime-rollen under FORCE RLS, uden HTTP-flade og uden leverandørrolle. Ingen SQL-, OpenAPI- eller UX-ændring; Alembic head forbliver `0007`.

### 2.2 Kontraktbaseline

Baseline indeholder mindst:

- 189 entydige krav-ID'er (inkl. `SYNC-*` og `DCR-*` fra kontraktrevisionen 2026-12-03, jf. `CR-2026-12-12-fase0-closure`);
- 24 UX-skærme (`UX-001`–`UX-024`) og 40 UX-acceptkriterier (`UX-A01`–`UX-A40`).

Tallene er kontrolpunkter, ikke et mål i sig selv. En ændring i dem skal kunne forklares af en godkendt ændringsanmodning.

### 2.3 Kildehierarki

Ingen enkelt fil er generelt »øverst«; autoriteten følger emnet:

| Emne | Autoritativ kilde | Supplerende kilder |
|---|---|---|
| MVP-scope og forretningsadfærd | `01-requirements.md` | UX og API |
| Fysisk datamodel og databaseinvarianter | `02-database-schema.sql` | Krav og arkitektur |
| Teknologistak, komponentgrænser, sikkerhed og deployment | `03-architecture.md` | Krav |
| HTTP-paths, `operationId`, payloads, enums og statuskoder | `04-api-spec.yaml` | Krav og UX |
| Skærmstruktur og brugerinteraktion | `05-ux-spec.md` | Krav, API og arkitektur |
| Implementeringsrækkefølge og kontrolporte | `06-implementation-guide.md` | Alle fem kilder |

Ved uoverensstemmelse skal følgende regel anvendes:

1. Stop implementeringen af den berørte funktion.
2. Registrér konflikten med præcise fil-, afsnits- og objektreferencer.
3. Vurder konsekvens for krav, SQL, OpenAPI, UX, migration og test.
4. Opret en ændringsanmodning; vælg ikke selv den »mest sandsynlige« løsning.
5. Opdatér alle berørte kontrakter i samme godkendte ændring.
6. Genberegn hashes og kør alle relevante kontrolporte.

En konflikt må aldrig løses alene i genereret kode.

---

## 3. Låste beslutninger

Følgende er ikke-forhandlingsbare, medmindre produktejer godkender en dokumenteret kontraktændring.

### 3.1 Teknologi og struktur

- Frontend: React 19, TypeScript og Vite.
- Frontendbiblioteker: React Router, TanStack Query, React Hook Form, Zod og `react-i18next`.
- Backend: Python 3.12, FastAPI og Pydantic v2.
- Persistence: SQLAlchemy 2.x async, Alembic og psycopg 3.
- Database: PostgreSQL 15+.

- Import: `openpyxl`.
- PDF: Jinja2/HTML/CSS og headless Chromium.
- PowerPoint: `python-pptx`.
- Observability: OpenTelemetry og Azure Application Insights.
- Infrastruktur: OCI-containere, Azure Container Apps og Bicep.
- NestJS, Express, Supabase Edge Functions og en frontend-only forretningsbackend er ikke tilladt.

### 3.2 Sikkerhed og tenantisolering

- Microsoft Entra ID med OAuth 2.0/OIDC og Authorization Code Flow med PKCE.
- En klientangivet tenant-, enheds- eller objekt-ID er kun en selector og aldrig bevis på adgang.
- Tenant- og objektrettigheder kontrolleres i request-, policy-, repository- og databaselag.
- Alle repositories mod tenantdata kræver valideret `tenant_id`.
- Backend er autoritativ for adgang, score, farve, statusovergange, audit og forretningsregler.
- Frontend-gates forbedrer UX, men udgør ikke sikkerhed.
- Cross-tenant-forsøg skal som udgangspunkt returnere 404, når dette forhindrer informationslækage.
- Tokens, secrets og brugerindtastede risikobeskrivelser må ikke logges.

### 3.3 Datamodel

- UUID er teknisk nøgle; `riskCode`/Risk ID er et separat, læsbart forretnings-ID.
- Tenantbundne forretningsrækker har `tenant_id`, og relationer må ikke krydse tenantgrænser.
- Program og projekt lagres i den fælles tabel `organizational_units` med `unit_type` og valgfri programrelation.
- SQLAlchemy-modeller skal afspejle SQL-kontrakten; modellen må ikke erstattes af generiske JSON-tabeller.
- Risk ID oprettes concurrency-sikkert, bevares ved ejerskifte og genbruges aldrig.
- Gemte vurderinger, vurderingsværdier, historikrækker og auditposter er append-only/uforanderlige.
- Soft delete er metadata, ikke en status og ikke fysisk sletning.
- En publiceret matrixversion er uforanderlig og har præcis 25 celler.
- Farven kommer fra den gældende matrixcelle; den må ikke udledes af hårdkodede scoreintervaller.

### 3.4 Domæneadfærd

- Risikostatusser: `DRAFT`, `OPEN`, `MITIGATING`, `ACCEPTED`, `CLOSED`.
- Handlingsstatusser: `NOT_STARTED`, `IN_PROGRESS`, `COMPLETED`, `CANCELLED`.
- Probability og Impact er heltal 1–5; score er Probability × Impact.
- Inherent og Residual er obligatoriske ved aktivering; Target er valgfri.
- Target kræver mindst én relevant mitigerende handling.
- En gennemført handling ændrer ikke automatisk en vurdering.
- Risikoansvarlig person er valgfri; ansvarlig organisatorisk enhed er obligatorisk.
- En risiko har én ejerenhed og kan være knyttet til flere andre enheder.
- Tilknyttede enheder kan læse fælles data og vedligeholde egen vurdering og lokale handlinger.
- Egne og tilknyttede risici vises separat. Tilknyttede risici tælles ikke i standarddashboard eller standardrapport.
- Lukkede risici vises i register, statusfordeling og rapport, men ikke i aktiv matrix eller aktiv farvefordeling.
- Dokumenter gemmes ikke i applikationen; kun eksterne links registreres.
- Der er ingen Viewer-rolle, ingen selvregistrering og ingen lokal password-login.
- Dansk og engelsk gælder systemtekst; brugerindtastet indhold oversættes ikke automatisk.

### 3.5 API og UX

- Base path er `/api/v1`.
- Eksterne JSON-felter er `camelCase`; Python og database bruger `snake_case`.
- Den typed frontendklient genereres fra OpenAPI-kontrakten.
- Eksisterende `operationId`-værdier anvendes præcist, også hvor navngivningen kan virke sprogligt uhensigtsmæssig.
- Frontenden må ikke oprette parallelle domænemodeller, alternative routes eller egne enum-værdier.

- Inline-redigering i risikoregisteret, rapportfiltre, dokumentupload, permanent sletning, automatiske påmindelser og AI-funktioner er uden for MVP.

---

## 4. Kendte kontraktpunkter, som skal håndteres før berørt kode

Disse punkter er fundet i baseline. De må ikke »løses« af kodegeneratoren uden en eksplicit beslutning.

| ID | Observation | Implementeringsregel |
|---|---|---|
| `CP-01` | LØST: Arkitekturens afsnit 10.1 er rettet til den fælles `organizational_units`-tabel. | SQL og kravets databasekontrakt gælder: brug én `organizational_units`-tabel. Konflikten er rettet i den konsoliderede arkitektur. Opret ikke `programs`- eller `projects`-tabeller. |
| `CP-02` | Arkitekturen angiver PostgreSQL RLS som defense-in-depth, mens SQL-baselinen nu indeholder RLS-policies og `ENABLE/FORCE ROW LEVEL SECURITY`; kravspecifikationen beskriver RLS som en mulig senere forstærkning. | RLS er nu eksplicit tilføjet i SQL v2. Verificér databaseprivilegier, SECURITY DEFINER-funktioner, view-adgang og negative cross-tenant-tests i PostgreSQL før produktion. Ejer: Produktejer / Tech Lead. Frist: før Fase 12 (Release og drift). |
| `CP-03` | OpenAPI bruger `If-Match` og eksponerer `version` på mutérbare ressourcer, men SQL v2 har `row_version` på mutable tenant-entiteter og BEFORE UPDATE-triggers. | SQL v2 giver monoton `row_version`; API skal lave atomisk CAS-opdatering med `WHERE row_version = expected`, kontrollere affected rows og følge OpenAPI-fejlkontrakten. Test samtidige opdateringer. |
| `CP-04` | UDGÅET: Historisk løst i kontraktrevisionen 2026-12-03; ID'et genbruges ikke. | Ingen implementeringsregel. Lukket ved `CR-2026-12-12-fase0-closure`. |
| `CP-05` | Arkitekturfilnavnet er nu normaliseret; `operationId`-navne er fortsat kontraktstyrede. | Bevar dem uændret i kodegenerationen. Omdøbning er en særskilt kontraktændring, ikke refaktorering i en featurefase. |

---

## 5. Repository- og afhængighedsstruktur

Følgende struktur skal etableres og bevares:

```text
/
├── docs/
│   ├── 01-requirements.md
│   ├── 02-database-schema.sql
│   ├── 03-architecture.md
│   ├── 04-api-spec.yaml
│   ├── 05-ux-spec.md
│   ├── 06-implementation-guide.md
│   ├── adr/
│   └── change-requests/
├── backend/
│   ├── pyproject.toml
│   ├── alembic.ini
│   ├── app/
│   │   ├── main.py
│   │   ├── api/
│   │   │   ├── dependencies.py
│   │   │   ├── problem.py
│   │   │   └── v1/
│   │   ├── core/
│   │   ├── domain/
│   │   ├── application/
│   │   ├── infrastructure/

│   ├── migrations/
│   └── tests/
│       ├── unit/
│       ├── integration/
│       ├── security/
│       └── contract/
├── frontend/
│   ├── src/
│   │   ├── app/
│   │   ├── api/generated/
│   │   ├── auth/
│   │   ├── contexts/
│   │   ├── features/
│   │   ├── components/
│   │   ├── i18n/da/
│   │   ├── i18n/en/
│   │   └── test/
│   └── package.json
├── infra/
│   └── bicep/
└── scripts/
    ├── verify-contracts.*
    └── verify-drift.*
```

Regler:

- FastAPI-routere er tynde: parse/validate, kald application service, map response.
- SQLAlchemy må ikke anvendes direkte fra routere.
- Autorisation, tenantkontekst, audit og transaktioner centraliseres.
- Genereret API-klient ligger isoleret og må ikke håndredigeres.
- Alembic er den eneste mekanisme til schemaændring efter baseline.
- Enhver migration skal kunne etableres fra en tom PostgreSQL 15+-database.
- Miljøkonfiguration ligger uden secrets i repository.

---

## 6. Implementeringsstrategi

Udviklingen udføres som kontrollerede vertikale snit. Hver fase skal levere database/ORM, application service, API, frontend og tests, hvor elementerne er relevante. En fase må ikke erklæres færdig med tomme handlers, hardkodede succesresponser eller mockdata, der skjuler manglende backendfunktionalitet.

### Fase 0 – Kontraktfrysning og afklaringer

**Formål:** Gøre baseline implementerbar uden skjulte antagelser.

**Skal leveres:**

- Kopi af de seks dokumenter under `docs/`.
- Automatisk hashkontrol mod kildemanifestet.
- OpenAPI lint/parse og kontrol af unikke `operationId`-værdier.
- Et kontraktregister med `CP-01`–`CP-05`.
- Godkendt løsning på `CP-03` før muterende endpoints.
- Beslutningsfrist og ansvarlig for `CP-02`.

**Exit-kriterier:** Ingen ukendt kontraktkonflikt; alle kendte punkter har ejer, status og blokering. Ingen produktionskode er endnu genereret ud fra uafklarede antagelser.

### Fase 1 – Projektfundament, CI og kontraktskelet

**Omfang:** Repository, builds, lint, testskeletter, health endpoints, fejlmodel og frontend app-shell.

**API:** `getLiveness`, `getReadiness`; fælles RFC 9457-problemrespons; korrelations-ID.

**Frontend:** Routing-skelet, loading/error/forbidden/not-found states, i18n-struktur og design tokens uden hardkodede risikofarver.

**Kontrol:**

- Ruff, Black check, mypy, ESLint og frontend-tests kører i CI.
- OpenAPI-klient kan genereres reproducerbart.
- Ingen forretningsdata eller midlertidig lokal password-login.
- Images kan bygges som non-root.

### Fase 2 – Databasebaseline og persistence

**Omfang:** Opret første Alembic-baseline ud fra `02-database-schema.sql`; SQLAlchemy-modeller, session, transaktioner og repositories.

**Skal leveres:**

- Migration fra tom PostgreSQL 15+.
- Integrationstest af centrale constraints og triggers.
- Tenantkontekst med `SET LOCAL` kun inde i eksplicit transaktion.

**Kontrol:**

- Ingen generiske JSON-erstatninger.
- Ingen ORM-relation kan omgå tenant-FK'er.
- Uforanderlige rækker kan ikke opdateres eller slettes.
- Risk ID-sekvens er concurrency-testet.
- Upgrade skal kunne køres på en tom database; en destruktiv ændring kræver expand/migrate/contract.

### Fase 3 – Identitet, tenantkontekst og autorisationskerne

**API:** `getMe`, `updateMyPreferences`, `getTenant`, `updateTenant` i det omfang `CP-03` er løst.

**UX:** `UX-001` login/callback, `UX-002` tenantvalg, fælles app-shell og sprogskift.

**Skal leveres:**

- MSAL i SPA og validering af Entra access token i FastAPI.
- Stabil identitetsmatch på Entra tenant-ID + `oid`; ikke e-mail/UPN.
- Request context med bruger, tenant, roller og memberships.
- Central policy-engine og tenant-scopede repositories.
- Rydning af tenantfølsom frontendcache ved tenantskift og logout.

**Exit-kriterier:** Negative tests med manipuleret header, URL og UUID giver ingen cross-tenant-data. Frontendskjulning er ikke eneste kontrol.

### Fase 4 – Organisation, medlemmer og administration

**API:** Tenantmedlemmer, programmer, projekter og enhedsmedlemmer.

**UX:** `UX-003`, `UX-017`, `UX-018` og relevante dele af opsætningsguiden.

**Datamodel:** `users`, `tenant_user_roles`, `organizational_units`, `unit_memberships`.

**Regler:**

- Kun tenantadministrator opretter program/projekt.
- Projektets programrelation er valgfri.
- Enhedskoder er unikke pr. tenant.
- Der er kun `TENANT_ADMIN`, `UNIT_ADMIN` og `USER`; ingen Viewer.
- Program og projekt er API-visninger over `organizational_units`, ikke separate tabeller.

**Exit-kriterier:** Rolle- og medlemskabsændringer auditlogges; fjernet medlemskab afskærer straks adgang; en bruger kan have forskellige roller i forskellige enheder.

### Fase 5 – Kataloger og risikomatrice

**API:** Tenant- og enheds-Risk Objectives, kategorier, tenantmatrix og effektiv enhedsmatrix.

**UX:** `UX-019`, `UX-020`, `UX-021` og relevante dele af `UX-022`.

**Datamodel:** Katalogtabeller, `matrix_configurations`, `matrix_versions`, labels og 25 matrixceller.

**Regler:**

- Anvendte katalogelementer deaktiveres; de slettes ikke.
- Lokale kategorier kan have en overordnet tenantkategori.
- Enheder arver tenantmatrix dynamisk, indtil en fuld lokal kopi oprettes.
- Publicering opretter en ny uforanderlig version med præcis 25 celler og 10 labels.
- Farver kommer fra data, aldrig scoreintervaller i frontend eller backend.

**Exit-kriterier:** Matricetest for alle 25 celler; gammel vurderingsfarve ændres ikke, når en ny matrix publiceres.

### Fase 6 – Risikokladde, kernefelter, vurdering og livscyklus

**API:** Egne risici, opret kladde, hent/redigér risiko, gem/hent vurdering, aktivér, statusændring, luk, genåbn, soft-delete og gendan.

**UX:** `UX-005`, `UX-007`, `UX-008`, `UX-009`, `UX-013` og `UX-016`.

**Datamodel:** `unit_risk_counters`, `risks`, status-/ejerskabshistorik, assessment drafts, assessments og assessment values.

**Regler:**

- Kladde får straks UUID og permanent Risk ID.
- Kladde kræver kun titel, foreløbig Risk Event og ejerenhed.
- Aktivering er atomisk og kræver Objective, event, cause, consequence, kategori samt Inherent og Residual.
- En vurdering gemmes som ny uforanderlig version med score, zonesnapshot og matrixversion.
- Lukning kræver begrundelse; genåbning sætter `OPEN`.
- Gendannelse bevarer status og alle relationer.

**Exit-kriterier:** Alle livscyklus- og immutability-tests består; samtidige kladdeoprettelser får forskellige Risk ID'er; dashboard-/rapportqueries kan ikke se kladder eller soft-deletede risici.

### Fase 7 – Tværgående risici, handlinger, opfølgning og dokumentlinks

**API:** Risikolinks, tilknyttede risici, handlinger, opfølgningsposter og dokumentlinks; ejerskifte.

**UX:** `UX-006`, `UX-010`, `UX-011`, `UX-012` samt ejer-/tilknyttet-kontekst i `UX-008` og `UX-009`.

**Regler:**

- Ejerenheden styrer fælles data og fælles handlinger.
- Tilknyttet enhed har fuld læseadgang, men kan kun ændre egen vurdering og lokale handlinger.
- Manglende lokal vurdering vises som »Ikke vurderet / Not assessed«; ejerens vurdering kopieres ikke.
- Ejerskifte bevarer UUID, Risk ID og historik, men kræver gyldigt Objective og kategori for ny ejer.
- Dokumentlinks valideres som URL'er; backend henter ikke indholdet.
- Target Risk skal referere til mindst én handling for samme risiko.

**Exit-kriterier:** Tilknyttet risiko tælles kun hos ejeren; negative policy-tests dækker læse-/skriveforskellen; handlinger ændrer aldrig vurderinger automatisk.

### Fase 8 – Register, dashboard, historik og auditvisning

**API:** Dashboard summary/matrix, registerqueries, papirkurv og audit events.

**UX:** `UX-004`, færdiggørelse af `UX-005`, `UX-006`, `UX-013`, `UX-016` og `UX-024`.

**Regler:**

- Dashboard tæller kun ejede, aktiverede, ikke-slettede risici.
- Lukkede risici medtages i statusfordeling, ikke i aktiv matrix/farvefordeling.
- Target-visning udelader risici uden Target Risk og forklarer dette.
- Aktuel farve beregnes mod gældende matrix uden at overskrive historisk snapshot.
- Serversidepagination, søgning og allowlistet sortering anvendes; browseren må ikke hente 5.000 risici for lokal filtrering.

**Exit-kriterier:** p95-mål kan måles; read models giver ingen dobbelttælling; auditvisning viser ikke secrets eller rå tekniske fejl.

### Fase 9 – Excel-import

**Omfang:** Valideret synkron preview, lokal katalogmatching, dubletkontrol og atomisk import af risici og handlinger.

**UX:** `UX-014`.

**Skal leveres:**

- Standardiseret workbook med arkene Risks og Mitigating Actions.
- MIME-, størrelses-, makro- og ZIP-bombekontrol.
- Case-insensitiv trimmet katalogmatching.
- Ukendte værdier kan efter preview oprettes lokalt; tenantkatalog kræver tenantadministrator.
- Hashbaseret dubletadvarsel pr. enhed; genimport opretter nye poster og opdaterer aldrig eksisterende risici.
- Confirm udfører hele batchen atomisk.

### Fase 10 – PDF- og PowerPoint-rapportering

**Omfang:** Synkron generering af brandet PDF og redigerbar PowerPoint uden brugerdefinerede filtre.

**UX:** `UX-015` og `UX-023`.

**Regler:**

- Omfanget er alle aktiverede, ikke-slettede, ejede risici i valgt enhed; ingen rapportfiltre.
- PDF og PPTX bruger samme datasnapshot og informationsstruktur.
- Kladder udelades; lukkede risici medtages.
- Langt indhold fortsætter på ekstra sider/slides uden forkortelse.
- Tenantnavn, logo og primærfarve anvendes ensartet.

### Fase 11 – UX-komplettering, lokalisering og tilgængelighed

**Omfang:** Alle resterende tilstande og flows på `UX-001`–`UX-024` samt `UX-A01`–`UX-A40`.

**Skal leveres:**

- Dansk og engelsk i separate ressourcefiler.
- Loading, empty, error, forbidden, not-found, validation og concurrency state på alle relevante skærme.
- Tastaturnavigation og WCAG 2.2 AA for centrale flows.
- Responsivt layout og matrix, som kan forstås uden farve alene.
- Cache-invalidation i overensstemmelse med UX-specifikationen.
- Tenantens opsætningsguide (`UX-022`, route `/onboarding`, menupunkt »Opsætningsguide« i 05 §4.3) inkl. `completeTenantOnboarding`. Guiden genbruger Fase 5's katalog- og matrixeditorer (F5-11, `CR-2026-12-12-fase5-catalogs-matrix`).

**Exit-kriterier:** Ingen hardkodede labels i komponenter; brugerindtastet tekst oversættes ikke; alle centrale flows kan gennemføres med tastatur.

### Fase 12 – Sikkerhed, performance, drift og release

**Omfang:** Hardening, observability, Azure-infrastruktur, backup/restore og produktionskontrol.

**Skal leveres:**

- Rate limits, CORS allowlist, CSP og øvrige sikkerhedsheaders.
- Key Vault/managed identity og ingen secrets i repository.
- SAST, dependency- og container scanning samt SBOM.
- Bicep til separate dev-, test- og prodmiljøer.
- Load tests med op til de aftalte kapaciteter.
- Afklaring og gennemførelse af `CP-02`.
- GDPR-anonymisering af tenantbruger (`anonymizeTenantUser`, UX-018) inkl. `user_anonymization_events` og audit (F4-06, `CR-2026-12-12-fase4-organization`).

**Exit-kriterier:** Dashboard p95 ≤ 3 sekunder; register p95 ≤ 2 sekunder; åbning/gemning p95 ≤ 2 sekunder ved realistiske data. Samme image digest kan promoveres til SaaS og dedikeret installation via konfiguration.

### Fase 12b – Leverandørstyret tenantprovisionering (ONB-007)

**Omfang:** `CR-2026-12-14-onb007-tenant-provisioning` (F12-13). Oprettelse af en SaaS- eller dedikeret tenant og dens første virksomhedsadministrator uden HTTP-flade.

**Skal leveres:**

- Operatørkommandoen `python -m app.provisioning provision-tenant` i backend-imaget. Den kører med runtime-rollen under FORCE RLS og bruger resolver-rollen til idempotensopslag.
- Tenant, profil og TENANT_ADMIN-rolle oprettes i én transaktion. Audit `tenant.provisioned` og `tenant_member.created` skrives i samme transaktion.
- `template_version_id` fastlåses til den seneste publicerede produktskabelon.
- Dedikeret tilstand (`--dedicated-entra-client-id`, IAM-015).
- Container Apps Job `job-risk-<env>-provision` (Bicep) med samme image digest og managed identity. Onboardingproceduren står i runbooken.

**Exit-kriterier:** En leverandør kan provisionere en tenant, og administratoren får `getMe` med TENANT_ADMIN og opsætningsguiden. Genkørsel er idempotent. Konflikter efterlader ingen delvise rækker. Gate A–E er bestået.

---

## 7. Kodegeneratorens arbejdsprotokol

### 7.1 Obligatorisk input før hver fase

Kodegeneratoren skal modtage:

- alle seks dokumenter;
- nummer og navn på den ene fase, der skal implementeres;
- listen over tilladte mapper/filer;
- fasens accepterede kontraktændringer og ADR'er;
- fasens exit-kriterier;
- kendte åbne punkter, der ikke må løses i denne kørsel.

### 7.2 Obligatorisk svar før kodeændringer

Generatoren skal først levere en kort implementeringsplan med:

1. berørte krav-ID'er, UX-ID'er og OpenAPI-`operationId`-værdier;
2. berørte tabeller, constraints, triggers og migrations;
3. filer, der forventes oprettet eller ændret;
4. transaktions- og autorisationsgrænser;
5. planlagte tests;
6. eventuelle konflikter eller `TODO-CONTRACT`-punkter.

Hvis planen ændrer SQL, OpenAPI, arkitektur eller MVP-scope uden en godkendt change request, skal den afvises.

### 7.3 Regler under implementering

Kodegeneratoren skal:

- implementere kun den valgte fase;
- genbruge fælles auth-, tenant-, policy-, audit- og fejlkomponenter;
- skrive tests samtidig med koden;
- bruge OpenAPI-genererede typer og klientfunktioner;
- mappe databasefejl til stabile domænefejl uden at lække SQL;
- oprette audit i samme transaktion som forretningsændringen;

- bevare uforanderlig historik;
- markere reelle kontrakthuller som `TODO-CONTRACT: <ID>` og stoppe den berørte del.

Kodegeneratoren må ikke:

- ændre de seks dokumenter som bivirkning af featurekode;
- redigere en allerede anvendt migration;
- opfinde tabeller, kolonner, endpoints, felter, statusser, roller eller regler;
- erstatte PostgreSQL med en anden database eller SharePoint-lister;
- lægge forretningsregler alene i React;
- stole på værdier beregnet eller autoriseret af klienten;
- fjerne constraints eller triggers for at få en test til at passere;
- lave fysisk sletning af risici, historik eller audit;
- overskrive gemte vurderinger;

- tilføje funktioner uden for MVP som »praktisk forbedring«.

### 7.4 Obligatorisk afslutningsrapport

Efter implementeringen skal generatoren levere:

- præcis liste over ændrede filer;
- migrations- og kontraktændringer;
- testresultater og ikke-kørte tests;
- afvigelser fra planen;
- åbne `TODO-CONTRACT`-punkter;
- bekræftelse på, at hashbeskyttede dokumenter ikke er ændret;
- rollback-/recovery-instruktion for fasen.

---

## 8. Standardprompt til kodegeneratoren

Følgende skabelon skal anvendes og udfyldes for én fase ad gangen:

```text
Du implementerer kun fase <FASE-ID OG NAVN> i Risk Management MVP.

AUTORITATIVT INPUT
- docs/01-requirements.md
- docs/02-database-schema.sql
- docs/03-architecture.md
- docs/04-api-spec.yaml
- docs/05-ux-spec.md
- docs/06-implementation-guide.md
- Godkendte ADR/change requests: <LISTE ELLER INGEN>

KONTRAKTREGEL
Læs alle dokumenterne. Krav styrer forretningsscope, SQL styrer fysisk datamodel,
arkitektur styrer teknologistak og sikkerhed, OpenAPI styrer HTTP-kontrakten,
og UX-specifikationen styrer skærme og interaktion. Ved konflikt: stop den berørte
del og opret TODO-CONTRACT med præcise referencer. Opfind ikke en løsning.

FASEOMFANG
<INDSÆT FASENS OMFANG, API-OPERATIONER, UX-ID'ER OG DATAMODELOBJEKTER>

TILLADTE ÆNDRINGER
<MAPPE-/FILLISTE>

FORBUDT
- Ingen ændring af arkitektur, datamodel, OpenAPI, enums eller scope uden godkendt change request.
- Ingen nye endpoints, statusser, roller eller tabeller.
- Ingen implementering af senere faser.
- Ingen hardkodning af tenant, enhed, matrixfarver, scoreintervaller, roller eller kataloger.

ARBEJDSFORM
1. Returnér først en plan med sporbarhed, filer, migrationer, policies og tests.
2. Implementér først efter at planen er accepteret.
3. Skriv kode og tests sammen.
4. Kør fasens kvalitetsporte.
5. Returnér afslutningsrapporten fra afsnit 7.4.

EXIT-KRITERIER
<INDSÆT FASENS EXIT-KRITERIER>
```

Hvis værktøjet ikke understøtter et separat plangodkendelsestrin, skal samme prompt kræve, at planen skrives til en fil i `docs/change-requests/` før kodeændringer. Enhver afvigelse skal derefter behandles som en ny change request.

---

## 9. Kvalitetsporte

### Gate A – Dokument- og kontraktintegritet

- [ ] De seks dokumenter findes med forventede filnavne.
- [ ] SHA-256 matcher baseline eller en godkendt ændringsanmodning.
- [ ] OpenAPI kan parses og lintes.
- [ ] Alle `operationId`-værdier er entydige.
- [ ] Alle `$ref`-referencer kan opløses.
- [ ] Ingen ukendt route, enum eller status findes i kode.
- [ ] Kontraktregisteret indeholder status for `CP-01`–`CP-05`.

### Gate B – Database og migration

- [ ] Alembic upgrade etablerer en tom PostgreSQL 15+-database.
- [ ] ORM og migration matcher godkendt SQL-model.
- [ ] Tenant-FK'er og same-tenant constraints er testet negativt.
- [ ] Publiceret matrix og gemte vurderinger er uforanderlige.
- [ ] Matrixpublicering kræver 25 celler og 10 labels.
- [ ] Risk ID er unikt og concurrency-sikkert.
- [ ] Soft delete bevarer relationer og historik.
- [ ] Ingen tidligere anvendt migration er redigeret.

### Gate C – Backend og API

- [ ] Implementerede routes matcher OpenAPI path, metode, payload og statuskode.
- [ ] Contract tests validerer request og response.
- [ ] FastAPI-routere indeholder ikke direkte ORM-adgang.
- [ ] Policies kontrollerer tenant, enhed og objekt.
- [ ] Audit skrives server-side i samme transaktion.
- [ ] Fejl returneres som standardiseret problem response.
- [ ] `If-Match` håndhæves efter den godkendte concurrency-model.
- [ ] Ingen historisk vurdering eller auditpost kan ændres gennem API'et.

### Gate D – Frontend og UX

- [ ] Klient og typer er genereret fra OpenAPI.
- [ ] Ingen parallelle domænemodeller eller alternative routes.
- [ ] Loading, empty, error, forbidden, not-found og conflict er håndteret.
- [ ] Tenant-/enhedsskift rydder eller invaliderer korrekt cache.
- [ ] Egne og tilknyttede risici blandes ikke.
- [ ] Matrixfarve kommer fra API/data og ledsages af tekst/ikon.
- [ ] Dansk og engelsk er ressourcebaseret.
- [ ] Centrale flows er tastaturbetjente og opfylder WCAG 2.2 AA.

### Gate E – Sikkerhed

- [ ] Access token valideres for signatur, issuer, audience, expiry og tilladte algoritmer.
- [ ] E-mail/UPN bruges ikke som stabil identitetsnøgle.
- [ ] Cross-tenant-tests manipulerer headers, paths og alle relevante UUID'er.
- [ ] Tokens, secrets og risikobeskrivelser findes ikke i logs.
- [ ] Dokumentlinks hentes ikke af backend.
- [ ] Uploadvalidering beskytter mod for store filer, makroer og ZIP bombs.
- [ ] Dependency-, SAST- og containerscanning er bestået eller afvigelser godkendt.

### Gate F – Release og drift
- [ ] Performancekrav er målt med realistiske data.
- [ ] Backup/restore er testet.
- [ ] Samme image digest promoveres mellem miljøer.
- [ ] Der er ingen uløste produktionsblokkere, herunder `CP-02`.

---

## 10. Minimumstestpakke

Følgende testfamilier er obligatoriske:

| Testfamilie | Minimumsdækning |
|---|---|
| Domæne-unit tests | Aktivering, status, luk/genåbn, score, Target, katalogscope, ejerskifte, soft delete og restore |
| Policy-tests | Tenantadmin, enhedsadmin, bruger, ejer- og tilknyttet-kontekst samt manglende medlemskab |
| Databaseintegration | Same-tenant FK, 25 matrixceller, Risk ID-concurrency, immutability, append-only og triggers |
| OpenAPI contract | Alle implementerede operationer, responses, problem responses og enums |

| Frontendkomponenter | Formularvalidering, states, rettighedsgates, cache-invalidation, i18n og tilgængelighed |
| End-to-end | UX-flow 8.1–8.10 og relevante `UX-A01`–`UX-A40` |
| Import | Preview, katalogmatching, dubletadvarsel, atomisk rollback, retry og 1.000 risici + handlinger |
| Rapport | Samme risikosæt i PDF/PPTX, branding, lukkede risici og fortsættelsessider/-slides |
| Performance | Dashboard, register og risikoåbning/gemning ved realistisk kapacitet |

Testdata skal som minimum omfatte to tenants med overlappende navne og koder, flere programmer/projekter, en tværgående risiko, en lukket risiko, en soft-deletet risiko, en risiko uden Target, en risiko med langt indhold samt deaktiverede/anonymiserede brugere. Dette er nødvendigt for at opdage implicitte antagelser og informationslækage.

---

## 11. Ændringskontrol

### 11.1 Hvornår kræves en change request?

En change request er obligatorisk ved ændring af:

- MVP-scope eller en forretningsregel;
- tabel, kolonne, type, constraint, trigger, view eller seeddata;
- OpenAPI path, metode, `operationId`, schema, enum eller statuskode;
- teknologistak, komponentgrænse, autentifikation, autorisation eller tenantmodel;
- UX-flow, obligatorisk felt, rolle eller adgangsadfærd;

### 11.2 Minimumsindhold

```text
CR-ID:
Titel:
Baggrund:
Berørte krav-ID'er:
Berørte SQL-objekter:
Berørte OpenAPI-operationer/schemas:
Berørte UX-ID'er:
Sikkerheds- og tenantkonsekvens:
Datamigration og rollback:
Testændringer:
Dokumenter der opdateres:
Godkendt af / dato:
```

### 11.3 Rækkefølge for en godkendt kontraktændring

1. Opdatér forretningskrav, hvis adfærden ændres.
2. Opdatér SQL-målmodel og opret en ny Alembic-migration.
3. Opdatér arkitekturen, hvis komponenter eller sikkerhed påvirkes.
4. Opdatér OpenAPI-kontrakten.
5. Regenerér klient og typer.
6. Opdatér UX-specifikationen.
7. Opdatér denne vejledning, hvis rækkefølge eller gates ændres.
8. Opdatér tests og traceability.
9. Genberegn hashes og godkend den nye baseline.

Dokumenter og kode skal ikke være permanent ude af sync mellem branches. En kontraktændring landes atomisk eller i en kort, eksplicit styret sekvens, hvor inkompatibel kode ikke promoveres.

---

## 12. Driftkontrol og nyttige verifikationer

Følgende kommandoer er eksempler og skal tilpasses repositoryets scripts uden at ændre deres formål:

```bash
# Kontrollér dokumentdrift
sha256sum docs/01-requirements.md \
  docs/02-database-schema.sql \
  "docs/03-architecture.md" \
  docs/04-api-spec.yaml \
  docs/05-ux-spec.md

# OpenAPI
npx @redocly/cli lint docs/04-api-spec.yaml

# Backend
ruff check backend
black --check backend
mypy backend/app
pytest backend/tests

# Database fra tom PostgreSQL 15+
alembic -c backend/alembic.ini upgrade head

# Leverandørprovisionering af ny tenant (Fase 12b; se docs/operations/runbook.md §3.4)
python -m app.provisioning provision-tenant --help

# Frontend
npm --prefix frontend ci
npm --prefix frontend run lint
npm --prefix frontend run test
npm --prefix frontend run build
```

CI skal fejle ved dokumentdrift, ugyldig OpenAPI, manglende migration, contract test-fejl eller cross-tenant-testfejl. En generator må ikke deaktivere en gate for at fuldføre en fase.

---

## 13. Stopbetingelser

Arbejdet skal stoppes for den berørte funktion, hvis:

- en nødvendig regel ikke findes i kilderne;
- SQL og OpenAPI kræver inkompatible data;
- UX kræver en operation, som OpenAPI ikke tilbyder;
- en OpenAPI-response ikke kan produceres fra den godkendte datamodel;
- en migration kræver datatab uden godkendt plan;
- tenantisolering ikke kan bevises med negative tests;
- historik eller audit kun kan implementeres ved mutation af eksisterende rækker;
- synkron import eller eksport ikke kan gennemføres inden for de aftalte tids- og størrelsesgrænser;
- en foreslået rettelse ændrer scope, rollemodel eller statusværdier;
- kodegeneratoren vil ændre dokumenterne for at få sin egen implementering til at passe.

Ved stop oprettes et `TODO-CONTRACT` med konkret reference og konsekvens. Øvrige uafhængige dele af fasen kan fortsætte, men fasen kan ikke godkendes, før blokeringen er løst eller eksplicit flyttet af produktejer.

---

## 14. Samlet Definition of Done

Risk Management MVP er først implementeret, når:

- alle relevante krav-ID'er og `UX-A01`–`UX-A40` er sporbare til kode og automatiserede tests;
- alle aftalte `UX-001`–`UX-024`-skærme er implementeret mod den typed OpenAPI-klient;
- alle 78 OpenAPI-operationer enten er implementeret eller eksplicit markeret uden for en godkendt delleverance;
- databasen kan etableres reproducerbart fra tom PostgreSQL 15+ via Alembic;
- der ikke er utilsigtet drift fra den godkendte SQL-, OpenAPI- eller arkitekturbaseline;
- cross-tenant-, autorisations- og immutability-tests består;

- dansk/engelsk, WCAG 2.2 AA og performancekrav er verificeret;

- `CP-01`–`CP-05` er lukket eller formelt accepteret med ejer og plan;
- der ikke findes åbne, implicitte produktantagelser i koden.

Den vigtigste kvalitetsregel er: **Hvis en ændring ikke kan spores til et godkendt krav, en godkendt kontrakt eller en godkendt change request, skal den ikke implementeres.**


- Import-preview returnerer `200 ImportPreview`; importbekræftelse returnerer `200 ImportResult` efter én atomisk transaktion.
- PDF/PPTX returneres direkte fra `POST /units/{unitType}/{unitId}/reports` som binær HTTP-download med korrekt Content-Type og Content-Disposition.

- Implementer begrænsninger, timeouts, cancellation-/rollback-håndtering og negative tests.
- Fremtidig async processing kræver eksplicit ny designbeslutning og migration.


### Kodegeneratorregel: Synkron MVP
FastAPI håndterer import-preview, atomisk bekræftelse og PDF/PPTX-eksport direkte i HTTP-requesten. Ingen separat proces, message broker, queue, jobtabeller, jobstatus-endpoints eller polling. Respekter timeout, størrelse, hukommelse og rollback. Se `04-api-spec.yaml`.

## Contract revision gate CR-2026-12-03
- Do not generate code before checking database/API contracts for row_version, unit membership active state, unit description, link UUID, tenant roles and staged import rows.
- GET /me identity bootstrap must use restricted resolver and must not bypass RLS through general-purpose credentials.
- Implement and test assessment draft CRUD, onboarding completion, anonymization, dashboard due lists, and linked-unit assessment flows.
- No background worker, message queue, outbox or job polling in MVP.
- Run PostgreSQL 15+ execution tests and negative tenant/authorization tests before declaring implementation-ready.

## Kontraktremediering 2026-12-03
- Nye og eksisterende POST-mutationer kræver `Idempotency-Key`; draft PUT/DELETE kræver `If-Match`; linked assessment gemmes som POST/201.
- `import_batches.expires_at` kontrolleres ved bekræftelse.
- Risk `lastAssessedAt` afledes af seneste gemte assessment.
- Tenantless `GET /me` kræver isoleret identity-definer rolle med BYPASSRLS og begrænset EXECUTE; test før implementering.
- Unit code er immutable; genåbning giver altid Open. Audit kun company-admin i MVP.
