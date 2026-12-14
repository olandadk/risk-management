---
title: "Operatørguide – Risk Management Platform"
subtitle: "Praktisk vejledning til kundeonboarding, domæneopsætning og daglig drift"
version: "1.0"
date: "2026-12-14"
audience: "Platformoperatør"
---

# Operatørguide – Risk Management Platform

## 1. Din rolle og dit ansvar

Som platformoperatør står du for at klargøre nye kundevirksomheder, tilknytte eventuelle kundedomæner og sikre, at platformen kører stabilt.

* **Streng dataadskillelse:** Platformen beskytter alle kundedata med Row-Level Security (RLS). Du har adgang til Azure-drift og logs, men **ikke** til kundernes risikodata.
* **Ingen selvregistrering:** Nye kunder oprettes udelukkende af dig via et provisioneringsjob. Når den første virksomhedsadministrator er oprettet, overtager kunden selv al videre bruger- og risikoadministration.

---

## 2. Opgave 1: Opret ny kundevirksomhed

### Trin 1: Indhent oplysninger fra kunden
Før du opretter en kunde, skal du modtage disse oplysninger fra kundens kontaktperson:

| Oplysning | Krav / Format | Eksempel |
| :--- | :--- | :--- |
| **Virksomhedskode (`code`)** | 2–31 tegn (`A-Z`, `0-9`, `_`, `-`), entydig og fast efter oprettelse | `OLANDA` |
| **Virksomhedsnavn (`name`)** | Virksomhedens visningsnavn | `Olanda ApS` |
| **Entra Tenant ID (`tid`)** | GUID for kundens Microsoft Entra ID | `3d587d5b-7e61-4f43-ba2d-24343f1ff059` |
| **Første admins Object ID (`oid`)** | GUID for den første administrator i Entra ID | `8f9f85e1-f89a-4046-b402-8f3b7b55a808` |
| **Første admins navn & e-mail** | Visningsnavn (obligatorisk) og e-mail (valgfri) | `Lars` / `lars@olanda.dk` |
| **Standardsprog** | `da` (dansk) eller `en` (engelsk) | `da` |

> **Forudsætning:** Kundens IT-administrator skal have givet *Admin Consent* til den centrale Entra-app (`a1ac6fdb-8a07-4234-8b19-2bba841931fb`) – eller have leveret et dedikeret Client ID ved en særskilt installation.

---

### Trin 2: Kør provisioneringsjobbet
Log ind i Azure CLI (`az login`), tilpas værdierne herunder, og kør kommandoen:

```bash
RG="rg-risk-prod"
JOB="job-risk-prod-provision"

# 1. Sæt kundeoplysninger på jobbet
az containerapp job update -g "$RG" -n "$JOB" -o none --set-env-vars \
  "RISK_PROVISION_CODE=OLANDA" \
  "RISK_PROVISION_NAME=Olanda ApS" \
  "RISK_PROVISION_ENTRA_DIRECTORY_ID=3d587d5b-7e61-4f43-ba2d-24343f1ff059" \
  "RISK_PROVISION_ADMIN_OBJECT_ID=8f9f85e1-f89a-4046-b402-8f3b7b55a808" \
  "RISK_PROVISION_ADMIN_DISPLAY_NAME=Lars" \
  "RISK_PROVISION_ADMIN_EMAIL=lars@olanda.dk" \
  "RISK_PROVISION_ADMIN_LANGUAGE=da"

# 2. Start jobbet og vent på afslutning
EXEC=$(az containerapp job start -g "$RG" -n "$JOB" --query name -o tsv)
while S=$(az containerapp job execution show -g "$RG" -n "$JOB" \
  --job-execution-name "$EXEC" --query properties.status -o tsv) \
  && [[ "$S" != "Succeeded" && "$S" != "Failed" && "$S" != "Stopped" ]]; do
  echo "  $EXEC: $S"
  sleep 5
done
echo "$EXEC: $S"

# 3. Fjern kundeoplysninger fra jobkonfigurationen igen (obligatorisk)
az containerapp job update -g "$RG" -n "$JOB" -o none --remove-env-vars \
  RISK_PROVISION_CODE RISK_PROVISION_NAME RISK_PROVISION_ENTRA_DIRECTORY_ID \
  RISK_PROVISION_ADMIN_OBJECT_ID RISK_PROVISION_ADMIN_DISPLAY_NAME \
  RISK_PROVISION_ADMIN_EMAIL RISK_PROVISION_ADMIN_LANGUAGE \
  RISK_PROVISION_DEDICATED_ENTRA_CLIENT_ID