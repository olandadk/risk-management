---
title: "Brugerguide – Risk Management"
subtitle: "Praktisk vejledning til risikoidentifikation, vurdering, tiltag og rapportering"
version: "1.0"
date: "2026-12-14"
audience: "Risikoejere, projektdeltagere og enhedsadministratorer"
---

# Brugerguide – Risk Management

## 1. Velkommen og risikorejsen fra A til Z

**Risk Management** hjælper programmer og projekter med at identificere, vurdere og nedbringe risici på en ensartet og sporbar måde.

### 1.1 Livscyklus for en risiko
En risiko bevæger sig gennem følgende faste statusser:

| Status | Betydning |
| :--- | :--- |
| **Kladde** | Foreløbig registrering med tildelt Risk ID. Indgår endnu ikke i overblik eller rapporter. |
| **Open** | Risikoen er aktiveret og aktivt under overvågning. |
| **Mitigating** | Der arbejdes aktivt på mitigerende handlinger for at reducere risikoen. |
| **Accepted** | Risikoen er formelt accepteret på det nuværende niveau. |
| **Lukket** | Risikoen er ikke længere aktuel (bevares i historikken og kan genåbnes senere). |

### 1.2 Forskellen på Bruger og Enhedsadministrator
* **Bruger:** Kan oprette risici, udfylde og gemme vurderinger, oprette mitigerende handlinger, skrive i opfølgningsloggen, tilføje dokumentlinks, importere fra Excel og generere rapporter.
* **Enhedsadministrator:** Har derudover adgang til at administrere enhedens **Medlemmer**, tilpasse enhedens lokale **Risikomatrice**, lokale **Risikokategorier** og **Risk Objectives**, overføre ejerskab af risici samt flytte risici til **Papirkurv**.

---

## 2. Trin 1: Vælg program eller projekt og dan overblik

### 2.1 Skift mellem programmer og projekter
1. Log ind med **Log ind med Microsoft**.
2. Hvis du har adgang til flere programmer eller projekter, vælger du den ønskede enhed på siden **Vælg program eller projekt** (eller via **Skift** øverst i skærmbilledet).
3. Hvis du har adgang til flere virksomheder, skifter du under **Brugermenu → Skift virksomhed**.

### 2.2 Overblik (Dashboard)
Når du åbner en enhed, lander du på **Overblik**, som viser status for enhedens egne, aktiverede risici (kladder, slettede og tilknyttede risici fra andre enheder tælles ikke med her):

* **Nøgletal:** Viser antal **Aktive risici**, **Røde aktive risici**, **Overskredne revurderinger** og **Overskredne handlinger**.
* **Risikomatrice:** Klik på **Inherent**, **Residual** eller **Target** for at skifte visning i 5×5-matricen, og klik på et felt for at se de konkrete risici i cellen.
* **Handlingsdeadlines og Revurderinger:** Viser kommende og overskredne deadlines øverst, så du straks kan se, hvad der kræver opfølgning.

> `[Skærmbillede 1: Overblik (Dashboard) med nøgletal, risikomatrice og deadlines]`

---

## 3. Trin 2: Opret og aktivér en risiko

### 3.1 Opret en risikokladde
1. Gå til **Risici** i venstremenuen, og klik på **Opret risiko**.
2. Indtast en kort **Titel** og eventuelt en **Foreløbig Risk Event**.
3. Klik på **Opret kladde**. Risikoen tildeles straks et permanent, fortløbende **Risk ID** (f.eks. `ERP26-001`).

### 3.2 Udfyld og aktivér risikoen
Åbn risikoen og udfyld sektionen **Overblik**:
* **Risk Objective:** Vælg det mål, som risikoen påvirker.
* **Risikokategori:** Vælg præcis én kategori (f.eks. *Tidsplan* eller *Leverandør*).
* **Risk Event:** Beskriv *hvad* der kan ske.
* **Cause:** Beskriv *hvorfor* hændelsen kan ske.
* **Consequence:** Beskriv *hvad følgen bliver*, hvis hændelsen indtræffer.
* **Risikoansvarlig** og **Næste revurdering:** Udpeg den ansvarlige og dato for næste planlagte gennemgang.

Når de obligatoriske oplysninger samt både **Inherent Risk** og **Residual Risk** er gemt (se Trin 3), viser boksen **Klar til aktivering?** alle punkter som opfyldt. Klik på **Aktivér risiko** for at sætte risikoen i drift.

> `[Skærmbillede 2: Risikodetaljer med sektionerne Overblik, Vurdering, Handlinger, Opfølgning og Dokumenter]`

---

## 4. Trin 3: Vurdér risikoen (Inherent, Residual og Target Risk)

Under fanen **Vurdering** vurderer du risikoen ved at vælge **Sandsynlighed (Probability)** (1–5) og **Konsekvens (Impact)** (1–5) samt skrive en **Begrundelse**:

1. **Inherent Risk (Iboende risiko):** Risikoens niveau *før* eksisterende eller planlagte kontroller tages i betragtning.
2. **Residual Risk (Restrisiko):** Risikoens aktuelle niveau *med* de nuværende kontroller på plads.
3. **Target Risk (Målrisiko):** Det forventede risikoniveau, når planlagte mitigerende handlinger er gennemført. *(Kræver at der først er oprettet mindst én mitigerende handling under Handlinger).*

### Farvezoner og uforanderlig historik
* Kombinationen af *Probability* og *Impact* placerer automatisk risikoen i en af fire farvezoner: **Grøn**, **Gul**, **Orange** eller **Rød**.
* Du kan gemme en vurdering midlertidigt med **Gem kladde** eller låse den med **Gem vurdering**.
* **Vigtigt:** En gemt vurdering bliver gældende med det samme og kan **ikke** redigeres bagefter – alle tidligere vurderinger bevares i **Vurderingshistorik**.

> `[Skærmbillede 3: Vurderingskort for Inherent, Residual og Target Risk på 5×5-matricen]`

---

## 5. Trin 4: Mitigerende handlinger, opfølgning og dokumenter

### 5.1 Mitigerende handlinger (Handlinger)
Under fanen **Handlinger** klikker du på **Ny handling** for at oprette tiltag, der nedbringer risikoen:
* Udfyld **Beskrivelse**, **Ansvarlig**, **Deadline**, **Forventet effekt** og **Status** (*Not Started*, *In Progress*, *Completed*, *Cancelled*).
* **Scope (Fælles vs. Lokal):**
  * **Fælles:** Vedligeholdes af den enhed, der ejer risikoen.
  * **Lokal:** Gælder specifikt for én enhed (bruges også af tilknyttede enheder).
* *Bemærk:* Når en handling sættes til *Completed*, ændres risikovurderingen ikke automatisk – opdatér selv **Residual Risk**, når effekten er opnået.

### 5.2 Opfølgningslog (Opfølgning)
Under **Opfølgning** dokumenterer du løbende møder, beslutninger og statusopdateringer:
* Vælg **Type** (*Observation*, *Beslutning*, *Statusopdatering*, *Opfølgning* eller *Kommentar*), skriv din tekst, og klik på **Tilføj logpost**.
* Bruger og tidspunkt registreres automatisk i omvendt kronologisk rækkefølge.

### 5.3 Dokumentlinks (Dokumenter)
Under **Dokumenter** kan du tilknytte henvisninger til underliggende materiale i f.eks. SharePoint eller Teams:
* Klik på **Tilføj link**, angiv **Titel**, en gyldig `https://`-**URL** og valgfri **Dokumenttype**.
* Selve filen forbliver i det eksterne system og følger det eksterne systems adgangsrettigheder.

---

## 6. Trin 5: Samarbejde på tværs, Excel-import og rapportering

### 6.1 Tilknyttede enheder og overførsel af ejerskab
* **Tilknyttede enheder:** Hvis en risiko i dit projekt også påvirker et andet projekt eller program, kan du tilknytte den anden enhed på risikoens overblik. Den tilknyttede enhed får fuld læseadgang og kan oprette sin egen lokale vurdering og lokale handlinger, mens risikoen kun tælles én gang i statistikken hos den ansvarlige enhed.
* **Overfør ejerskab:** En enhedsadministrator kan overføre ejerskabet af en risiko til en anden enhed uden at miste Risk ID eller historik.

### 6.2 Masseoprettelse via Importér Excel
Har du mange risici i et regneark, kan du importere dem samlet under **Import** (eller **Risici → Importér Excel**):
1. **Trin 1 – Skabelon og fil:** Download den officielle skabelon (**Download Excel-skabelon** med arkene *Risks* og *Mitigating Actions*), udfyld den uden makroer eller formler, og upload `.xlsx`-filen (maks. 5 MB).
2. **Trin 2 – Validering:** Systemet kontrollerer alle rækker for blokerende fejl og advarsler.
3. **Trin 3 – Forhåndsvisning:** Eventuelle ukendte kategorier eller Risk Objectives matches til eksisterende værdier eller oprettes lokalt for enheden.
4. **Trin 4 – Bekræftelse:** Klik på **Importér**. Hele importen gennemføres samlet – hvis noget fejler, oprettes ingen halve data.

> `[Skærmbillede 4: Importér Excel – Trin 3: Forhåndsvisning og match af katalogværdier]`

### 6.3 Papirkurv og gendannelse
* Flyttes en risiko til **Papirkurv**, skjules den fra risikoregister, overblik og rapporter, men slettes aldrig permanent.
* Under **Papirkurv** i venstremenuen kan du til enhver tid klikke på **Gendan**, hvorefter risikoen vender tilbage med sin tidligere status og fulde historik.

### 6.4 Generér rapporter (PDF og PowerPoint)
Under **Rapporter** i venstremenuen kan du eksportere en samlet risikorapport for den valgte enhed:
1. Vælg **Enhed**, **Format** (**PDF** eller redigerbar **PowerPoint (.pptx)**) og **Sprog for systemtekster** (**Dansk** eller **English**).
2. Klik på **Generér rapport**.
3. Rapporten indeholder både et samlet ledelsesoverblik (matrix, nøgletal, farvefordeling og handlingsstatus) og en detaljeret gennemgang af hver enkelt aktiveret risiko (inkl. lukkede risici, men uden kladder).

> `[Skærmbillede 5: Rapporter – valg af PDF eller PowerPoint (.pptx) med forhåndsvisning]`

---

## 7. Hurtig tjekliste for risikoejere

- [ ] Oprettet risikoen som kladde og udfyldt **Risk Event**, **Cause**, **Consequence**, **Kategori** og **Risk Objective**.
- [ ] Gemt både **Inherent Risk** og **Residual Risk** med tydelig begrundelse og aktiveret risikoen.
- [ ] Oprettet konkrete **Mitigerende handlinger** med ansvarlig og deadline for alle røde og orange risici.
- [ ] Dokumenteret status og beslutninger i **Opfølgningsloggen** ved hver revurdering.
- [ ] Genereret opdateret **PDF- eller PowerPoint-rapport** før styregruppe- eller projektmøde.