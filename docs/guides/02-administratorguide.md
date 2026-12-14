---
title: "Administratorguide – Risk Management"
subtitle: "Opsætning af virksomhed, risikomatrice, programmer, projekter og brugeradgang"
version: "1.0"
date: "2026-12-14"
audience: "Virksomhedsadministrator"
---

# Administratorguide – Risk Management

## 1. Velkommen og overblik over dit ansvar

Som **Virksomhedsadministrator** har du ansvaret for at opsætte og vedligeholde virksomhedens fælles rammer for risikostyring – herunder risikomatricen, fælles kategorier og mål, oprettelse af programmer og projekter samt administration af brugere og roller.

### 1.1 Roller i Risk Management
Adgangen i løsningen er opdelt i to niveauer – **virksomhedsniveau** og **enhedsniveau** (program eller projekt):

| Rolle | Niveau | Ansvar og rettigheder |
| :--- | :--- | :--- |
| **Virksomhedsadministrator** | Virksomhed | Opsætter virksomhedens navn, rapportbranding, standardrisikomatrice, fælles risikokategorier og fælles Risk Objectives. Opretter programmer og projekter samt tilføjer, deaktiverer og anonymiserer brugere. Har adgang til virksomhedens samlede **Auditlog**. |
| **Medlem** | Virksomhed | Har adgang til virksomheden, men kan kun se og arbejde i de konkrete programmer og projekter, hvor vedkommende er tilføjet. |
| **Enhedsadministrator** | Program / Projekt | Styrer medlemmer, lokal risikomatrice, lokale kategorier/objectives og kan overføre eller lukke risici i den pågældende enhed. |
| **Bruger** | Program / Projekt | Opretter, vurderer og opdaterer risici, mitigerende handlinger og opfølgning i den pågældende enhed. |

> **Vigtigt princip:** En bruger skal både være oprettet som bruger i **virksomheden** og være tildelt adgang til mindst ét **program eller projekt** for at kunne arbejde med risici.

---

## 2. Use-case 1: Første login og Opsætningsguiden (7 trin)

Når din virksomhed er oprettet af leverandøren, logger du ind første gang og gennemgår **Opsætningsguiden** for at fastlægge jeres fælles standarder.

### Trin 1: Log ind med Microsoft
1. Åbn virksomhedens login-adresse (f.eks. `https://risk.olanda.dk`).
2. Klik på **Log ind med Microsoft**, og log ind med din organisationskonto (Microsoft Entra ID).
3. Øverst i brugerfladen kan du til enhver tid skifte sprog mellem **Dansk** og **English** under **Sprog**.

> `[Skærmbillede 1: Login-skærmen med knappen "Log ind med Microsoft"]`

### Trin 2: Gennemgå de 7 trin i Opsætningsguiden
Ved første login tilbydes du automatisk at starte guiden (du kan også altid åbne den igen under **Virksomhed → Opsætningsguide** i venstremenuen). Hvert trin gemmes for sig:

1. **Trin 1 – Virksomhedsoplysninger:**
   Kontrollér eller tilpas **Virksomhedens navn**, som vises øverst i applikationen og i alle genererede rapporter. Klik på **Gem** og derefter **Næste**.
2. **Trin 2 – Probability-labels:**
   Tilpas navne og beskrivelser for de fem sandsynlighedsniveauer (`Niveau 1` til `Niveau 5`). Begge sprog (**Label (dansk)** og **Label (engelsk)**) skal være udfyldt, før der kan gemmes.
3. **Trin 3 – Impact-labels:**
   Tilpas navne og beskrivelser for de fem konsekvensniveauer (`Niveau 1` til `Niveau 5`) på både dansk og engelsk.
4. **Trin 4 – Matrixfarver:**
   Vælg farvezone (**Grøn**, **Gul**, **Orange** eller **Rød**) for hver af de 25 celler i 5×5-matricen. Farverne afspejler virksomhedens risikoappetit.
5. **Trin 5 – Fælles risikokategorier:**
   Opret de risikokategorier, som alle programmer og projekter kan vælge imellem (f.eks. *Tidsplan*, *Økonomi*, *Leverandør*, *IT & Sikkerhed*). Hver risiko tildeles præcis én kategori.
6. **Trin 6 – Fælles Risk Objectives:**
   Opret de fælles mål (Risk Objectives), som risici kan påvirke (f.eks. *Levering til aftalt tid*, *Overholdelse af budget*, *Driftssikkerhed*).
7. **Trin 7 – Opsummering:**
   Gennemgå standardrisikomatricen og antallet af aktive kategorier og Risk Objectives, og klik på **Afslut guide**.

> `[Skærmbillede 2: Opsætningsguide – Trin 4: Matrixfarver (5×5 risikomatrix)]`

---

## 3. Use-case 2: Tilpas Rapportbranding

Under **Virksomhed → Rapportbranding** tilpasser du det visuelle udtryk på virksomhedens risikorapporter:

1. **Logo (https-adresse):** Indtast en offentligt tilgængelig `https://`-adresse til virksomhedens logo (der uploades ikke filer direkte til platformen). *Bemærk: Logoet vises i forhåndsvisningen, mens selve PDF- og PowerPoint-rapporterne anvender virksomhedens navn og primærfarve.*
2. **Primærfarve:** Angiv virksomhedens primærfarve i hex-format (`#RRGGBB`, f.eks. `#0F4C81`), eller lad feltet stå tomt for at bruge systemets standardfarve.
3. Kontrollér resultatet i **Forhåndsvisning** til højre, og klik på **Gem**.

> `[Skærmbillede 3: Rapportbranding med farvevalg og forhåndsvisning]`

---

## 4. Use-case 3: Opret programmer og projekter

Al risikostyring foregår inden for et **Program** eller et **Projekt** (samlet kaldet en *enhed*). Et projekt kan valgfrit tilknyttes et overordnet program.

### Sådan opretter du en ny enhed
1. Gå til **Virksomhed → Administrér programmer og projekter** i venstremenuen.
2. Klik på **Opret program eller projekt**.
3. Udfyld felterne:
   * **Type:** Vælg **Program** eller **Projekt**.
   * **Navn:** Enhedens fulde navn (f.eks. *ERP-modernisering 2026*).
   * **Kode:** En kort, unik kode på 2–20 tegn med store bogstaver, tal, bindestreg eller understregning (f.eks. `ERP26`). **Bemærk:** Koden indgår i alle risiko-ID'er i enheden (f.eks. `ERP26-001`) og kan **ikke** ændres efter oprettelse.
   * **Program** *(kun for projekter)*: Vælg eventuelt det program, projektet hører under.
   * **Beskrivelse:** Kort beskrivelse af enhedens formål.
   * **Første administrator:** Udpeg den bruger, der skal være enhedens første **Enhedsadministrator**.
4. Klik på **Opret**.

> `[Skærmbillede 4: Dialogboksen "Opret program eller projekt"]`

---

## 5. Use-case 4: Administrér brugere og roller

Nye brugere skal allerede eksistere i jeres **Microsoft Entra ID**, før de kan tilføjes i Risk Management.

### 5.1 Tilføj en ny bruger til virksomheden
1. Find brugerens **Entra objekt-ID (GUID)** i Microsoft Entra ID (under *Users → Profile → Object ID*).
2. Gå til **Virksomhed → Brugere og roller**, og klik på **Tilføj bruger**.
3. Indtast **Visningsnavn**, **E-mail** og **Entra objekt-ID**, og vælg virksomhedsrollen (**Medlem** eller **Virksomhedsadministrator**).
4. Klik på **Tilføj**.

### 5.2 Giv brugeren adgang til et program eller projekt
Når brugeren er oprettet i virksomheden, skal vedkommende tilføjes til de relevante enheder:
1. Skift til det ønskede program eller projekt via vælgeren øverst (**Vælg program eller projekt → Skift**).
2. Gå til **Medlemmer** i venstremenuen, og klik på **Tilføj medlem**.
3. Vælg brugeren, vælg enhedsrollen (**Bruger** eller **Enhedsadministrator**), og klik på **Tilføj**.

### 5.3 Når en medarbejder skifter rolle eller fratræder
Under **Virksomhed → Brugere og roller** har du tre muligheder på hver bruger:

* **Skift rolle:** Skift mellem *Medlem* og *Virksomhedsadministrator*. (Systemet sikrer, at der altid er mindst én aktiv virksomhedsadministrator).
* **Deaktivér / Genaktivér:** Fjerner øjeblikkeligt brugerens adgang til virksomheden ved fratrædelse eller orlov, mens al risikohistorik og sporbarhed bevares. Brugeren kan genaktiveres senere.
* **Anonymisér (GDPR-sletning):** Fjerner permanent brugerens navn, e-mail og kobling til Microsoft Entra ID og erstatter dem med en anonym reference, så lovpligtig risikohistorik og auditspor forbliver intakte.
  1. Klik på **Anonymisér** ud for den pågældende bruger.
  2. Indtast en **Begrundelse** (f.eks. sagsnummer på sletningsanmodning) – begrundelsen gemmes i anonymiseringsloggen.
  3. Bekræft med **Anonymisér permanent**. *Handlingen kan ikke fortrydes.*

> `[Skærmbillede 5: Brugere og roller med handlingerne Skift rolle, Deaktivér og Anonymisér]`

---

## 6. Use-case 5: Løbende governance og kontrol

### 6.1 Opdatering af standardrisikomatrice
Hvis virksomheden ændrer sin risikoappetit eller sine skalaer, kan du redigere matricen under **Virksomhed → Standardrisikomatrice → Redigér matrix**.

Når du klikker på **Publicér ny version**, sker følgende:
* Der oprettes en ny versionsnummereret matrix (gælder straks for alle enheder, der arver standardmatricen).
* Aktuelle farvezoner på eksisterende risici genberegnes automatisk efter den nye matrix, mens selve tallene for *Probability* og *Impact* forbliver uændrede.
* Allerede gemte historiske vurderinger beholder deres oprindelige matrixversion og farve.

### 6.2 Vedligeholdelse af fælles kataloger
Under **Virksomhed → Fælles risikokategorier** og **Virksomhed → Fælles Risk Objectives** kan du oprette nye værdier eller redigere eksisterende.
* Værdier, der allerede er brugt på risici, kan **ikke** slettes, men kan **deaktiveres** (**Deaktivér**).
* En deaktiveret værdi kan ikke længere vælges på nye risici, mens eksisterende risici beholder værdien med mærket *Inaktiv*.

### 6.3 Kontrol i Auditloggen
Under **Virksomhed → Auditlog** har du fuldt indblik i det tekniske, uforanderlige revisionsspor for alle ændringer i virksomheden (hvem der har ændret hvad og hvornår).
* Du kan filtrere på **Fra dato**, **Til og med dato**, aktør, objekttype eller enhed.
* Klik på **Detaljer** på en række for at se **Før**- og **Efter**-værdier samt det tilhørende **Korrelations-ID**.

> `[Skærmbillede 6: Auditlog med filtre og detaljevisning af Før/Efter-værdier]`

---

## 7. Tjekliste for virksomhedsadministratoren

- [ ] Logget ind med Microsoft Entra ID og gennemført de 7 trin i **Opsætningsguiden**.
- [ ] Konfigureret virksomhedens navn og primærfarve under **Rapportbranding**.
- [ ] Oprettet virksomhedens **Programmer og projekter** med unikke koder og første enhedsadministratorer.
- [ ] Tilføjet brugere under **Brugere og roller** og tildelt dem adgang under **Medlemmer** i deres respektive projekter/programmer.
- [ ] Sikret at der er udpeget mindst to aktive **Virksomhedsadministratorer** af hensyn til backup.