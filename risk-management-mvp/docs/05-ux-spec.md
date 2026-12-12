# UX-specifikation – Risk Management MVP

**Fil:** `05-ux-spec.md`  
**Dokumentstatus:** Implementeringsklar UX-specifikation  
**Målgruppe:** Lovable eller anden kodegenerator, frontendudviklere, backendudviklere, testere og produktejer  
**Sprog:** Dansk som dokumentationssprog; brugergrænsefladen skal understøtte dansk og engelsk  
**Teknisk kontekst:** React + TypeScript-frontend, Python 3.12/FastAPI-backend og PostgreSQL 15+  

---

## 1. Formål og kildehierarki

Dokumentet beskriver informationsarkitektur, navigation, skærmbilleder, formularer, brugerflows, tilstande, rettighedsafhængig adfærd og UX-acceptkriterier for Risk Management MVP.

Implementeringen skal læse dette dokument sammen med:

1. `01-requirements.md` – forretningskrav og acceptscenarier.
2. `02-database-schema.sql` – datatyper, relationer, constraints og datainvarianter.
3. `03-architecture.md` – teknisk arkitektur, sikkerhed og deployment.
4. `04-api-spec.yaml` – autoritativ kontrakt for routes, operationer, request-/response-schemas og fejlmodeller.
5. `05-ux-spec.md` – visning, interaktion og brugerflows.

Ved konflikt gælder følgende:

- Backendautorisation, tenantisolering og datainvarianter må aldrig udledes af UX'en; de håndhæves efter arkitektur, API og database.
- `04-api-spec.yaml` er autoritativ for endpoint-paths, `operationId`, schemas, enum-værdier og HTTP-statuskoder. Frontenden må ikke opfinde alternative routes eller payloads.
- Denne specifikation er autoritativ for skærmstruktur og brugerinteraktion, når den ikke strider mod de øvrige dokumenter.
- Kodegeneratoren må ikke udfylde manglende forretningsregler med egne antagelser.

---

## 2. Ikke-forhandlingsbare produktregler

1. Brugeren autentificeres med Microsoft Entra ID.
2. Alle forretningsdata er tenantafgrænsede. En tenant må aldrig kunne ses eller udledes fra en anden tenant.
3. Brugeren arbejder altid i én aktiv tenant og én valgt organisatorisk enhed ad gangen.
4. En organisatorisk enhed er et program eller et projekt. Programmer og projekter kan eksistere uafhængigt; et projekt kan valgfrit være tilknyttet et program.
5. Dashboard og standardrapportering viser kun risici, som den valgte enhed ejer. Et program aggregerer ikke automatisk risici fra tilknyttede projekter i MVP'en.
6. Risikoregisteret har særskilte visninger for **Egne risici** og **Tilknyttede risici**.
7. En risiko har præcis én ansvarlig enhed og kan være tilknyttet flere andre enheder.
8. Kladder tildeles straks permanent UUID og forretningsmæssigt Risk ID, men indgår ikke i dashboard, matrix eller rapporter.
9. En aktiv risiko har præcis ét Risk Objective og én risikokategori. Risikoansvarlig person er valgfri.
10. Score beregnes som `Probability × Impact`, hvor begge værdier er heltal fra 1 til 5. Farve bestemmes af den gældende 5×5-matrice, ikke af hårdkodede scoreintervaller.
11. Inherent Risk og Residual Risk er obligatoriske ved aktivering. Target Risk er valgfri.
12. Gemte vurderinger er uforanderlige. En rettelse opretter en ny vurderingsversion.
13. Statusmodellen for risici er `Draft`, `Open`, `Mitigating`, `Accepted` og `Closed`. Skift mellem aktive statusser er fleksibelt. Lukning kræver begrundelse.
14. Handlingsstatusser er `Not Started`, `In Progress`, `Completed` og `Cancelled`.
15. Gennemførelse af en handling ændrer aldrig automatisk Residual eller Target Risk.
16. Soft delete er ikke en risikostatus. Gendannelse bevarer status fra før sletning.
17. Lukkede risici vises i register, statusfordeling og rapporter, men ikke i den aktive risikomatrice eller aktive farvefordeling.
18. Der er ingen Viewer-rolle. Alle brugere med adgang til den ansvarlige enhed kan oprette, redigere, soft-delete og gendanne enhedens risici.
19. Administratorer styrer medlemskab. Brugere kan ikke selv tilmelde sig en enhed.
20. Dokumenter lagres ikke i applikationen. Der registreres kun eksterne links.
21. PDF- og PowerPoint-rapportering eksporterer alle aktiverede, ikke-slettede, ejede risici uden brugerdefinerede filtre. Kladder udelades.
22. Brugerindtastet indhold oversættes ikke automatisk.
23. Automatiske e-mail- eller Teams-påmindelser er ikke en del af MVP'en.
24. Inline-redigering i risikoregisteret er ikke tilladt; redigering foregår i detaljevisningen.

---

## 3. Brugere og rettigheder

### 3.1 Roller

| Rolle | Omfang | UX-adgang |
|---|---|---|
| Virksomhedsadministrator | Hele tenantens dataområde | Tenantopsætning, brugere, fælles kataloger, standardmatrix, branding samt oprettelse af programmer og projekter |
| Program-/projektadministrator | Én bestemt enhed | Enhedsmedlemmer, lokale kataloger, lokal matrix og alle almindelige risikofunktioner |
| Bruger | Én bestemt enhed | Oprette og vedligeholde risici, vurderinger, handlinger, opfølgningslog og dokumentlinks |

### 3.2 Rettighedsprincipper i brugergrænsefladen

- Skjul eller deaktivér kontroller, som brugeren ikke må anvende, men betragt aldrig dette som sikkerhed. API'et skal fortsat afvise uautoriserede kald.
- Hvis API'et afviser en handling med `403`, vises en klar adgangsfejl uden at afsløre data, som brugeren ikke må se.
- Hvis et medlemskab er fjernet, mens en side er åben, ryddes cache for den berørte enhed, og brugeren sendes til enhedsvalg.
- En tilknyttet enhed har fuld læseadgang til fælles risikobeskrivelse, fælles vurderinger, fælles handlinger, opfølgningslog, dokumentlinks og historiske vurderinger. Den kan kun redigere sin egen vurdering og sine egne lokale handlinger.
- En risiko, som er tilknyttet en enhed, men endnu ikke vurderet af enheden, vises som **Ikke vurderet / Not assessed** i den lokale vurderingskontekst.

### 3.3 Rettighedsmatrix

| Funktion | Virksomhedsadmin | Enhedsadmin | Bruger |
|---|---:|---:|---:|
| Opret program/projekt | Ja | Nej | Nej |
| Administrér tenantmedlemmer | Ja | Nej | Nej |
| Administrér enhedsmedlemmer | Ja | Ja | Nej |
| Redigér fælles tenantkataloger | Ja | Nej | Nej |
| Redigér lokale kataloger | Ja | Ja | Nej, undtagen oprettelse under import jf. importflow |
| Redigér standardmatrix | Ja | Nej | Nej |
| Opret/redigér lokal matrix | Ja | Ja | Nej |
| Opret og redigér enhedens egne risici | Ja | Ja | Ja |
| Soft-delete og gendan enhedens egne risici | Ja | Ja | Ja |
| Redigér tilknyttet risikos fælles data | Kun hvis medlem af ejeren | Kun hvis medlem af ejeren | Kun hvis medlem af ejeren |
| Opret lokal vurdering/handling på tilknyttet risiko | Ja | Ja | Ja |
| Se teknisk auditlog | Ja | Nej | Nej |

---

## 4. Informationsarkitektur og navigation

### 4.1 Global app-shell

Efter autentifikation består appen af:

- **Toplinje**
  - produktnavn/logo;
  - aktiv tenant;
  - aktivt program eller projekt;
  - sprogskifter `DA` / `EN`;
  - brugermenu med profil og log ud.
- **Venstre navigation** for den valgte enhed.
- **Indholdsområde** med sideoverskrift, brødkrummer, primær handling og eventuelle sekundære handlinger.
- **Global feedbackregion** for toastbeskeder og systemmeddelelser.

Tenant- og enhedsvalg skal være synlige som kontekst, ikke som skjulte filtre. Destruktive handlinger må altid nævne Risk ID eller enhedsnavn i bekræftelsen.

### 4.2 Primær navigation for en valgt enhed

1. **Dashboard**
2. **Risici**
   - Egne risici
   - Tilknyttede risici
3. **Import**
4. **Rapporter**
5. **Papirkurv**
6. **Enhedsadministration** – kun administratorer
   - Medlemmer
   - Risk Objectives
   - Risikokategorier
   - Risikomatrice

### 4.3 Tenantadministration

Virksomhedsadministratorer får desuden:

1. Programmer og projekter
2. Brugere og adgang
3. Fælles Risk Objectives
4. Fælles risikokategorier
5. Standardrisikomatrice
6. Rapportbranding
7. Opsætningsguide
8. Auditlog, hvis eksponeret i `04-api-spec.yaml`

### 4.4 Foreslået frontend-routing

Routes er frontendkonventioner. API-routes skal altid komme fra `04-api-spec.yaml`.

| Route | Skærm |
|---|---|
| `/auth/callback` | Entra callback/loading |
| `/select-tenant` | Tenantvalg |
| `/select-unit` | Program-/projektvalg |
| `/onboarding` | Tenantens opsætningsguide |
| `/u/:unitId/dashboard` | Dashboard |
| `/u/:unitId/risks?tab=owned` | Egne risici |
| `/u/:unitId/risks?tab=linked` | Tilknyttede risici |
| `/u/:unitId/risks/new` | Opret risikokladde |
| `/u/:unitId/risks/:riskUuid/:section?` | Risikodetalje |
| `/u/:unitId/imports/new` | Ny Excel-import |
| `/u/:unitId/imports/:batchId` | Importresultat |
| `/u/:unitId/reports` | Rapportgenerering og historik |
| `/u/:unitId/trash` | Papirkurv |
| `/u/:unitId/settings/:section?` | Enhedsadministration |
| `/admin/units` | Programmer og projekter |
| `/admin/users` | Tenantbrugere og medlemskaber |
| `/admin/catalogs/:type` | Fælles kataloger |
| `/admin/matrix` | Standardmatrix |
| `/admin/branding` | Rapportbranding |
| `/admin/audit` | Auditlog |

Direkte navigation til en route kræver, at tenant- og enhedskontekst valideres af API'et. Et ukendt eller utilgængeligt ID skal føre til en neutral 404/403-side uden datalækage.

---

## 5. Skærmoversigt

| ID | Skærm | Primær bruger | Primært formål |
|---|---|---|---|
| UX-001 | Login og callback | Alle | Sikker Entra ID-login |
| UX-002 | Tenantvalg | Brugere med flere tenantprofiler | Vælg isoleret virksomhedskontekst |
| UX-003 | Enhedsvalg | Alle | Vælg program eller projekt |
| UX-004 | Dashboard | Alle | Aktivt risikobillede for valgt enheds egne risici |
| UX-005 | Egne risici | Alle | Søg, sortér og åbn egne risici |
| UX-006 | Tilknyttede risici | Alle | Se eksponeringer ejet af andre enheder |
| UX-007 | Opret kladde | Alle | Hurtig oprettelse med permanent Risk ID |
| UX-008 | Risikodetalje – overblik | Alle | Se/redigér fælles risikodata |
| UX-009 | Risikodetalje – vurdering | Alle | Opret ny vurderingsversion |
| UX-010 | Risikodetalje – handlinger | Alle | Vedligehold fælles/lokale handlinger |
| UX-011 | Risikodetalje – opfølgning | Alle | Tilføj forretningsmæssige logposter |
| UX-012 | Risikodetalje – dokumenter | Alle | Vedligehold eksterne dokumentlinks |
| UX-013 | Risikodetalje – historik | Alle | Se vurderingshistorik, opfølgningslog og auditspor |
| UX-014 | Excel-import | Alle | Validér og importer risici og handlinger |
| UX-015 | Rapporter | Alle | Generér PDF eller PowerPoint |
| UX-016 | Papirkurv | Alle | Gendan soft-deletede risici |
| UX-017 | Programmer og projekter | Virksomhedsadmin | Opret og vedligehold enheder |
| UX-018 | Medlemmer og roller | Administrator | Administrér adgang |
| UX-019 | Risk Objectives | Administrator | Vedligehold fælles eller lokale objectives |
| UX-020 | Risikokategorier | Administrator | Vedligehold fælles eller lokale kategorier |
| UX-021 | Risikomatrice | Administrator | Administrér standard, lokal kopi og versioner |
| UX-022 | Onboarding | Virksomhedsadmin | Konfigurér ny tenant eller genåbn guide |
| UX-023 | Rapportbranding | Virksomhedsadmin | Logo og primærfarve |
| UX-024 | Auditlog | Administrator | Undersøg tekniske hændelser |

---

## 6. Fælles UX-mønstre

### 6.1 Sideheader

Alle funktionssider skal have:

- brødkrumme med tenant og enhed;
- entydig H1;
- kort hjælpetekst, når arbejdsopgaven ikke er selvforklarende;
- højst én visuelt dominerende primær handling;
- sekundære handlinger i knaprække eller overflow-menu.

### 6.2 Datatilstande

Alle datadrevne skærme skal implementere:

- **Initial loading:** skeleton, ikke tom tabel.
- **Refetch:** behold eksisterende indhold og vis diskret progressindikator.
- **Empty state:** forklar, hvorfor listen er tom, og vis relevant handling.
- **No search results:** behold søgefelt og giv mulighed for at rydde søgning.
- **Error:** vis brugerrettet tekst, korrelations-/request-ID hvis API'et leverer det, samt **Prøv igen**.
- **Forbidden:** neutral adgangsfejl uden oplysninger om den skjulte ressource.
- **Not found:** neutral 404 med link tilbage til registeret.

### 6.3 Formularadfærd

- Labels skal altid være synlige; placeholders må ikke erstatte labels.
- Obligatoriske felter markeres med tekst eller symbol og forklares samlet.
- Validering vises ved feltet og i et fejlresumé øverst efter mislykket submit.
- Ved navigation væk fra ændrede, ikke-gemte data vises en advarsel.
- Gemmeknapper deaktiveres under request og må ikke kunne dobbeltaktiveres.
- Success-toast må først vises efter bekræftet API-svar.
- Servervalidering mappes til felter, når fejlmodellen indeholder feltreferencer.
- Datoer indtastes med datovælger og tastaturunderstøttelse. API-format er ISO 8601; visning lokaliseres.
- Personvælgere må kun vise brugere, der er gyldige i den relevante tenant/enhed.

### 6.4 Dialoger

Brug dialog til korte, afgrænsede beslutninger:

- luk risiko;
- skift risikostatus;
- soft-delete;
- gendan;
- deaktiver katalogelement;
- bekræft import;
- bekræft ny matrixversion;
- advar om samtidige ændringer.

Brug fuld side eller sidepanel til længere formularer. Kritiske destruktive dialoger skal nævne objektets navn/Risk ID og konsekvensen.

### 6.5 Samtidige ændringer

Frontend skal anvende den concurrency-mekanisme, der er defineret i `04-api-spec.yaml`.

Ved konflikt:

1. Gem ikke automatisk oven i den nyere version.
2. Vis: **Data er ændret af en anden bruger.**
3. Tilbyd **Genindlæs seneste version**.
4. Bevar om muligt brugerens ikke-gemte tekst lokalt, så den kan kopieres.
5. Vurderingshistorik må aldrig opdateres; en ny vurdering gemmes som ny version.

### 6.6 Toasts og vedvarende meddelelser

- Toasts bruges til kort bekræftelse af vellykkede handlinger.

- Toasts skal også annonceres i en ARIA live-region.

---

## 7. Detaljerede skærmspecifikationer

## 7.1 UX-001 – Login og Entra callback

**Formål:** Autentificere brugeren uden lokale passwords.

**Indhold:**

- Produktlogo og navn.
- Knappen **Log ind med Microsoft**.
- Kort forklaring om organisationskonto.
- Neutral fejltilstand ved afvist login.

**Adfærd:**

1. Start Entra-login efter den konfiguration, der gælder for deploymentmodellen.
2. Vis en ikke-interaktiv loadingtilstand under callback.
3. Efter succes hentes brugerens tenantprofiler.
4. Ingen profiler: vis kontakt-administrator-meddelelse.
5. Én profil: fortsæt direkte til enhedsvalg eller senest gyldige enhed.
6. Flere profiler: gå til tenantvalg.

Lokale loginfelter, password-reset og selvregistrering må ikke genereres.

## 7.2 UX-002 – Tenantvalg

**Formål:** Vælge én isoleret virksomhedsprofil efter login.

**Layout:** Kortliste med tenantnavn, eventuelt logo og brugerens tenantrolle.

**Regler:**

- En bruger med adgang til flere virksomheder har separat brugerprofil og roller pr. tenant.
- Valg af tenant nulstiller enheds- og risikocache fra tidligere tenant.
- URL eller browserstorage må ikke være autoritativ for tenantadgang.

## 7.3 UX-003 – Enhedsvalg

**Formål:** Vælge program eller projekt, som resten af arbejdsgangen afgrænses til.

**Indhold:**

- Søgning på navn og kode.
- To sektioner eller tydelige badges for **Program** og **Projekt**.
- Projektkort viser eventuel programtilknytning.
- Brugerens rolle i enheden vises.
- Virksomhedsadministrator ser **Opret program eller projekt**.

Efter valg åbnes enhedens dashboard.

## 7.4 UX-004 – Dashboard

**Datagrundlag:** Kun den valgte enheds egne, aktiverede og ikke-slettede risici. Kladder udelades. Lukkede risici vises i statusfordelingen, men udelades fra aktiv matrix og aktiv farvefordeling.

**Layout, desktop:**

1. Header med enhedsnavn, type og seneste dataopdatering.
2. KPI-række:
   - aktive risici;
   - røde aktive risici;
   - overskredne revurderinger;
   - overskredne handlinger.
3. Stor interaktiv 5×5-risikomatrice.
4. Farvefordeling for aktive risici.
5. Risikostatusfordeling, inklusive Closed.
6. Handlingsstatus.
7. Lister over kommende/overskredne reviewdatoer og handlingsdeadlines.

**Matrixkontrol:**

- Segmented control: **Inherent**, **Residual** (standard), **Target**.
- Target-visningen udelader risici uden Target Risk og viser en forklarende note.
- Akser viser niveau 1–5 samt konfigurerede labels/beskrivelser.
- Hver celle bruger farve fra den gældende matrixversion.
- Cellen viser Risk ID'er ved få risici; ved mange vises antal og en listepopover/-drawer.
- Klik på Risk ID åbner detaljevisningen.
- Celler med samme farve skal fortsat kunne skelnes via score/koordinater; information må ikke formidles med farve alene.

**Dato-lister:**

- Sortér overskredne først, derefter nærmeste dato.
- Klik åbner risiko eller handling.
- Ingen automatisk notifikationsindstilling må vises i MVP'en.

## 7.5 UX-005 – Egne risici

**Headerhandlinger:**

- Primær: **Opret risiko**.
- Sekundær: **Importér Excel**.
- Sekundær: **Generér rapport**.

**Tabs:**

- **Egne risici** – aktiv.
- **Tilknyttede risici**.

**Tabelkolonner:**

1. Risk ID
2. Titel
3. Risk Objective
4. Kategori
5. Residual Risk – score og farve
6. Status
7. Risikoansvarlig
8. Næste revurdering
9. Rækkehandlinger

**Adfærd:**

- Fritekstsøgning søger via API i Risk ID, titel, Risk Event, Cause og Consequence.
- Kolonner kan sorteres via API-understøttet sortering.
- Kladder vises med tydeligt **Kladde**-badge og uden at efterligne en aktiv vurdering.
- Lukkede risici er synlige med **Lukket**-badge.
- Rækkeklik åbner detaljen; interaktive rækkehandlinger må ikke udløse rækkeklik.
- Ingen inline-redigering.
- Soft-deletede risici vises ikke.
- Hvis API'et paginerer, skal URL'en afspejle side/cursor og søgning i det omfang API-kontrakten tillader det.

**Rækkehandlinger:**

- Åbn.
- Redigér, hvis tilladt.
- Luk/genåbn afhængigt af status.
- Flyt til papirkurv.

## 7.6 UX-006 – Tilknyttede risici

**Formål:** Vise risici, som påvirker den valgte enhed, men ejes af en anden enhed.

**Tabelkolonner:**

1. Risk ID
2. Titel
3. Ansvarlig enhed
4. Fælles Residual Risk
5. Lokal vurdering – score/farve eller **Ikke vurderet**
6. Fælles status
7. Næste lokale revurdering

**Regler:**

- Risiciene må ikke tælles med i standarddashboardets tal.
- Brugeren har fuld læseadgang til det fælles indhold og historikken.
- Primær lokal handling er **Opret lokal vurdering** eller **Opdatér lokal vurdering**.
- Lokale handlinger kan oprettes og redigeres for den valgte enhed.
- Kontroller til redigering af fælles titel, objective, kategori, status og ejerskab skjules i tilknyttet kontekst.

## 7.7 UX-007 – Opret risikokladde

**Formål:** Oprette en risiko hurtigt og sikkert, før alle oplysninger er kendt.

**Felter:**

| Felt | Type | Krav |
|---|---|---|
| Titel | Enlinjet tekst | Obligatorisk |
| Foreløbig Risk Event | Flerlinjet tekst | Obligatorisk |
| Ansvarlig enhed | Låst kontekstvælger | Obligatorisk; standard er valgt enhed |

**Handlinger:**

- **Opret kladde** – primær.
- **Annuller** – tilbage til register.

**Efter succes:**

- Systemet viser det genererede Risk ID.
- Brugeren sendes til risikoens detaljevisning.
- Vis banner: **Kladde – udfyld de obligatoriske oplysninger og vurderinger for at aktivere risikoen.**

Risk ID må ikke genereres i browseren.

## 7.8 UX-008 – Risikodetalje: fælles shell og overblik

### Header

- Risk ID og titel.
- Badge for status.
- Badge for **Ejet af [enhed]** eller **Tilknyttet fra [enhed]**.
- Senest ændret dato og bruger, hvis API'et leverer det.
- Primær kontekstafhængig handling: **Aktivér risiko**, **Gem ændringer** eller **Opret lokal vurdering**.
- Overflow: skift status, luk/genåbn, overfør ejerskab, flyt til papirkurv.

### Sektioner/tabs

1. Overblik
2. Vurdering
3. Handlinger
4. Opfølgning
5. Dokumenter
6. Historik

Aktiv sektion skal kunne deep-linkes via URL.

### Overbliksformular for ejerkontekst

| Felt | Type | Regel |
|---|---|---|
| Titel | Enlinjet tekst | Obligatorisk |
| Risk Objective | Søgbar select | Obligatorisk ved aktivering; fælles + aktive lokale værdier |
| Risikokategori | Søgbar select | Obligatorisk ved aktivering; præcis én |
| Risk Event | Flerlinjet tekst | Obligatorisk ved aktivering |
| Cause | Flerlinjet tekst | Obligatorisk ved aktivering |
| Consequence | Flerlinjet tekst | Obligatorisk ved aktivering |
| Risikoansvarlig | Personvælger | Valgfri; medlem af ansvarlig enhed |
| Status | Statuskontrol | Draft styres af aktivering; aktive statusser håndteres særskilt |
| Næste revurdering | Dato | Valgfri |
| Tilknyttede enheder | Multi-select | Valgfri; samme tenant; må ikke indeholde ejeren |

Vis Risk Objective, Risk Event, Cause og Consequence som tydeligt adskilte begreber. De må ikke samles i ét generisk beskrivelsesfelt.

### Aktiveringspanel

For en kladde vises en checklist med:

- Risk Objective valgt;
- Risk Event udfyldt;
- Cause udfyldt;
- Consequence udfyldt;
- kategori valgt;
- Inherent Risk gemt;
- Residual Risk gemt.

**Aktivér risiko** er deaktiveret, indtil klientvalideringen er bestået, men API'et skal validere igen. Target Risk og risikoansvarlig er ikke aktiveringskrav.

### Statusændring

- `Open`, `Mitigating` og `Accepted` kan vælges i en kort dialog.
- Ændringen træder i kraft efter bekræftet API-svar.
- **Luk risiko** åbner en særskilt dialog med obligatorisk begrundelse og lukkedato.
- **Genåbn** åbner en dialog, hvor risikoen får automatisk status Open blandt de værdier, API'et tillader; ingen historik overskrives.

Teknisk mapping: Skift mellem Open, Mitigating og Accepted kalder changeRiskStatus (POST /risks/{riskId}/status). Luk risiko kalder closeRisk (POST /risks/{riskId}/close), og Genåbn kalder reopenRisk (POST /risks/{riskId}/reopen).

### Overfør ejerskab

Flowet skal:

1. Vælge ny ansvarlig enhed.
2. Kontrollere om nuværende Risk Objective og kategori er gyldige hos den nye ejer.
3. Kræve manuelt valg af gyldigt Objective og kategori, hvis de nuværende er lokale for den gamle ejer.
4. Vise, at Risk ID og historik bevares.
5. Først gennemføre overførslen, når alle valideringer er opfyldt.

## 7.9 UX-009 – Risikodetalje: vurdering

### Aktuel vurdering

Vis en oversigt over senest gemte version med vurderingsdato, organisatorisk enhed, matrixversion og tre kort:

- Inherent Risk
- Residual Risk
- Target Risk eller **Ikke angivet**

Hvert kort viser Probability, Impact, score, farvezone og begrundelse.

### Ny vurdering

Knappen **Opret ny vurdering** initialiserer en redigerbar formular fra de seneste værdier som arbejdsudkast. Det er kun en UX-hjælp; den gemte historiske version må ikke ændres.

For hver type:

| Felt | Kontrol | Regel |
|---|---|---|
| Probability | Radio-/segmented control 1–5 | Heltal; vis konfigureret label og beskrivelse |
| Impact | Radio-/segmented control 1–5 | Heltal; vis konfigureret label og beskrivelse |
| Score | Read-only | Beregnes live som P × I |
| Farvezone | Read-only badge | Slås op i gældende matrixcelle |
| Begrundelse | Flerlinjet tekst | Obligatorisk ved gemning af den pågældende type |

**Inherent** og **Residual** er obligatoriske. **Target** aktiveres med en eksplicit toggle **Tilføj Target Risk**.

Når Target Risk er aktiv:

- vis samme P/I/begrundelsesfelter;
- vis mulighed for at referere til relevante planlagte handlinger, hvis API-schemaet understøtter det;
- en manglende Target Risk må aldrig vises som identisk med Residual Risk.

### Gemmeadfærd

- Primær handling: **Gem vurdering**.
- Vis bekræftelse: den gemte vurdering bliver gældende med det samme og kan ikke redigeres efterfølgende.
- Efter succes genindlæses aktuel vurdering, historik og dashboarddata.
- Gennemførte handlinger må ikke udfylde eller ændre vurderingsfelter automatisk.

### Tilknyttet enhed

I tilknyttet kontekst vises:

- ejerens fælles vurdering read-only;
- den valgte enheds lokale vurdering som separat sektion;
- **Ikke vurderet** indtil en lokal vurdering er gemt;
- lokal vurdering anvender den matrix, som gælder for den lokale enhed efter API'ets regler.

## 7.10 UX-010 – Risikodetalje: handlinger

### Liste

Kolonner/kortfelter:

- beskrivelse;
- ansvarlig person;
- deadline;
- status;
- forventet effekt;
- scope: fælles eller lokal;
- relevant enhed eller relevante enheder;
- senest ændret.

Vis kommende og overskredne deadlines tydeligt. En Completed eller Cancelled handling skal ikke markeres som overskredet.

### Opret/redigér handling

| Felt | Type | Regel |
|---|---|---|
| Beskrivelse | Flerlinjet tekst | Obligatorisk |
| Ansvarlig | Personvælger | Obligatorisk og gyldig i relevant scope |
| Deadline | Dato | Obligatorisk |
| Status | Select | Not Started, In Progress, Completed, Cancelled |
| Forventet effekt | Flerlinjet tekst | Obligatorisk |
| Scope | Radio | Fælles eller lokal; begrænset af ejer-/tilknyttet kontekst |
| Relevante enheder | Multi-select | Kun for fælles handling, hvis API'et understøtter relationen |

**Regler:**

- En tilknyttet enhed kan oprette lokale handlinger, ikke fælles handlinger på vegne af ejeren.
- Ændringer i deadline, ansvarlig, status og beskrivelse gemmes gennem API og auditlogges.
- Når status sættes til Completed, vises informationen: **Risikovurderingen ændres ikke automatisk. Vurdér risikoen særskilt, hvis eksponeringen er ændret.**

## 7.11 UX-011 – Risikodetalje: opfølgningslog

**Visning:** Omvendt kronologisk tidslinje.

**Ny post:**

- Type: Observation, Beslutning, Statusopdatering, Opfølgning eller Kommentar.
- Tekst: obligatorisk flerlinjet felt.
- Bruger og tidspunkt sættes af serveren.

Efter oprettelse må posten ikke udløse automatisk ændring af status eller vurdering.

## 7.12 UX-012 – Risikodetalje: dokumentlinks

**Listefelter:** Titel, dokumenttype, domæne/URL, oprettet af og tidspunkt.

**Formular:**

| Felt | Type | Regel |
|---|---|---|
| Titel | Tekst | Obligatorisk |
| URL | URL-felt | Obligatorisk; kun gyldig `https` efter backendregler |
| Dokumenttype | Select/tekst efter API-schema | Valgfri |

**Adfærd:**

- Link åbnes i ny fane med sikker `rel`-adfærd.
- Vis hjælpetekst: adgang til dokumentet styres af det eksterne system.
- Der må ikke genereres filupload, drag-and-drop-zone eller dokumentlager i MVP'en.

## 7.13 UX-013 – Risikodetalje: historik

Historik opdeles tydeligt i tre visninger:

1. **Vurderingshistorik** – immutable vurderingsversioner.
2. **Opfølgningslog** – forretningsmæssige noter.
3. **Auditspor** – tekniske ændringer, hvis brugerens rolle og API tillader visning.

### Vurderingshistorik

- Kronologisk liste med dato, bruger, enhed og matrixversion.
- Udvid en version for at se Inherent, Residual og Target med originale P/I-værdier, score, begrundelse og den farve, som var gældende ved gemning.
- Aktuel farve må gerne vises som supplerende sammenligning, men skal mærkes **Aktuel risikoappetit** og må ikke erstatte historisk farve.

### Auditspor

Vis kun værdier, API'et lovligt eksponerer. Tekniske UUID'er kan vises i en detaljedrawer, men ikke dominere standardvisningen.

## 7.14 UX-014 – Excel-import

Importen er en firetrinsguide. Den valgte enhed er altid ansvarlig enhed.

### Trin 1 – Skabelon og fil

- Knap: **Download Excel-skabelon**.
- Vis, at skabelonen indeholder arkene `Risks` og `Mitigating Actions`.
- Upload én `.xlsx`-fil.
- Vis filnavn og størrelse efter valg.
- Afvis andre filtyper før upload, men stol ikke på klientvalidering alene.

### Trin 2 – Validering og katalogmatching

Systemet validerer struktur, datatyper, relationer, P/I-værdier og handlingsreferencer.

Vis tre grupper:

- **Blokerende fejl** – import kan ikke fortsætte.
- **Advarsler** – kræver opmærksomhed, men kan tillade fortsættelse.
- **Ukendte katalogværdier** – Risk Objectives og kategorier, som ikke matchede eksisterende værdier.

Matching ignorerer store/små bogstaver efter backendregler. Ukendte værdier kan oprettes som lokale katalogelementer under importen af enhver bruger med adgang til enheden. Det fælles tenantkatalog ændres ikke.

### Trin 3 – Forhåndsvisning

Vis:

- antal risici;
- antal handlinger;
- antal, der bliver kladder;
- antal aktiverede risici;
- advarsler og fejl;
- de lokale katalogelementer, der oprettes.

Rækkevis preview skal mindst vise importreference, titel, status, objective, kategori og vurderingsresultat. Manglende aktiveringsoplysninger medfører kladde, ikke automatisk udfyldning.

### Dubletadvarsel

Hvis samme filindhold tidligere er importeret til samme enhed:

- vis tidligere importdato og resultat, hvis API'et leverer det;
- tilbyd **Annuller** eller **Fortsæt og opret alle som nye**;
- sammensmelt eller opdatér aldrig eksisterende risici automatisk.

### Trin 4 – Bekræftelse og resultat

Før submit vises en eksplicit bekræftelse. Importen skal være atomisk.

Efter submit:

- ved succes: vis batch-ID, antal oprettede risici/handlinger/kladder samt link til registeret;
- ved fejl: vis, at ingen data blev oprettet, når transaktionen er rullet tilbage;

## 7.15 UX-015 – Rapporter

**Formål:** Generere en samlet rapport for den valgte enheds ejede risici.

### Genereringsformular

- Enhed: read-only valgt enhed.
- Format: `PDF` eller `PowerPoint (.pptx)`.
- Sprog for systemtekster: dansk eller engelsk; standard er brugerens profilsprog.
- Opsummering af omfang: alle aktiverede, ikke-slettede, ejede risici; lukkede medtages; kladder udelades; ingen brugerdefinerede filtre.
- Brandingpreview: tenantnavn, logo og primærfarve.

Primær handling: **Generér rapport**.

### Synkron generering

### Rapportindhold

UI-teksten skal forklare, at rapporten indeholder:

1. Samlet risikooverblik med matrix, register, farvefordeling og handlingsstatus.
2. Detaljeret gennemgang af hver risiko.
3. Automatisk ekstra side/slide, når én risiko ikke kan være på én side/slide; intet indhold må afkortes væk.

## 7.16 UX-016 – Papirkurv

**Liste:** Risk ID, titel, tidligere status, slettet af, slettet tidspunkt og ansvarlig enhed.

**Gendan-flow:**

1. Brugeren vælger **Gendan**.
2. Dialogen forklarer, at alle relationer og historik bevares.
3. Bekræftelse sender API-kald.
4. Risikoen gendannes med samme status, som den havde før sletning.
5. Vis link til risikoen.

Der må ikke være permanent sletning i MVP'en.

## 7.17 UX-017 – Programmer og projekter

**Adgang:** Virksomhedsadministrator.

**Liste:** Type, navn, kode, eventuelt program, administrator, medlemsantal og status.

**Opretformular:**

| Felt | Regel |
|---|---|
| Type | Program eller projekt |
| Navn | Obligatorisk |
| Kode | Obligatorisk og unik i tenant; forklar at koden bruges i Risk ID |
| Programtilknytning | Kun projekt; valgfri |
| Første administrator | Obligatorisk |

Enhedskoden er uforanderlig efter oprettelse og må aldrig omskrive eksisterende Risk ID'er.

## 7.18 UX-018 – Medlemmer og roller

**Tenantniveau:** Virksomhedsadministrator administrerer tenantprofil og tenantrolle.

**Enhedsniveau:** Virksomhedsadministrator eller enhedsadministrator administrerer medlemskab og rolle i enheden.

**Funktioner:**

- søg efter bruger;
- tilføj eksisterende tenantbruger til enhed;
- tildel rolle;
- ændr rolle;
- fjern adgang med bekræftelse;
- deaktiver brugerprofil og understøt anonymisering efter backendprocessen.

Selvtilmelding må ikke vises. Entra-identitet må ikke oprettes som fritekst uden API-understøttelse.

## 7.19 UX-019 – Risk Objectives

**Visning:** Fane for fælles tenantværdier og lokale enhedsværdier afhængigt af kontekst og rolle.

**Felter:** Navn, beskrivelse, scope, aktiv/inaktiv og eventuelt oversættelseslabels, hvis API-schemaet har dem.

**Regler:**

- Et anvendt Objective kan deaktiveres, ikke slettes.
- Inaktive værdier forbliver synlige på eksisterende risici, men kan ikke vælges på nye.
- En lokal værdi må ikke fremstilles som fælles.

## 7.20 UX-020 – Risikokategorier

**Felter:** Navn, beskrivelse, scope, eventuel overordnet tenantkategori og aktiv/inaktiv.

**Regler:**

- Præcis én kategori pr. risiko.
- En anvendt kategori kan deaktiveres, ikke slettes.
- Lokal kategori kan valgfrit mappes til overordnet tenantkategori.
- Eksisterende risici bevarer deaktiverede referencer med badge **Inaktiv**.

## 7.21 UX-021 – Risikomatrice

### Visning

- 5×5-grid med Probability på én akse og Impact på den anden.
- Niveau 1–5 med redigerbare labels og beskrivelser for administratorer.
- Hver celle viser `P×I`, score og farvezone.
- Fire zoner: grøn, gul, orange og rød.
- Farverne kommer fra API-data for matrixversionen; de må ikke udledes af scoreintervaller i frontend.

### Tenantstandard

Virksomhedsadministrator kan:

- redigere niveau-labels og beskrivelser;
- vælge farve for hver af 25 celler;
- gennemse ændringer;
- publicere som ny version.

### Enhedskontekst

Enhedsadministrator ser enten:

- **Arver tenantstandard**, med read-only matrix og knappen **Opret lokal kopi**; eller
- **Bruger lokal matrix**, med redigering og knappen **Vend tilbage til tenantstandard**.

### Publiceringsdialog

Vis:

- at ændringen opretter en ny matrixversion;
- at aktuelle farver genberegnes;
- at Probability og Impact ikke ændres;
- at historiske vurderinger beholder deres oprindelige matrixversion og farve.

Matrixeditoren skal fungere med tastatur og må ikke afhænge af drag-and-drop.

## 7.22 UX-022 – Opsætningsguide

Guiden tilbydes virksomhedsadministrator ved første login og kan springes over eller genåbnes.

**Trin:**

1. Tenantoplysninger.
2. Probability-labels og beskrivelser.
3. Impact-labels og beskrivelser.
4. De 25 matrixfarver.
5. Fælles risikokategorier.
6. Fælles Risk Objectives.
7. Opsummering og afslutning.

Hvert trin gemmer direkte mod det relevante domæne-endpoint (updateTenant, createTenantMatrixVersion, createTenantCategory, createTenantObjective), og guiden afsluttes eller springes over med completeTenantOnboarding.

## 7.23 UX-023 – Rapportbranding

**Felter:**

- Tenantlogo.
- Primærfarve.
- Preview af PDF-forside og PowerPoint-titelslide.

Branding ændrer ikke rapportstruktur, skrifttypevalg eller individuelle layouts. Hvis API'et kun understøtter logoreference frem for filupload, skal UI'en følge det schema og ikke opfinde en uploadmekanisme.

## 7.24 UX-024 – Auditlog

Hvis auditendpointet i `04-api-spec.yaml` er eksponeret, vises en read-only tabel med:

- tidspunkt;
- aktør;
- handlingstype;
- objekttype;
- objektreference;
- enhed;
- detaljevisning med før-/efterværdier og request-/korrelations-ID, når API'et leverer dem.

Auditposter kan ikke redigeres eller slettes fra UI'en.

---

## 8. Centrale end-to-end-brugerflows

## 8.1 Første login og kontekstvalg

1. Brugeren vælger **Log ind med Microsoft**.
2. Entra ID autentificerer brugeren.
3. Applikationen henter brugerens tenantprofiler.
4. Ved flere profiler vælger brugeren tenant.
5. Applikationen henter tilgængelige programmer og projekter for profilen.
6. Brugeren vælger enhed.
7. Dashboard åbnes med enhedens egne risici.
8. Hvis brugeren er ny virksomhedsadministrator, tilbydes opsætningsguiden.

## 8.2 Opret og aktivér risiko

1. Fra registeret vælger brugeren **Opret risiko**.
2. Brugeren indtaster titel og foreløbig Risk Event.
3. API'et opretter kladde og genererer permanent Risk ID.
4. Detaljesiden åbnes med aktiveringschecklist.
5. Brugeren udfylder Objective, kategori, Event, Cause og Consequence.
6. Brugeren åbner **Vurdering**, angiver Inherent og Residual samt begrundelser og gemmer vurderingen.
7. Brugeren tilføjer eventuelt Target Risk, handlinger, reviewdato, ansvarlig og links.
8. Når checklisten er komplet, vælger brugeren **Aktivér risiko**.
9. API'et validerer og ændrer status fra Draft til Open.
10. Risikoen vises på dashboard, i matrix og i rapportering.

## 8.3 Revurdér risiko

1. Brugeren åbner en aktiv risiko.
2. Under **Vurdering** vælges **Opret ny vurdering**.
3. Seneste værdier kopieres til et redigerbart arbejdsudkast.
4. Brugeren ændrer P/I-værdier og begrundelser.
5. Score og farve vises live ud fra gældende matrix.
6. Brugeren vælger **Gem vurdering** og bekræfter immutabilitet.
7. API'et opretter en ny historisk version.
8. Den nye version bliver aktuel med det samme.
9. Dashboard og matrix invalidieres og genindlæses.

## 8.4 Håndtér en tilknyttet risiko

1. Brugeren åbner fanen **Tilknyttede risici**.
2. Risikoen vises med ejer og lokal vurderingsstatus.
3. Brugeren åbner risikoen og kan læse fælles indhold og historik.
4. Hvis lokal vurdering mangler, vælges **Opret lokal vurdering**.
5. Brugeren gemmer den lokale vurdering for sin enhed.
6. Brugeren kan oprette lokale handlinger.
7. Den fælles risiko forbliver kun talt hos ejeren.

## 8.5 Luk og genåbn risiko

1. Brugeren vælger **Luk risiko**.
2. Dialogen kræver begrundelse og lukkedato.
3. Efter succes får risikoen status Closed.
4. Den forbliver synlig i register, statusfordeling og rapporter.
5. Den fjernes fra aktiv matrix og aktiv farvefordeling.
6. Ved **Genåbn** vælger brugeren en gyldig aktiv status efter API-reglerne.
7. Genåbningen registreres uden at overskrive historik.

## 8.6 Soft-delete og gendan

1. Brugeren vælger **Flyt til papirkurv**.
2. En destruktiv dialog viser Risk ID, konsekvens og et obligatorisk begrundelsesfelt (reason).
3. Efter bekræftelse sendes DELETE /risks/{riskId} med If-Match og begrundelse (som gemmes i auditloggen); risikoen forsvinder fra normale visninger og rapporter.
4. En bruger med adgang til ejeren åbner **Papirkurv**.
5. Brugeren vælger **Gendan**.
6. Risikoen gendannes med tidligere status og alle relationer.
7. Auditloggen registrerer begge handlinger.

## 8.7 Importér Excel

1. Brugeren åbner **Import** for valgt enhed.
2. Brugeren downloader eventuelt standardskabelonen.
3. Brugeren uploader `.xlsx`.
4. API'et validerer og returnerer fejl, advarsler, katalogmatches og preview.
5. Brugeren løser ukendte katalogværdier ved at matche eller oprette lokale værdier.
6. Brugeren gennemgår, hvilke rækker der bliver kladder.
7. Ved dubletfil vælger brugeren annullering eller eksplicit oprettelse som nye.
8. Brugeren bekræfter importen.
9. API'et gennemfører hele batchen atomisk.
10. Resultatsiden viser oprettede risici og handlinger.

## 8.8 Generér rapport

1. Brugeren åbner **Rapporter**.
2. Brugeren vælger PDF eller PowerPoint og rapportsprog.
3. Omfanget vises uden filterkontroller.
4. Brugeren vælger **Generér rapport**.

6. Når serveren returnerer filen, starter download direkte.
7. Lange risici fordeles automatisk over ekstra sider/slides.

## 8.9 Opret lokal matrix

1. Enhedsadministrator åbner **Risikomatrice**.
2. Den arvede standard vises read-only.
3. Administrator vælger **Opret lokal kopi**.
4. API'et opretter en komplet kopi af den gældende standard.
5. Administrator ændrer celler eller labels.
6. Preview viser ændrede aktuelle farveklassifikationer, hvis API'et leverer dette.
7. Administrator publicerer en ny lokal matrixversion.
8. Aktuelle farver genberegnes; historiske versioner ændres ikke.

## 8.10 Overfør risiko til ny ejer

1. Autoriseret bruger vælger **Overfør ejerskab**.
2. Ny enhed vælges.
3. Systemet validerer objective og kategori.
4. Hvis lokale værdier ikke er gyldige hos ny ejer, skal brugeren vælge nye manuelt.
5. Dialogen bekræfter, at Risk ID og historik bevares.
6. API'et gennemfører overførslen atomisk.
7. Cache for både gammel og ny enhed invalidieres.

---

## 9. Valideringsregler og brugerfeedback

| Område | Klientvalidering | Serveren er autoritativ for |
|---|---|---|
| Risikoaktivering | Synlig checklist og obligatoriske felter | Statusovergang, datainvarianter og adgang |
| P/I-værdier | Kun 1–5 | Constraints, matrixversion og farve |
| Score | Live P × I | Gemt score/resultat |
| Objective/kategori | Kun aktive valg vises | Scope, tenant, enhed og gyldighed |
| Personvalg | Filtreret medlemsliste | Medlemskab og rolle |
| Links | URL-format | Sikkerhedsregler og lagring |
| Import | Filtype og størrelse efter API-grænser | Alt indhold, hash, relationer og transaktion |
| Ejerskifte | Kræv valg i UI | Kataloggyldighed, tenant og atomicitet |
| Soft delete/gendan | Bekræftelsesdialog | Rettighed, statusbevarelse og audit |
| Concurrency | Send versions-/ETag-data | Konfliktafgørelse |

Standardtekster:

- Gem succes: **Ændringerne er gemt.**
- Ny vurdering: **Vurderingen er gemt som en ny version.**
- Aktivering: **Risikoen er aktiveret.**
- Soft delete: **Risikoen er flyttet til papirkurven.**
- Gendannelse: **Risikoen er gendannet med sin tidligere status.**
- Concurrency: **Data er ændret af en anden bruger. Genindlæs den seneste version, før du gemmer igen.**
- Netværksfejl: **Handlingen kunne ikke gennemføres. Prøv igen.**

Alle tekster skal ligge i sprogresourcer, ikke som spredte hardkodede strenge.

---

## 10. Lokalisering

### 10.1 Omfang

Følgende lokaliseres til dansk og engelsk:

- navigation;
- knapper;
- labels og hjælpetekster;
- validerings- og fejlmeddelelser;
- statuslabels;
- standarddata, når oversættelser findes;
- rapportoverskrifter;
- Excel-skabelonens vejledning.

Brugerindtastet titel, Event, Cause, Consequence, begrundelser, handlinger og logposter oversættes ikke.

### 10.2 Implementeringsregler

- Brug separate sprogresurser, fx `react-i18next`.
- Gem brugerens valg i brugerprofilen.
- Brug stabile interne enum-værdier fra API'et og lokaliser kun displaylabels.
- Dato- og talvisning følger valgt locale; API-payloads forbliver locale-uafhængige.
- Nye sprog må kunne tilføjes uden ændring af forretningslogik eller databasekontrakt.

### 10.3 Centrale labels

| Dansk | Engelsk |
|---|---|
| Egne risici | Owned risks |
| Tilknyttede risici | Linked risks |
| Risk Objective | Risk Objective |
| Risikohændelse | Risk Event |
| Årsag | Cause |
| Konsekvens | Consequence |
| Iboende risiko | Inherent Risk |
| Residualrisiko | Residual Risk |
| Målrisiko | Target Risk |
| Ikke vurderet | Not assessed |
| Næste revurdering | Next review |
| Papirkurv | Trash |

Produktets godkendte terminologi i `01-requirements.md` har forrang ved endelig oversættelse.

---

## 11. Visuelt system og komponenter

### 11.1 Designprincipper

- Professionelt, nøgternt og dataorienteret udtryk.
- Tydelig adskillelse mellem fælles data, lokale data og historik.
- Farve bruges som støtte, aldrig som eneste informationsbærer.
- Risikofarver må ikke genbruges som generelle succes-/advarselsfarver uden supplerende ikon og tekst.
- Én primær handling pr. skærmsektion.

### 11.2 Komponentkatalog

Kodegeneratoren skal skabe genbrugelige komponenter til mindst:

- `AppShell`
- `TenantSwitcher`
- `UnitSwitcher`
- `PageHeader`
- `PermissionGate`
- `StatusBadge`
- `RiskColorBadge`
- `RiskScore`
- `RiskMatrix5x5`
- `RiskMatrixCell`
- `AssessmentCard`
- `ProbabilityImpactSelector`
- `RiskTable`
- `ActionTable`
- `PersonPicker`
- `CatalogSelect`
- `DateField`
- `FormErrorSummary`
- `ConfirmDialog`
- `UnsavedChangesGuard`
- `EmptyState`
- `ErrorState`
- `LoadingSkeleton`
- `HistoryTimeline`
- `ImportStepper`

### 11.3 Risikofarver

Farveværdier skal komme fra konfiguration/API. UI'et må gerne mappe zone til et tilgængeligt badge-design, men må ikke ændre den forretningsmæssige klassifikation.

Hver zone vises med:

- farve;
- tekstlabel;
- ikon eller mønster i matrixens tilgængelige visning;
- tilstrækkelig kontrast til tekst og fokusindikator.

### 11.4 Responsivt layout

- Desktop er primært arbejdsformat.
- Ved smalle skærme kollapser sidebaren til drawer.
- Store tabeller får horisontal scroll eller en kortvisning uden at skjule væsentlige værdier.
- 5×5-matricen skal bevare alle celler og aksebetegnelser; den må ikke blive en uforståelig liste.
- Formularer er én kolonne på smalle skærme og højst to logiske kolonner på brede skærme.

---

## 12. Tilgængelighed

Målet er WCAG 2.2 AA for MVP'en.

1. Alle funktioner skal kunne anvendes med tastatur.
2. Fokus skal være synligt og flyttes logisk ved dialoger, fejl og dynamiske opdateringer.
3. Dialoger skal fange fokus og returnere det til udløseren ved lukning.
4. Formularfejl forbindes programmæssigt med felter.
5. Matrixceller får tilgængelige navne, fx: **Probability 3, Impact 4, score 12, orange, 2 risici**.
6. Grafer skal have tabel- eller tekstalternativ.
7. Farve må aldrig være eneste signal for status, risiko eller fejl.
8. Tooltips skal også kunne åbnes med tastatur og må ikke indeholde eneste forekomst af vigtig information.
9. Live-opdateringer og toasts annonceres passende uden at afbryde unødigt.
10. Sprog-attribut opdateres ved sprogskift.

---

## 13. Frontend- og API-integration

### 13.1 Autoritativ kontrakt

- Generér eller skriv en typed API-klient fra `04-api-spec.yaml`.
- Brug specifikationens `operationId` og schemas.
- Opret ikke parallelle TypeScript-modeller, som kan drive fra API-kontrakten.
- Bevar UUID'er som opaque strings.
- Risk ID er display- og søgefelt, ikke teknisk relationsnøgle.
- Brug API'ets pagination, sortering og søgeparametre præcist.
- API-klienten skal automatisk generere og vedhæfte en unik UUID v4 i Idempotency-Key headeren på alle muterende POST-kald og genbruge samme nøgle ved automatisk netværks-retry af samme brugerhandling.

### 13.2 Cache og invalidation

Anbefalet query-key-hierarki:

- tenantprofil;
- tenantmedlemskaber;
- enheder;
- enheds-dashboard;
- egne risici;
- tilknyttede risici;
- risikodetalje;
- vurderingshistorik;
- handlinger;
- kataloger;
- matrixversion;
- imports;

- papirkurv.

Efter mutation invalidér kun relevante keys, men altid:

- gemt vurdering → detalje, historik, register og dashboard;
- statusændring/lukning → detalje, register, dashboard og rapportomfang;
- handling → detalje og dashboarddeadline/-status;
- matrixpublicering → matrix, dashboard og aktuelle risikofarver;
- soft delete/gendan → register, dashboard, papirkurv og rapportomfang;
- ejerskifte → begge enheders registre og dashboards;
- import → register, dashboard, kataloger og importbatch.

### 13.3 Fejlmodel

Frontend skal mappe den standardiserede problem response fra API-specifikationen til:

- global fejltekst;
- feltfejl;
- adgangsfejl;
- ikke fundet;
- concurrency-konflikt;
- valideringsfejl;
- timeout og fejl ved synkron import/rapportgenerering;
- rate-/servicefejl, hvis specificeret.

Rå stack traces eller databasefejl må aldrig vises.

### 13.4 Synkron import og eksport

Vis indlæsningsindikator, og afvent HTTP-respons. Import-preview og bekræftelse giver JSON-resultat direkte; rapport giver binær download direkte. Ved timeout eller fejl vises tydelig besked og mulighed for at prøve igen. Ingen polling eller jobvisning.

## 14. Performance

Ved normal belastning og de aftalte MVP-kapaciteter er UX-målene:

- Dashboard: højst 3 sekunder.
- Risikoregister: højst 2 sekunder.
- Åbning og gemning af risiko: højst 2 sekunder, eksklusive synkron rapportgenerering og import.

Frontendkrav:

- Serversidepagination til store registre.
- Debounce af fritekstsøgning.
- Ingen hentning af alle 5.000 risici for at filtrere i browseren.
- Lazy loading af tunge detaljetabs og historik.
- Undgå unødige refetches ved fokus, hvis data stadig er friske.
- Skeletons skal følge sidens endelige geometri for at reducere layoutskift.

Performancekrav må ikke bruges som begrundelse for at fjerne tenantkontrol, historik eller validering.

---

## 15. Sikkerheds- og privacy-UX

- Vis aldrig tenant-ID som brugerens eneste kontekst; vis tenantnavn, men send kun identifikatorer efter API-kontrakten.
- Frontenden må ikke acceptere en tenant fra URL'en som bevis på adgang.
- Ryd tenantfølsom cache ved tenantskift og logout.
- Gem ikke tokens eller følsomme payloads i usikker persistent browserstorage, hvis arkitekturen foreskriver sikker BFF/sessionmekanisme.
- Eksterne dokumentlinks åbnes sikkert og arver ikke applikationens rettigheder.
- Persondata vises kun, hvor arbejdsopgaven kræver det.
- Deaktiverede/anonymiserede brugere vises historisk med den label, backend leverer; gamle poster må ikke miste sammenhæng.
- UI'et skal ikke give indtryk af, at sletning fra papirkurven er permanent; permanent sletning findes ikke i MVP'en.

---

## 16. UX-acceptkriterier

### 16.1 Navigation og kontekst

- UX-A01: Brugeren kan altid se aktiv tenant og enhed.
- UX-A02: Skift af tenant rydder data fra tidligere tenant i UI-cache.
- UX-A03: En route til utilgængelige data viser ingen metadata om objektet.
- UX-A04: Menupunkter følger rolle og enhedsmedlemskab.

### 16.2 Risiko

- UX-A05: En kladde kan oprettes med titel og foreløbig Risk Event og får straks Risk ID.
- UX-A06: En kladde kan genfindes i egne risici, men ikke i dashboard eller rapport.
- UX-A07: Aktivering er blokeret, indtil alle obligatoriske fælles felter samt Inherent og Residual er gemt.
- UX-A08: Risikoansvarlig og Target Risk er valgfri.
- UX-A09: Lukning kræver begrundelse.
- UX-A10: Lukkede risici er i register og rapport, men ikke i aktiv matrix.
- UX-A11: Soft-deletede risici er kun i papirkurven.
- UX-A12: Gendannelse bevarer tidligere status.

### 16.3 Vurdering og matrix

- UX-A13: Score vises som P × I for værdier 1–5.
- UX-A14: Farve kommer fra den gældende matrixcelle, ikke et frontend-scoreinterval.
- UX-A15: Gem vurdering opretter en ny version og overskriver aldrig en eksisterende.
- UX-A16: Historisk farve og matrixversion kan ses.
- UX-A17: Target-visningen udelader risici uden Target Risk og forklarer dette.
- UX-A18: Matrix kan anvendes uden kun at afhænge af farve eller mus.

### 16.4 Tværgående risici

- UX-A19: Egne og tilknyttede risici vises i separate tabs.
- UX-A20: Tilknyttede risici tælles ikke i enhedens standarddashboard.
- UX-A21: Tilknyttet enhed kan læse fælles data og historik.
- UX-A22: Tilknyttet enhed kan kun redigere egen vurdering og lokale handlinger.
- UX-A23: Manglende lokal vurdering vises som Ikke vurderet.

### 16.5 Handlinger og opfølgning

- UX-A24: Kun de fire aftalte handlingsstatusser kan vælges.
- UX-A25: Completed handling ændrer ikke automatisk risikovurderingen.
- UX-A26: Overskredne og kommende deadlines er synlige.
- UX-A27: Opfølgningsposter ændrer ikke automatisk status eller vurdering.

### 16.6 Import og rapport

- UX-A28: Importguiden viser fejl, advarsler, kladder og handlinger før bekræftelse.
- UX-A29: Ukendte katalogværdier kan oprettes lokalt under import uden at ændre tenantkataloget.
- UX-A30: Dubletfil kræver eksplicit valg og opdaterer aldrig eksisterende risici.
- UX-A31: Mislykket atomisk import efterlader ingen delvise data og kommunikerer dette.
- UX-A32: Rapportskærmen har ikke filtre i MVP'en.
- UX-A33: PDF og PowerPoint anvender samme omfang og grundstruktur.
- UX-A34: Lange risici fortsætter på ekstra sider/slides uden tab af indhold.

### 16.7 Administration og sprog

- UX-A35: Kun virksomhedsadmin kan oprette program eller projekt.
- UX-A36: Kun administratorer kan administrere medlemskab.
- UX-A37: En anvendt kategori eller Objective kan deaktiveres, ikke slettes.
- UX-A38: Publicering af matrix skaber ny version og forklarer effekten.
- UX-A39: Dansk/engelsk skifter systemtekst, ikke brugerindtastet indhold.
- UX-A40: Opsætningsguiden kan springes over og åbnes igen.

---

## 17. Traceability

| Kravområde | Primære skærme/flows |
|---|---|
| Organisation, tenant og roller | UX-001, UX-002, UX-003, UX-017, UX-018 |
| Risikokladde og aktivering | UX-005, UX-007, UX-008, flow 8.2 |
| Risk Objectives og kategorier | UX-008, UX-019, UX-020 |
| Tværgående risici | UX-006, UX-008, UX-009, UX-010, flow 8.4 |
| Risikovurderinger og historik | UX-009, UX-013, flow 8.3 |
| Risikomatrice og appetit | UX-004, UX-009, UX-021, flow 8.9 |
| Mitigerende handlinger | UX-010 |
| Opfølgning og reviewdato | UX-004, UX-008, UX-011 |
| Dokumentlinks | UX-012 |
| Dashboard | UX-004 |
| Register og søgning | UX-005, UX-006 |
| Soft delete og gendannelse | UX-016, flow 8.6 |
| Excel-import | UX-014, flow 8.7 |
| PDF/PowerPoint | UX-015, flow 8.8 |
| Dansk/engelsk | Alle skærme, afsnit 10 |
| Onboarding | UX-022 |
| Audit | UX-013, UX-024 |
| Concurrency | Fælles mønster 6.5 og alle redigeringsskærme |

---

## 18. Instruktioner til Lovable eller anden kodegenerator

### Skal gøre

1. Implementér app-shell, routes og skærme som beskrevet.
2. Generér typed API-klient fra `04-api-spec.yaml`.
3. Brug API-schemas og enum-værdier som autoritative.
4. Centralisér tenant-/enhedskontekst, rettighedsgates, lokalisering og fejlmapping.
5. Byg genbrugelige formular- og domænekomponenter.
6. Implementér loading, empty, error, forbidden, not-found og concurrency states på alle skærme.
7. Implementér tilgængelighed og tastaturadfærd fra starten.
8. Skriv komponenttests og flowtests for UX-acceptkriterierne.
9. Mock kun gennem API-kontrakten; mocks må ikke introducere felter eller regler, der ikke findes i specifikationen.
10. Markér eventuelle reelle kontrakthuller som eksplicitte `TODO-CONTRACT`-punkter i stedet for at opfinde løsninger.

### Må ikke gøre

1. Må ikke implementere egen backendlogik i browseren som autoritativ regel.
2. Må ikke stole på skjulte knapper som autorisation.
3. Må ikke hardkode tenant-ID, unit-ID, matrixfarver, scoreintervaller, kataloger eller brugerroller.
4. Må ikke generere lokal password-login eller selvregistrering.
5. Må ikke tilføje Viewer-rolle.
6. Må ikke slå egne og tilknyttede risici sammen i standardregisteret.
7. Må ikke medtage tilknyttede risici i standarddashboardtal.
8. Må ikke gøre Target Risk eller risikoansvarlig obligatorisk.
9. Må ikke automatisk ændre vurderinger ud fra handlinger.
10. Må ikke redigere historiske vurderinger.
11. Må ikke implementere inline-redigering i registeret.
12. Må ikke tilføje rapportfiltre i MVP'en.
13. Må ikke implementere dokumentupload, permanent sletning, automatiske påmindelser eller AI-funktioner.
14. Må ikke oversætte brugerindtastet tekst automatisk.
15. Må ikke omskrive eksisterende Risk ID ved ændring af kode eller ejerskab.

---

## 19. Definition of Done for frontend-MVP

Frontendleverancen er ikke færdig, før:

- alle skærme UX-001 til UX-024, som understøttes af API-kontrakten, er implementeret;
- alle relevante roller og ejer-/tilknyttet-kontekster er testet;
- centrale flows 8.1 til 8.10 fungerer mod API'et;
- dansk og engelsk er implementeret via sprogresourcer;
- WCAG 2.2 AA er verificeret for centrale flows;
- performancekrav er målt med realistiske datamængder;
- concurrency-konflikt er testet;
- 401, 403, 404, valideringsfejl og serverfejl har korrekte skærmtilstande;
- tenant- og enhedsskift ikke efterlader data fra tidligere kontekst;
- score, farve, historik og matrixversion vises uden at ændre backendens forretningsdata;

- UX-acceptkriterierne i afsnit 16 er automatiseret, hvor det er praktisk muligt;
- der ikke er åbne, implicitte produktantagelser i genereret kode.

## Contract revision: required UI flows
- Assessment drafts: save, reopen and discard independently of formal assessment versioning.
- Onboarding wizard: complete or skip; show progress and allow reopen later.
- Admin user page: privileged anonymization action with irreversible-action warning.
- Dashboard: clickable lists for due/overdue actions and reviews, not only summary counts.
- Linked risks: show local assessment or explicit Not Assessed; user may create own assessment.
- Tenant selector is populated from tenantless GET /me before any tenant-scoped requests.

## Kontraktpræciseringer 2026-12-03
- Genåbning sætter altid status **Open**. Enhedskode er uforanderlig.
- Risk Summary og detaljer viser `lastAssessedAt` fra seneste gemte vurdering, ikke `updatedAt`.
- Dashboard viser typede due-action/due-review-elementer med konkrete datoer og links.
- Auditlisten viser enhed når `unitId` findes; kun company admin har adgang til tenant-audit.
- Linked assessment opretter ny immutable version via POST, HTTP 201.
