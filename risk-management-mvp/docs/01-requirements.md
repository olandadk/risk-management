# Kravspecifikation – Risk Management MVP

**Dokumentstatus:** Version 2.0 – konsolideret og afklaret kravgrundlag  
**Formål:** Grundlag for datamodel, teknisk arkitektur, API-design, UX-design og senere implementering i Lovable eller en anden kodegenerator.

---

## 1. Produktvision

Produktet skal være en selvstændig, multi-tenant webapplikation til styring af risici på virksomheds-, program- og projektniveau.

Applikationen skal:

- understøtte en struktureret metode til risikoidentifikation, vurdering, mitigering og opfølgning;
- kunne anvendes af flere virksomheder i samme SaaS-installation;
- også kunne installeres dedikeret i en enkelt kundes miljø;
- anvende Microsoft Entra ID til autentifikation;
- kunne integreres med Microsoft 365 og SharePoint uden at være teknisk afhængig af SharePoint;
- have en relationel datamodel, der understøtter historik, audit, tværgående risici og konfigurerbar risikoappetit;
- kunne deployes fra samme kodebase i leverandørens eller kundens Azure-miljø;
- være struktureret, så krav og dataobjekter kan omsættes direkte til kode.

---

## 2. Overordnede arkitekturbeslutninger

| Område | Beslutning |
|---|---|
| Produkttype | Selvstændig webapplikation |
| Frontend | React og TypeScript |
| Backend/API | Python og FastAPI |
| Database | PostgreSQL |
| Autentifikation | Microsoft Entra ID; central multi-tenant app for SaaS og kundeejet app for dedikeret installation |
| Autorisation | Roller og medlemskaber administreret i applikationen |
| SharePoint | Valgfri indgang og dokumentintegration |
| Deployment | Containerbaseret |
| Hosting | SaaS i leverandørens Azure eller dedikeret kundeinstallation |
| Tenant-model | Multi-tenant fra starten; leverandørstyret tenantoprettelse i MVP |
| Brugergrænseflade | Dansk og engelsk i MVP |
| Rapportering | PDF og redigerbar PowerPoint; standardlayout med logo og primærfarve pr. tenant |
| Import | Standardiseret Excel-skabelon |
| Dokumenter | Eksterne links, ikke filupload |
| Kapacitetsmål | Op til 50 tenants, 100 brugere og 5.000 risici pr. tenant samt 20 samtidige brugere pr. tenant |
| Retention | Ingen automatisk sletning i MVP; datamodellen forberedes til senere regler |

SharePoint skal ikke være ansvarlig for applikationens forretningslogik, datalagring eller centrale adgangsstyring.

---

## 3. Terminologi

| Begreb | Betydning |
|---|---|
| Tenant | En virksomhed og dens isolerede dataområde |
| Program | En organisatorisk enhed, der kan eksistere selvstændigt og eventuelt indeholde projekter |
| Projekt | En organisatorisk enhed, der kan eksistere selvstændigt eller være tilknyttet et program |
| Ansvarlig enhed | Det projekt eller program, som ejer en risiko |
| Tilknyttet enhed | Et andet projekt eller program, som risikoen påvirker |
| Risk Objective | Det mål, som risikoen kan påvirke |
| Risk Event | Den hændelse, der kan indtræffe |
| Cause | Årsagen til, at hændelsen kan indtræffe |
| Consequence | Hændelsens mulige påvirkning af Risk Objective |
| Inherent Risk | Risiko uden mitigerende foranstaltninger |
| Residual Risk | Aktuel risiko med eksisterende foranstaltninger |
| Target Risk | Forventet risiko efter planlagte handlinger |
| Risikoappetit | Farveklassifikation af de 25 celler i en 5×5-risikomatrice |
| Auditlog | Teknisk, kronologisk registrering af ændringer og handlinger |
| Opfølgningslog | Forretningsmæssige noter, beslutninger og observationer |
| Soft Delete | Logisk sletning, hvor data bevares og kan gendannes |

---

## 4. MVP-afgrænsning

### 4.1 Inkluderet i MVP

- Flere virksomheder i samme installation.
- Tenant-isolation.
- Microsoft Entra ID-login.
- Virksomheds-, program- og projektadministration.
- Administratorstyret adgang.
- Projekter og programmer med fleksibel organisering.
- Tværgående risici.
- Risk Objectives og risikokategorier.
- Risikokladder og aktivering.
- Inherent, Residual og valgfri Target Risk.
- Konfigurerbar 5×5-risikomatrice.
- Fælles og lokale mitigerende handlinger.
- Planlagte revurderinger.
- Struktureret opfølgningslog.
- Auditlog.
- Dokumentlinks.
- Dashboard og interaktiv risikomatrice.
- Risikoregister med søgning og sortering.
- Lukning og genåbning af risici.
- Soft delete og gendannelse.
- Excel-import.
- PDF- og PowerPoint-rapportering.
- Dansk og engelsk brugergrænseflade.
- Standardkonfiguration og valgfri opsætningsguide.

### 4.2 Ikke inkluderet i MVP

- Automatisk oversættelse af brugerindtastet tekst.
- Automatisk beregning af Residual eller Target Risk ud fra handlinger.
- Godkendelsesworkflow for risikovurderinger.
- Automatisk e-mail- eller Teams-påmindelse.
- Upload og opbevaring af dokumenter.
- Konfigurerbare rapportskabeloner.
- Rapportfiltre.
- Fleksibel mapping af vilkårlige Excel-kolonner.
- Automatisk opdatering af eksisterende risici ved import.
- Permanent sletning.
- Personligt dashboard på tværs af projekter.
- Inline-redigering i risikoregisteret.
- Andre matricestørrelser end 5×5.
- Flere kategorier på samme risiko.
- SPFx-webpart som nødvendigt deploymentkrav.
- SharePoint-grupper som autoritativ kilde til adgang.
- AI-genererede risikobeskrivelser eller handlinger.

### 4.3 Forberedes i datamodellen, men implementeres senere

- Arkivering af lukkede risici.
- Konfigurerbart godkendelsesworkflow.
- Flere brugergrænsefladesprog.
- Automatiske notifikationer.
- Konfigurerbare retention-regler og livscyklusstyring.
- Arkiveringsfunktion og eventuel permanent sletning under kontrollerede complianceprocesser.
- Avanceret rapportering og filtrering.
- Dokumentupload.
- AI-baseret beslutningsstøtte.

---

# 5. Organisation og adgangsstyring

## 5.1 Tenant-adskillelse

**ORG-001** Applikationen skal kunne betjene flere virksomheder i samme installation.

**ORG-002** Hver virksomhed skal oprettes som en selvstændig tenant.

**ORG-003** Alle forretningsdata skal være knyttet til præcis én tenant.

**ORG-004** Tenant-adskillelse skal håndhæves i backend og database og må ikke afhænge af filtrering i React.

**ORG-005** En bruger må aldrig kunne hente, oprette eller ændre data for en tenant, som brugeren ikke har adgang til.

**ORG-006** Alle API-kald skal udlede den aktuelle tenant fra en valideret identitets- og medlemskabskontekst. Klientens tenant-ID må ikke alene være autoritativt.

**ORG-007** Automatiserede sikkerhedstests skal forsøge at tilgå andre tenanters data via URL-, ID- og API-manipulation.

## 5.2 Programmer og projekter

**ORG-010** Programmer og projekter skal kunne eksistere uafhængigt.

**ORG-011** Et projekt skal valgfrit kunne tilknyttes et program.

**ORG-012** Kun virksomhedsadministratorer må oprette projekter og programmer.

**ORG-013** Følgende skal som minimum angives ved oprettelse:

- navn;
- unik kode inden for tenant;
- enhedstype: program eller projekt;
- eventuel programtilknytning;
- projekt- eller programadministrator.

**ORG-014** Koden skal anvendes ved generering af risiko-ID.

## 5.3 Roller

MVP'en skal anvende tre roller:

| Rolle | Omfang | Rettigheder |
|---|---|---|
| Virksomhedsadministrator | Hele tenantens dataområde | Virksomhedsopsætning, brugere, standardkonfiguration, oprettelse af programmer og projekter |
| Program-/projektadministrator | En bestemt enhed | Brugere, lokal konfiguration, Risk Objectives og lokale kategorier |
| Bruger | En bestemt enhed | Oprette og vedligeholde risici, vurderinger, handlinger og opfølgningslog |

Der skal ikke være en Viewer-rolle i MVP'en.

**IAM-001** Microsoft Entra ID skal håndtere login og identitet.

**IAM-002** Applikationen skal håndtere tenantmedlemskab, enhedsmedlemskab og roller.

**IAM-003** Kun administratorer må tildele og fjerne adgang.

**IAM-004** Brugere må ikke selv tilmelde sig et projekt eller program.

**IAM-005** En bruger skal kunne være medlem af flere programmer og projekter.

**IAM-006** En bruger skal kunne have forskellige roller i forskellige enheder.

**IAM-007** Alle brugere med adgang til den ansvarlige enhed må oprette, redigere, soft-delete og gendanne risici i den pågældende enhed.

**IAM-008** Brugere i en tilknyttet enhed må:

- se den fælles risikobeskrivelse;
- vedligeholde deres egen enheds risikovurdering;
- oprette og vedligeholde lokale mitigerende handlinger.

Den ansvarlige enhed skal fortsat kontrollere risikoens fælles beskrivelse og ejerskab.

**IAM-009** Autorisation skal håndhæves på hvert backend-endpoint.

**IAM-010** Ændringer i medlemskaber og roller skal registreres i auditloggen.

**IAM-011** En brugerprofil skal tilhøre præcis én tenant. En person med adgang til flere tenants skal have en separat profil, separate roller og separate enhedsmedlemskaber i hver tenant.

**IAM-012** Hvis den autentificerede identitet er knyttet til flere tenants, skal brugeren vælge tenant efter login. Skift af tenant skal oprette en ny valideret tenantkontekst.

**IAM-013** En brugerprofil skal kunne deaktiveres uden at historiske registreringer slettes.

**IAM-014** Personoplysninger skal kunne anonymiseres administrativt, mens uforanderlige vurderings-, handlings- og auditspor bevarer en anonym brugerreference.

**IAM-015** SaaS-installationen skal anvende en central multi-tenant Entra ID-app med administratorgodkendelse pr. kundetenant. En dedikeret installation skal kunne anvende kundens egen app-registrering via samme autentifikationsabstraktion.


---

# 6. Risikoregistrering

## 6.1 Risikoens grundstruktur

Hver risiko skal have:

- teknisk UUID;
- forretningsmæssigt Risk ID;
- tenant;
- ansvarligt projekt eller program;
- titel;
- Risk Objective;
- Risk Event;
- Cause;
- Consequence;
- én risikokategori;
- status;
- eventuel risikoansvarlig person;
- seneste vurderingsdato;
- næste revurderingsdato;
- oprettelses- og ændringsmetadata;
- soft-delete-metadata.

## 6.2 Kladder

**RSK-001** En risiko skal kunne oprettes som kladde med:

- titel;
- foreløbig Risk Event;
- ansvarlig enhed.

**RSK-002** Risikoen skal straks tildeles et Risk ID og et permanent UUID.

**RSK-003** En kladde skal kunne gemmes uden en komplet risikovurdering.

**RSK-004** Kladder skal kunne findes i risikoregisteret.

**RSK-005** Kladder må ikke indgå i:

- dashboardtal;
- risikomatrice;
- standardrapportering;
- risikofordelinger.

## 6.3 Aktivering

Før en risiko kan aktiveres, skal følgende være udfyldt:

- Risk Objective;
- Risk Event;
- Cause;
- Consequence;
- risikokategori;
- ansvarlig enhed;
- Inherent Risk;
- Residual Risk.

**RSK-010** Ved aktivering skal risikoens status ændres fra `Draft` til `Open`.

**RSK-011** Aktivering skal registreres i auditloggen.

**RSK-012** Der er ingen særskilt godkendelse. En autoriseret brugers gemte vurdering træder straks i kraft.

## 6.4 Risiko-ID

Format:

```text
<ENHEDSKODE>-<FORTLØBENDE NUMMER>
```

Eksempler:

```text
STEP2-001
STEP2-002
DCR-001
```

**RSK-020** Nummereringen skal være fortløbende inden for den ansvarlige enhed.

**RSK-021** Nummerering skal være concurrency-sikker, så to samtidige oprettelser ikke får samme ID.

**RSK-022** Risk ID må aldrig genbruges.

**RSK-023** Risk ID skal bevares ved ejerskifte.

**RSK-024** Kombinationen af tenant og Risk ID skal være unik.

**RSK-025** UUID skal være den permanente tekniske nøgle og anvendes i API-relationer.

**RSK-026** En navngiven risikoansvarlig person er valgfri. Den ansvarlige organisatoriske enhed er altid obligatorisk.

**RSK-027** Ved ejerskifte skal brugeren manuelt vælge et Risk Objective og en kategori, der er gyldig for den nye ansvarlige enhed. Overførslen må først gennemføres, når begge valg er gyldige. Risk ID, UUID og al historik skal bevares.


## 6.5 Risikostatus

MVP'en skal som minimum understøtte:

- `Draft`;
- `Open`;
- `Mitigating`;
- `Accepted`;
- `Closed`.

Soft delete skal ikke modelleres som en forretningsstatus, men med særskilt `deleted_at` og `deleted_by`.

Arkivering forberedes med mulighed for en fremtidig `Archived`-tilstand.

**RSK-028** En autoriseret bruger må frit skifte mellem `Open`, `Mitigating`, `Accepted` og `Closed`. Alle ændringer skal historiseres.

**RSK-029** Skift til `Closed` kræver en begrundelse. Genåbning skal sætte status til `Open` og kræver registrering af aktør og tidspunkt.


## 6.6 Lukning og genåbning

**RSK-030** En risiko skal kunne lukkes med dato og begrundelse.

**RSK-031** En lukket risiko skal bevare:

- beskrivelser;
- vurderinger;
- handlinger;
- opfølgningslog;
- dokumentlinks;
- auditlog.

**RSK-032** En lukket risiko skal kunne genåbnes.

**RSK-033** Lukning og genåbning skal registreres med bruger og tidspunkt.

---

# 7. Risk Objectives og kategorier

## 7.1 Risk Objectives

**OBJ-001** Hver aktiv risiko skal være knyttet til præcis ét Risk Objective.

**OBJ-002** En tenant skal kunne definere fælles Risk Objectives.

**OBJ-003** Programmer og projekter skal kunne anvende tenantens fælles Risk Objectives.

**OBJ-004** Programmer og projekter skal kunne oprette lokale Risk Objectives.

**OBJ-005** Flere risici må referere til samme Risk Objective.

**OBJ-006** Et anvendt Risk Objective må ikke slettes, men skal kunne deaktiveres.

**OBJ-007** Deaktiverede Risk Objectives skal bevares på eksisterende risici, men må ikke kunne vælges på nye risici.

**OBJ-008** Ændringer skal registreres i historikken.

## 7.2 Risikokategorier

**CAT-001** Tenantadministratoren skal kunne definere fælles risikokategorier.

**CAT-002** Programmer og projekter skal arve de fælles kategorier.

**CAT-003** Program- og projektadministratorer skal kunne oprette lokale kategorier.

**CAT-004** En lokal kategori skal valgfrit kunne tilknyttes en overordnet tenantkategori.

**CAT-005** Hver risiko skal være knyttet til præcis én kategori.

**CAT-006** En anvendt kategori må ikke fysisk slettes. Den skal kunne deaktiveres.

**CAT-007** Rapportering skal kunne anvende både den lokale kategori og dens overordnede tenantkategori.

---

# 8. Tværgående risici

**LNK-001** En risiko skal have præcis én ansvarlig enhed.

**LNK-002** En risiko skal kunne tilknyttes flere andre projekter og programmer.

**LNK-003** Den ansvarlige enhed vedligeholder:

- titel;
- Risk Objective;
- Risk Event;
- Cause;
- Consequence;
- kategori;
- fælles status;
- fælles handlinger;
- ejerskab.

**LNK-004** Hver tilknyttet enhed skal kunne have sin egen risikovurdering.

**LNK-005** Hver tilknyttet enhed skal kunne have lokale mitigerende handlinger.

**LNK-006** En risiko må kun tælles i standarddashboard, risikoregister og rapportering hos den ansvarlige enhed.

**LNK-007** Tilknyttede enheders vurderinger må ikke indgå i deres standardrisikotal.

**LNK-008** Tværgående rapportering skal kunne vise ejerskab og tilknytninger uden at dobbelttælle risikoen.

**LNK-009** Brugere i en tilknyttet enhed skal have fuld læseadgang til den fælles risikobeskrivelse, aktuelle og historiske vurderinger, fælles handlinger, opfølgningslog og dokumentlinks.

**LNK-010** En tilknyttet enheds egen vurdering skal oprettes manuelt. Indtil en vurdering er gemt, skal risikoen vises som `Not Assessed` for den tilknyttede enhed; ejerens vurdering må ikke kopieres automatisk.

**LNK-011** Risikoregisteret skal have separate visninger for `Egne risici` og `Tilknyttede risici`.

**LNK-012** Programdashboard og programrapporter skal i MVP alene vise risici, som programmet selv ejer. Projektrisici aggregeres ikke automatisk til programniveau.


---

# 9. Risikovurderinger

## 9.1 Vurderingstyper

Hver gemt risikovurdering skal indeholde:

| Type | Obligatorisk | Beskrivelse |
|---|---:|---|
| Inherent Risk | Ja | Risiko uden mitigerende foranstaltninger |
| Residual Risk | Ja | Aktuel risiko med eksisterende foranstaltninger |
| Target Risk | Nej | Forventet risiko efter planlagte handlinger |

For hver type registreres:

- Probability: heltal 1–5;
- Impact: heltal 1–5;
- beregnet score som `Probability × Impact` (1–25);
- farvezone, bestemt af den konkrete matrixcelle og ikke af faste scoreintervaller;
- begrundelse.

Target Risk skal desuden kunne begrundes med henvisning til planlagte handlinger.

## 9.2 Gemmeproces og historik

**ASM-001** En bruger skal kunne arbejde med en vurdering som kladde.

**ASM-002** Først når brugeren vælger **Gem vurdering**, oprettes en historisk vurderingsversion.

**ASM-003** Den gemte version skal indeholde:

- alle Probability- og Impact-værdier;
- begrundelser;
- bruger og tidspunkt;
- organisatorisk enhed;
- anvendt matriceversion;
- den oprindelige farveklassifikation.

**ASM-004** En gemt vurderingsversion må ikke overskrives.

**ASM-005** Rettelser skal ske ved at gemme en ny vurderingsversion.

**ASM-006** Den senest gemte vurdering skal være gældende med det samme.

**ASM-007** Der skal ikke være et godkendelsesworkflow i MVP'en.

**ASM-008** Gennemførelse af en handling må ikke automatisk ændre Residual eller Target Risk.

**ASM-009** Residual og Target Risk skal altid være faglige, manuelle vurderinger.

**ASM-010** Manglende Target Risk må ikke fortolkes som en Target Risk identisk med Residual Risk.

**ASM-011** Risikoscoren skal beregnes deterministisk som `Probability × Impact`. Farvezonen skal slås op i den gældende matrixversion og kan derfor afvige mellem celler med samme score.


---

# 10. Risikomatrice og risikoappetit

## 10.1 Matricen

**MAT-001** MVP'en skal anvende en fast 5×5-matrice.

**MAT-002** Probability og Impact skal hver have fem niveauer.

**MAT-003** Betegnelser og beskrivelser for niveau 1–5 skal kunne konfigureres.

**MAT-004** Alle 25 celler skal kunne tildeles en af fire farvezoner:

- grøn;
- gul;
- orange;
- rød.

**MAT-005** Inherent, Residual og Target Risk skal anvende samme matriceversion for en given vurdering.

## 10.1.1 Produktets standardmatrix

Standardkonfigurationen skal bruge følgende niveauer; tenantadministratoren kan ændre labels og beskrivelser uden kodeændring.

| Niveau | Probability (DA / EN) | Impact (DA / EN) |
|---:|---|---|
| 1 | Sjælden / Rare | Ubetydelig / Insignificant |
| 2 | Usandsynlig / Unlikely | Mindre / Minor |
| 3 | Mulig / Possible | Moderat / Moderate |
| 4 | Sandsynlig / Likely | Alvorlig / Major |
| 5 | Næsten sikker / Almost certain | Kritisk / Severe |

Standardfarverne fastlægges celle for celle som nedenfor. Rækker er Probability 5→1, og kolonner er Impact 1→5.

| Probability \ Impact | 1 | 2 | 3 | 4 | 5 |
|---:|---|---|---|---|---|
| 5 | Gul | Orange | Rød | Rød | Rød |
| 4 | Gul | Orange | Orange | Rød | Rød |
| 3 | Grøn | Gul | Orange | Orange | Rød |
| 2 | Grøn | Gul | Gul | Orange | Orange |
| 1 | Grøn | Grøn | Grøn | Gul | Gul |

**MAT-006** Standardskabelonen skal være data- eller konfigurationsdrevet, så produktleverandøren kan ændre den uden ændring af applikationskode.

**MAT-007** Farvezoner må ikke udledes af globale scoreintervaller; hver af de 25 celler er autoritativ.


## 10.2 Arv

**MAT-010** En tenant skal have en standardrisikomatrice.

**MAT-011** Programmer og projekter skal som udgangspunkt arve standardmatricen dynamisk.

**MAT-012** Ændringer i tenantens standard skal automatisk gælde for enheder, der fortsat arver den.

**MAT-013** En program- eller projektadministrator skal kunne oprette en komplet lokal kopi.

**MAT-014** Når en lokal kopi er oprettet, skal den være uafhængig af tenantens standard.

**MAT-015** Administratoren skal kunne vælge at vende tilbage til tenantens standard.

**MAT-016** Kun administratorer må ændre matrixkonfigurationen.

## 10.3 Versionering og farveændringer

**MAT-020** Alle matriceændringer skal oprette en ny version.

**MAT-021** Aktuelle risikovurderinger skal vises med farver efter den aktuelt gældende risikoappetit.

**MAT-022** Probability og Impact må ikke ændres, fordi risikoappetitten ændres.

**MAT-023** Historiske vurderinger skal bevare den farve og matriceversion, der var gældende, da vurderingen blev gemt.

**MAT-024** Systemet skal kunne skelne mellem:

- ændret risikoeksponering;
- ændret risikoappetit.

En farveændring forårsaget alene af en ændret matrix må ikke fremstå som en ændring i Probability eller Impact.

---

# 11. Mitigerende handlinger

## 11.1 Handlingstyper

En handling kan være:

- fælles for risikoen;
- lokal for et bestemt projekt eller program.

**ACT-001** En risiko skal kunne have flere handlinger.

**ACT-002** Hver handling skal mindst indeholde:

- beskrivelse;
- ansvarlig person;
- deadline;
- status;
- forventet effekt;
- scope: fælles eller lokal;
- oprettelses- og ændringsmetadata.

**ACT-003** En fælles handling skal kunne være relevant for flere tilknyttede enheder.

**ACT-004** En lokal handling skal knyttes til risikoen og den relevante enhed.

**ACT-005** Ændringer i deadline, ansvarlig, status og beskrivelse skal registreres.

**ACT-006** Afslutning af en handling må ikke automatisk opdatere risikovurderingen.

**ACT-007** Dashboardet skal identificere kommende og overskredne deadlines.

**ACT-008** Handlingsstatusserne i MVP er `Not Started`, `In Progress`, `Completed` og `Cancelled`.


---

# 12. Opfølgning og historik

## 12.1 Planlagt revurdering

**FOL-001** En risiko skal kunne have en `Next Review Date`.

**FOL-002** Systemet skal vise:

- dato for seneste gemte vurdering;
- dato for næste revurdering;
- om datoen er overskredet.

**FOL-003** Dashboardet skal vise kommende og overskredne revurderinger.

**FOL-004** MVP'en skal ikke sende automatiske påmindelser.

## 12.2 Opfølgningslog

Hver risiko skal have en kronologisk log med typerne:

- Observation;
- Beslutning;
- Statusopdatering;
- Opfølgning;
- Kommentar.

Hver registrering skal indeholde:

- type;
- tekst;
- bruger;
- tidspunkt.

**FOL-010** En logregistrering må ikke automatisk ændre vurdering eller status.

**FOL-011** Opfølgningsloggen skal være adskilt fra vurderingshistorikken og auditloggen.

## 12.3 Tre historikniveauer

| Historiktype | Formål |
|---|---|
| Vurderingshistorik | Faglig udvikling i Inherent, Residual og Target Risk |
| Opfølgningslog | Beslutninger, observationer og løbende status |
| Auditlog | Teknisk spor over ændringer og brugerhandlinger |

Auditloggen skal genereres på serversiden og som minimum indeholde:

- tenant;
- aktør;
- handlingstype;
- objekttype og objekt-ID;
- tidspunkt;
- relevante før- og efterværdier;
- eventuel korrelations- eller requestidentifikator.

---

# 13. Dokumentlinks

**DOC-001** Brugere skal kunne knytte flere eksterne dokumentlinks til en risiko.

Hvert link skal indeholde:

- titel;
- URL;
- valgfri dokumenttype;
- oprettet af;
- oprettelsestidspunkt.

**DOC-002** Dokumenterne skal forblive i deres eksterne system, eksempelvis SharePoint.

**DOC-003** Adgangen til dokumentet skal styres af det eksterne system.

**DOC-004** Applikationen skal ikke antage, at adgang til risikoen automatisk giver adgang til dokumentet.

**DOC-005** Tilføjelse og fjernelse af links skal auditlogges.

---

# 14. Dashboard

**DSH-001** Efter valg af program eller projekt skal dashboardet være startside.

Dashboardet skal vise:

1. Interaktiv risikomatrice.
2. Fordeling på grøn, gul, orange og rød.
3. Fordeling på risikostatus.
4. Status for mitigerende handlinger.
5. Kommende og overskredne handlingsdeadlines.
6. Kommende og overskredne revurderinger.

**DSH-002** Standardtal skal kun omfatte risici, som den valgte enhed ejer.

**DSH-003** Kladder, soft-deletede og fremtidigt arkiverede risici må ikke indgå.

**DSH-004** Risikomatricen skal som standard vise Residual Risk.

**DSH-005** Brugeren skal kunne skifte mellem:

- Inherent Risk;
- Residual Risk;
- Target Risk.

**DSH-006** Risici uden Target Risk skal udelades fra Target-visningen.

**DSH-007** Risiko-ID'er skal vises i matrixcellerne.

**DSH-008** Klik på et risiko-ID skal åbne risikoens detaljevisning.

**DSH-009** Ved mange risici i samme celle skal systemet vise antal og en listefunktion.

**DSH-010** Matricen skal opdateres efter gemt vurdering eller ændret risikoappetit.

**DSH-011** Lukkede risici skal indgå i dashboardets statusfordeling, men må ikke indgå i risikomatricen eller fordelingen af aktive risici på farvezoner.


---

# 15. Risikoregister

Registeret skal som minimum vise:

- Risk ID;
- titel;
- Risk Objective;
- kategori;
- Residual Risk-score og -farve;
- status;
- risikoansvarlig;
- næste revurderingsdato.

**REG-001** Brugeren skal kunne sortere efter kolonner.

**REG-002** Fritekstsøgning skal søge i Risk ID, titel og risikobeskrivelsens felter.

**REG-003** Klik på en række skal åbne detaljevisningen.

**REG-004** Al redigering skal foregå i detaljevisningen.

**REG-005** Standardregisteret skal kun vise risici ejet af den valgte enhed.

**REG-006** Kladder skal vises tydeligt som kladder.

**REG-007** Soft-deletede risici skal kun vises i en særskilt papirkurv.

**REG-008** Registeret skal have fanerne `Egne risici` og `Tilknyttede risici`. Standardfanen er `Egne risici`.

**REG-009** Lukkede risici skal vises i standardregisteret og tydeligt markeres som lukkede.


---

# 16. Soft delete og gendannelse

**DEL-001** Risici må ikke slettes fysisk i MVP'en.

**DEL-002** Soft delete skal registrere bruger og tidspunkt.

**DEL-003** En soft-deletet risiko må ikke vises i dashboard, standardregister eller rapporter.

**DEL-004** Alle brugere med adgang til den ansvarlige enhed skal kunne gendanne risikoen.

**DEL-005** Gendannelse skal bevare:

- Risk ID;
- beskrivelser;
- Risk Objective;
- kategori;
- vurderinger;
- handlinger;
- opfølgningslog;
- dokumentlinks;
- auditspor.

**DEL-006** Sletning og gendannelse skal auditlogges.

**DEL-007** Automatisk permanent sletning må ikke implementeres i MVP'en.

**DEL-008** Gendannelse skal bevare den forretningsstatus, risikoen havde umiddelbart før soft delete. Gendannelse må ikke automatisk sætte status til `Open`.


---

# 17. Excel-import

## 17.1 Skabelon

Systemet skal stille en standardiseret `.xlsx`-skabelon til rådighed med arkene:

1. `Risks`
2. `Mitigating Actions`

Risikoarket skal understøtte:

- midlertidig importreference;
- titel;
- Risk Objective;
- Risk Event;
- Cause;
- Consequence;
- kategori;
- Inherent Risk;
- Residual Risk;
- valgfri Target Risk;
- status;
- ansvarlig;
- næste revurderingsdato.

Handlingsarket skal understøtte:

- risikoens importreference;
- beskrivelse;
- ansvarlig;
- deadline;
- status;
- forventet effekt.

## 17.2 Importflow

**IMP-001** Brugeren skal vælge et program eller projekt som ansvarlig enhed.

**IMP-002** Systemet skal validere filstruktur, datatyper, værdier og relationer.

**IMP-003** Strukturelle fejl og ugyldige værdier skal blokere importen.

**IMP-004** Manglende aktiveringsoplysninger må accepteres, men risikoen skal da oprettes som kladde.

**IMP-005** Brugeren skal se en forhåndsvisning med:

- antal risici;
- antal handlinger;
- kladder;
- advarsler;
- fejl.

**IMP-006** Brugeren skal eksplicit bekræfte importen.

**IMP-007** Risk ID'er skal genereres automatisk.

**IMP-008** Risici og handlinger skal importeres atomisk. Ved en blokerende fejl må der ikke efterlades delvise data.

## 17.3 Dubletkontrol

**IMP-010** Hver import skal registreres med:

- filnavn;
- indholdshash;
- tenant;
- program eller projekt;
- bruger;
- tidspunkt;
- resultat.

**IMP-011** Dubletkontrollen skal baseres på filindhold, ikke kun filnavn.

**IMP-012** Hvis samme fil tidligere er importeret til samme enhed, skal brugeren advares.

Brugeren skal kunne:

- annullere;
- fortsætte og oprette alle risici og handlinger som nye.

**IMP-013** Importen må aldrig automatisk flette eller opdatere eksisterende risici.

## 17.4 Katalogmatching og rettigheder

**IMP-014** Risk Objectives og kategorier skal matches case-insensitivt på normaliseret navn inden for de kataloger, der er gyldige for den valgte enhed.

**IMP-015** Ukendte værdier skal vises eksplicit i forhåndsvisningen. Brugeren skal kunne vælge at oprette dem som lokale katalogelementer for den valgte enhed.

**IMP-016** Enhver bruger med adgang til enheden og importrettighed må oprette manglende lokale Risk Objectives og kategorier under import. Kun en virksomhedsadministrator må ændre tenantens fælles kataloger.

**IMP-017** Tvetydige matches skal blokere importen, indtil brugeren vælger et entydigt katalogelement.


---

# 18. Rapportering

## 18.1 Formater

Systemet skal generere:

- PDF;
- redigerbar PowerPoint `.pptx`.

Begge formater skal anvende samme informationsstruktur.

## 18.2 Omfang

**REP-001** Brugeren vælger et projekt eller program.

**REP-002** Rapporten skal omfatte alle aktiverede, ikke-slettede risici, som enheden ejer, herunder lukkede risici. Et program må ikke automatisk inkludere projekternes risici.

**REP-003** Kladder må ikke medtages.

**REP-004** MVP'en skal eksportere hele registeret uden brugerdefinerede filtre.

## 18.3 Rapportstruktur

### Del 1: Samlet risikooverblik

- risikomatrice;
- risikoregister;
- fordeling på farvezoner;
- samlet status på handlinger.

### Del 2: Detaljeret risikogennemgang

Én risiko pr. side eller slide med:

- Risk ID og titel;
- Risk Objective;
- Risk Event;
- Cause;
- Consequence;
- kategori;
- status og ansvarlig;
- Inherent Risk;
- Residual Risk;
- eventuel Target Risk;
- handlinger med ansvarlig, deadline og status;
- seneste vurdering;
- næste revurderingsdato.

Rapportoverskrifter og systemtekster skal følge brugerens valgte sprog. Brugerindtastet indhold oversættes ikke.

**REP-005** En risiko vises som udgangspunkt på én side eller slide. Hvis alt indhold ikke kan være der, skal rapportgeneratoren automatisk oprette fortsættelsessider eller -slides. Indhold må ikke forkortes eller udelades.

**REP-006** Tenantadministratoren skal kunne konfigurere et logo og en primærfarve. Samme branding skal anvendes i PDF og PowerPoint inden for et fælles standardlayout.


---

# 19. Sprogunderstøttelse

**I18N-001** MVP'en skal understøtte dansk og engelsk.

**I18N-002** Brugeren skal kunne vælge sprog.

**I18N-003** Valget skal gemmes i brugerprofilen.

**I18N-004** Følgende skal lokaliseres:

- navigation;
- knapper;
- feltnavne;
- hjælpetekster;
- validerings- og fejlmeddelelser;
- systemstatusser;
- standardkategorier, hvor oversættelser findes;
- rapportoverskrifter;
- Excel-skabelonens vejledninger.

**I18N-005** Brugerindtastet tekst må ikke oversættes automatisk.

**I18N-006** Oversættelser skal ligge i separate sprogresurser, eksempelvis via `react-i18next`.

**I18N-007** Nye sprog skal kunne tilføjes uden ændring af forretningslogik og datamodel.

---

# 20. Onboarding og standardkonfiguration

**ONB-001** En ny tenant skal oprettes med en brugbar standardkonfiguration.

Den skal indeholde:

- 5×5-risikomatrice;
- standardfarver;
- standardbeskrivelser for Probability og Impact;
- standardkategorier;
- mulighed for oprettelse af Risk Objectives.

**ONB-002** Virksomhedsadministratoren skal tilbydes en opsætningsguide ved første login.

**ONB-003** Guiden skal kunne springes over.

**ONB-004** Guiden skal kunne åbnes igen senere.

**ONB-005** Guiden skal som minimum kunne konfigurere:

- tenantoplysninger;
- Probability- og Impact-beskrivelser;
- risikoappetit;
- kategorier;
- fælles Risk Objectives.

**ONB-006** Projekter og programmer skal arve tenantens konfiguration, medmindre der oprettes en lokal matrixkopi eller lokale katalogelementer.

**ONB-007** Nye SaaS-tenants skal i MVP oprettes af produktleverandøren via en administrationsfunktion med tenantnavn og første virksomhedsadministrator. Selvbetjent registrering indgår ikke i MVP.

**ONB-008** Standardkonfigurationen skal indlæses fra en versionsstyret, data- eller filbaseret produktskabelon og må ikke være hårdkodet i applikationslogikken.


---

# 21. Konceptuel datamodel

Den senere fysiske PostgreSQL-model bør mindst indeholde følgende entiteter:

| Entitet | Formål |
|---|---|
| `tenants` | Virksomheder |
| `users` | Tenantafgrænsede brugerprofiler fra Entra ID; samme person får en separat profil i hver tenant |
| `tenant_user_roles` | Tenantroller for den tenantafgrænsede brugerprofil |
| `organizational_units` | Programmer og projekter med enhedstype og valgfri programrelation |
| `unit_memberships` | Brugeradgang til program eller projekt |
| `risk_objectives` | Fælles og lokale mål |
| `risk_categories` | Fælles og lokale kategorier |
| `risks` | Fælles risikobeskrivelse og ejerskab |
| `risk_unit_links` | Tilknytning til andre projekter og programmer |
| `risk_assessments` | Versionsstyrede vurderinger pr. enhed |
| `assessment_target_actions` | Referencer fra Target Risk til de planlagte handlinger, der begrunder målet |
| `mitigating_actions` | Fælles og lokale handlinger |
| `action_unit_links` | Enheder berørt af en fælles handling |
| `matrix_configurations` | Tenant- og enhedsmatricer |
| `matrix_versions` | Versioner af matricekonfiguration |
| `matrix_cells` | Farve for hver Probability/Impact-kombination |
| `follow_up_entries` | Opfølgningslog |
| `document_links` | Eksterne dokumentreferencer |
| `import_batches` | Importhistorik og filhash |
| `audit_events` | Teknisk revisionsspor |
| `risk_status_history` | Historik over forretningsstatus, lukning og genåbning |
| `risk_ownership_history` | Historik over ejerskifte |
| `user_anonymization_events` | Sporbar deaktivering/anonymisering uden sletning af historik |
| `tenant_branding` | Logo-reference og primærfarve |
| `retention_policies` | Fremtidige retentionregler; inaktive i MVP |

## 21.1 Centrale relationer

- Tenant 1—N programmer.
- Tenant 1—N projekter.
- Program 1—N projekter, men projektrelationen er valgfri.
- Tenant/program/projekt 1—N Risk Objectives.
- Tenant/program/projekt 1—N kategorier.
- Risiko N—1 ansvarlig enhed.
- Risiko N—M tilknyttede enheder.
- Risiko 1—N vurderingsversioner.
- Vurderingsversion N—1 organisatorisk enhed.
- Risiko 1—N handlinger.
- Risiko 1—N opfølgningsposter.
- Risiko 1—N dokumentlinks.
- Matricekonfiguration 1—N matriceversioner.
- Matriceversion 1—25 celler.

## 21.2 Datamodelinvarianter

Følgende skal håndhæves med databaseconstraints og backendvalidering:

- alle relaterede poster tilhører samme tenant;
- én ansvarlig enhed pr. risiko;
- én kategori pr. risiko;
- ét Risk Objective pr. aktiv risiko;
- Probability og Impact er 1–5;
- 25 entydige celler pr. matriceversion;
- Risk ID er unikt inden for tenant;
- program- og projektkoder er unikke inden for tenant;
- historiske vurderinger må ikke opdateres;
- anvendte Objectives og kategorier må kun deaktiveres;
- soft-deletede data må ikke fremgå af standardforespørgsler.

---

# 22. Centrale brugerflows

## 22.1 Opret og aktiver risiko

1. Brugeren vælger program eller projekt.
2. Brugeren opretter en kladde.
3. Systemet genererer Risk ID.
4. Brugeren udfylder beskrivelse, Objective og kategori.
5. Brugeren angiver Inherent og Residual Risk.
6. Target Risk tilføjes eventuelt.
7. Systemet validerer obligatoriske felter.
8. Brugeren aktiverer risikoen.
9. Risikoen vises på dashboard og i rapportering.

## 22.2 Revurder risiko

1. Brugeren åbner en aktiv risiko.
2. Brugeren redigerer en vurderingskladde.
3. Brugeren angiver begrundelse.
4. Brugeren vælger **Gem vurdering**.
5. Systemet opretter en uforanderlig vurderingsversion.
6. Den nye version bliver aktuel.
7. Dashboard og matrice opdateres.

## 22.3 Opret lokal matrix

1. En administrator åbner enhedens konfiguration.
2. Administratoren kopierer den gældende standardmatrix.
3. Administratoren ændrer en eller flere af de 25 celler.
4. Systemet opretter en ny lokal matrixversion.
5. Aktuelle farver genberegnes.
6. Historiske vurderinger ændres ikke.

## 22.4 Soft delete og gendannelse

1. Brugeren vælger slet.
2. Systemet kræver bekræftelse.
3. Risikoen flyttes til papirkurven.
4. Risikoen forsvinder fra normale visninger.
5. En autoriseret bruger åbner papirkurven og gendanner den.
6. Alle relationer og historik bevares.

---

# 23. Ikke-funktionelle krav

## 23.1 Sikkerhed

- Al kommunikation skal ske via TLS.
- Entra-tokens skal valideres i backend.
- Alle databaseoperationer skal være tenant-afgrænsede.
- Autorisation må ikke baseres på skjulte frontend-elementer.
- Auditposter skal oprettes af en betroet backend.
- Secrets må ikke ligge i frontendkode eller repository.
- Cross-tenant-tests skal indgå i den automatiserede testsuite.

## 23.2 Dataintegritet

- Import skal være transaktionel.
- ID-sekvenser skal være concurrency-sikre.
- Historiske vurderinger skal være uforanderlige.
- Relationer på tværs af tenants skal afvises.
- Vurderinger skal referere til den matrixversion, de blev oprettet under.

## 23.3 Deployment og portabilitet

- Frontend og backend skal kunne containeriseres.
- Miljøspecifik opsætning skal ske via konfiguration og secrets.
- Der må ikke være hårdkodede afhængigheder til leverandørens Azure-tenant.
- Samme kodebase skal kunne bruges til SaaS og dedikeret installation.
- PostgreSQL skal kunne leveres som managed service eller ekstern kundedatabase.

## 23.4 Performance og kapacitet

- MVP'en skal dimensioneres til op til 50 tenants.
- Hver tenant skal understøtte op til 100 brugere, 5.000 risici og 20 samtidige brugere.
- Ved normal belastning skal dashboardet indlæses på højst 3 sekunder.
- Ved normal belastning skal risikoregisteret indlæses på højst 2 sekunder.
- Ved normal belastning skal åbning og gemning af en risiko tage højst 2 sekunder, eksklusive eksterne dokumentkald og rapportgenerering.
- Kravene skal verificeres med realistiske data og dokumenterede belastningstests.

## 23.5 Retention, backup og gendannelse

- Auditlogs, vurderingshistorik og øvrige historiske data opbevares uden automatisk sletning i MVP.
- Datamodellen skal kunne udvides med konfigurerbare retentionregler uden at omskrive forretningsentiteterne.
- Lovpligtig deaktivering og anonymisering skal kunne gennemføres kontrolleret og auditlogges.
- Backup, Point-in-Time Recovery, RPO og RTO skal dokumenteres pr. installationsmodel, når hostingløsningen er valgt.
- Der fastsættes ikke konkrete RPO- eller RTO-mål i MVP-kravspecifikationen.

## 23.6 Vedligeholdelse

- API'et skal versioneres.
- Forretningslogik må ikke ligge alene i React.
- Autorisation, beregninger og audit skal centraliseres i backend.
- Statusser, oversættelser og standarddata skal defineres eksplicit og ikke spredes som fritekstkonstanter.

---

# 24. Minimumsacceptancetest

MVP'en kan først betragtes som klar, når følgende scenarier er bestået:

1. To tenants kan anvende samme installation uden at kunne se hinandens data.
2. En virksomhedsadministrator kan oprette program, projekt og administrator.
3. En bruger kan oprette en kladde og senere aktivere den.
4. En risiko kan ikke aktiveres uden obligatoriske felter.
5. En gemt vurdering bliver historisk uforanderlig.
6. En ændret risikoappetit ændrer aktuelle farver, men ikke historiske farver.
7. En tværgående risiko tælles kun hos den ansvarlige enhed.
8. En tilknyttet enhed kan vedligeholde sin egen vurdering og lokale handlinger.
9. En gennemført handling ændrer ikke automatisk Residual Risk.
10. En soft-deletet risiko kan gendannes med alle relationer.
11. En Excel-import med valideringsfejl efterlader ingen delvise data.
12. Genimport af samme fil udløser en dubletadvarsel.
13. PDF og PowerPoint indeholder samme risici og grundlæggende struktur.
14. Sprogskift ændrer systemtekster, men ikke brugerdata.
15. Manipulation af tenant-, projekt-, risiko- eller bruger-ID i API-kald giver ikke uautoriseret adgang.
16. Risikoscore beregnes som Probability × Impact, mens farven hentes fra den konkrete matrixcelle.
17. En risiko kan aktiveres uden navngiven risikoansvarlig, men ikke uden ansvarlig enhed.
18. Status kan skiftes fleksibelt; lukning kræver begrundelse, og genåbning sætter status til Open.
19. Lukkede risici vises i register, rapport og statusfordeling, men ikke i aktiv matrix eller aktiv farvefordeling.
20. Tilknyttede risici vises i en særskilt fane og er `Not Assessed`, indtil enheden manuelt gemmer sin egen vurdering.
21. Brugere i en tilknyttet enhed kan læse fuld historik, log og dokumentlinks, men kan kun ændre deres lokale vurdering og lokale handlinger.
22. Ejerskifte blokeres, indtil et gyldigt Objective og en gyldig kategori for den nye enhed er valgt; Risk ID og historik bevares.
23. En brugerprofil er tenantafgrænset, og en person med flere tenants har separate profiler og roller.
24. En import kan oprette ukendte lokale Objectives og kategorier efter forhåndsvisning, men ikke ændre fælles kataloger uden virksomhedsadministratorrolle.
25. Gendannelse fra papirkurven bevarer status fra før sletningen.
26. Lange rapporter opretter fortsættelsessider/-slides uden tab eller forkortelse af indhold.
27. Logo og primærfarve anvendes ensartet i både PDF og PowerPoint.
28. Performancekravene i afsnit 23.4 er dokumenteret bestået ved normal belastning.

---

# 25. Afklarede designbeslutninger og resterende implementeringsrammer

De tidligere åbne designpunkter er afklaret således:

| Emne | Beslutning |
|---|---|
| Risikoscore | `Probability × Impact` |
| Risikoansvarlig | Valgfri person; ansvarlig enhed er obligatorisk |
| Handlingsstatusser | Not Started, In Progress, Completed, Cancelled |
| Risikostatus | Fleksible skift mellem Open, Mitigating, Accepted og Closed; lukning kræver begrundelse |
| Lukkede risici | Med i register, rapport og statusfordeling; ude af aktiv matrix og aktiv farvefordeling |
| Tilknyttede risici | Særskilt visning, fuld læseadgang og manuel lokal vurdering |
| Programrapportering | Kun programmets egne risici i MVP |
| Importmatching | Case-insensitivt navn; ukendte værdier kan oprettes lokalt i importflowet |
| Standardkonfiguration | Versionsstyret, data-/filbaseret skabelon, der kan ændres uden kode |
| Tenantoprettelse | Leverandørstyret i SaaS-MVP |
| Entra ID | Central multi-tenant app for SaaS; kundeejet app for dedikeret installation |
| Branding | Logo og primærfarve i fælles PDF-/PowerPoint-layout |
| Retention | Ingen automatisk sletning i MVP; senere konfigurerbar |
| Kapacitet | 50 tenants, 100 brugere, 5.000 risici og 20 samtidige brugere pr. tenant |
| Backup/DR | Fastlægges pr. installationsmodel efter valg af hosting |
| Persondata | Deaktivering og mulighed for anonymisering med bevaret historik |
| Rapportoverflow | Automatisk ekstra side/slide; intet indhold udelades |
| Gendannelse | Bevarer status fra før soft delete |

Følgende er implementeringsrammer, ikke åbne forretningsbeslutninger:

1. Den konkrete Azure-tjenestesammensætning og dermed RPO/RTO fastlægges i arkitekturdokumentet.
2. Logoet gemmes som en ekstern eller objektlagerbaseret reference; filopbevaring i risikomodulet indgår ikke.
3. Standardkategorier og standard-Objectives leveres som versionsstyrede seeddata og kan ændres af produktleverandøren uden kodeændring.
4. Databasen håndhæver tenantintegritet med sammensatte fremmednøgler og constraints; backend supplerer med autorisation og tværtabelvalidering.

---

# 26. Databasekontrakt

Den fysiske PostgreSQL-model i `02-database-schema.sql` skal:

- anvende UUID som tekniske nøgler og `tenant_id` på alle tenantbundne forretningstabeller;
- anvende sammensatte fremmednøgler, hvor det er nødvendigt for at afvise relationer på tværs af tenants;
- modellere program og projekt som én fælles `organizational_units`-tabel med type og valgfri programrelation;
- gemme risikovurderinger som uforanderlige versionsrækker og vurderingslinjer for Inherent, Residual og eventuel Target;
- snapshotte score, farvezone og matrixversion i historiske vurderinger;
- have præcis 25 celler i en publiceret matrixversion, håndhævet ved publiceringsfunktion/trigger og ikke kun i UI;
- modellere soft delete på risici uden at slette relationer;
- gøre auditloggen append-only for almindelige applikationsroller;
- have indeks til tenantafgrænsede opslag, dashboards, register, deadlines, reviewdatoer og aktuelle vurderinger;
- indeholde kommentarer, constraints og triggerfunktioner for de vigtigste invarianter;
- undgå Row Level Security som eneste sikkerhedsmekanisme; applikationen skal fortsat håndhæve autorisation. Hvis RLS aktiveres senere, skal det være defense-in-depth.

---

# 27. Samlet MVP-definition

MVP'en er en multi-tenant React/FastAPI/PostgreSQL-applikation, hvor virksomheder kan administrere programmer, projekter, brugere og risici med Microsoft Entra ID-login. Risici beskrives struktureret, vurderes med Inherent, Residual og eventuel Target Risk og vises i en konfigurerbar 5×5-matrice. Løsningen understøtter tværgående risici med lokale vurderinger, handlinger, historik, opfølgning, dokumentlinks, Excel-import, dashboard samt brandet eksport til PDF og PowerPoint. Risikoscore beregnes som Probability × Impact, mens farven bestemmes af den konfigurerede matrixcelle.

SharePoint fungerer som valgfri indgang og dokumentplatform, men applikationen kan anvendes og deployes uafhængigt af SharePoint. Tenant-isolation, autorisation og audit håndhæves i backend og database.

## MVP-ændringsbeslutning: Synkron import og eksport

- **SYNC-001** Excel-preview, bekræftet atomisk Excel-import og PDF/PowerPoint-generering udføres synkront af FastAPI i samme HTTP-request.
- **SYNC-002** MVP indeholder ingen baggrundsworker, jobkø, Azure Service Bus, transactional outbox, jobstatus-endpoints eller polling.
- **SYNC-003** UI viser ventetilstand og håndterer timeout og fejl. Der må ikke oprettes delvise forretningsdata ved mislykket import.
- **SYNC-004** Serveren skal håndhæve størrelses-/tidsgrænser for import og rapportering og returnere tydelige fejl ved overskridelse.
- **SYNC-005** Asynkron behandling kan tilføjes i en senere version efter særskilt arkitektur- og API-beslutning.

## Contract revision CR-2026-12-03
- Assessment drafts are persisted via GET/PUT/DELETE `/risks/{riskId}/assessment-drafts` and saved assessments remain immutable.
- Tenant onboarding completion or skipping is an administrator-only explicit operation.
- GDPR anonymization requires privileged audited operation preserving anonymous historical references.
- Dashboard lists due/overdue actions and reviews; linked-unit assessments expose NOT_ASSESSED until manually saved.
- `GET /me` must resolve tenant memberships prior to tenant selection via restricted identity resolver; no tenant header required.
- `tenant_role` values are `tenant_admin`/`member`, mapped to API TENANT_ADMIN/MEMBER.
- Synchronous import preview persists validated staging rows; confirmation reads staged data and commits atomically.

## Godkendte kontraktbeslutninger 2026-12-03
- Linked-unit vurdering gemmes som POST, opretter immutable version og returnerer HTTP 201.
- POST-mutationer kræver idempotency key; draft-redigering bruger If-Match og version.
- Audit-event kan have `unit_id`, men tenant-audit er kun for virksomhedsadministrator i MVP.
- Unit code kan ikke ændres efter oprettelse. Genåbning sætter altid Open.
- Import-preview udløber på `expires_at`; bekræftelse efter udløb afvises.
