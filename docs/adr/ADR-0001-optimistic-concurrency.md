# ADR-0001 – Optimistisk samtidighed med `If-Match` og `row_version` (CP-03)

**Status:** GODKENDT – produktejer 2026-12-12 (`CR-2026-12-12-fase0-closure`)
**Dato:** 2026-12-12 (Fase 0)
**Løser:** `CP-03` (06-implementation-guide.md §4); omfatter delfund `F0-04` (docs/contract-register.md)
**Blokerer:** Alle muterende operationer med `If-Match`, første gang `updateTenant` i Fase 3.

> Dette ADR opfinder ingen nye felter, headers, statuskoder eller tabeller. Det samler regler, der allerede står i kontrakterne, og markerer de punkter, hvor kontrakterne ikke er entydige.

## Kontekst

| Kilde | Kontraktpunkt |
|---|---|
| `02-database-schema.sql` | Mutable tenant-entiteter har `row_version bigint NOT NULL DEFAULT 1 CHECK (row_version > 0)`. `bump_row_version()` (linje 1854) sætter `NEW.row_version := OLD.row_version + 1` i en BEFORE UPDATE-trigger. |
| `04-api-spec.yaml` | `components.parameters.IfMatch`: header `If-Match`, `required: true`, »Current integer resource version, optionally quoted« (fx `"3"`). Ressourcer eksponerer `version: integer, minimum: 1`. Respons `412 PreconditionFailed`: »If-Match does not match the current version«. Fejl er `application/problem+json` (`Problem`). Ingen `ETag`-responseheader er defineret. |
| `06` §4 CP-03 | »Atomisk CAS-opdatering med `WHERE row_version = expected`, kontrollér affected rows, følg OpenAPI-fejlkontrakten. Test samtidige opdateringer.« |
| `CLAUDE.md` §3 | CAS-tjek i `backend/app/application/`; klienten sender `If-Match` på `PATCH`/`PUT`/`DELETE`. |

## Foreslået beslutning

1. **Mapping:** API-feltet `version` er værdien af databasekolonnen `row_version`. Der indføres ingen ny kolonne eller header.
2. **Klient:** Klienten læser `version` fra seneste respons-body og sender den i `If-Match` på de operationer, hvor OpenAPI deklarerer `IfMatch`. Den genererede klient sender ikke headeren på operationer, hvor OpenAPI ikke deklarerer den (se F0-04).
3. **Parsing:** `If-Match` accepteres som heltal ≥ 1, med eller uden omsluttende anførselstegn. `*` accepteres kun dér, hvor OpenAPI udtrykkeligt tillader det (`upsertAssessmentDraft` ved oprettelse). Andre værdier (weak `W/`, lister, ikke-heltal) afvises som valideringsfejl.
4. **Atomisk CAS i application-laget, i samme transaktion som audit:**
   ```sql
   UPDATE <tabel>
      SET ...
    WHERE id = :id
      AND tenant_id = :validated_tenant_id   -- plus RLS via SET LOCAL app.tenant_id
      AND row_version = :expected
   RETURNING row_version;
   ```
   Triggeren øger `row_version`; den nye værdi returneres som `version`. Ingen læs-sammenlign-skriv i to trin.
5. **0 påvirkede rækker:** Skeln med et efterfølgende tenant-scopet opslag i samme transaktion:
   - rækken findes ikke / anden tenant / soft-deleted, hvor kontrakten siger 404 → `404 NotFound` (ingen informationslækage);
   - rækken findes med anden `row_version` → `412 PreconditionFailed` som `Problem`.
6. **Manglende `If-Match`** på en operation, hvor den er `required: true` → valideringsfejl jf. OpenAPI (`400`/`422`, som operationen deklarerer). *Ikke* `428`, da `428` ikke findes i kontrakten.
7. **Tests (Fase 2/3+):** To samtidige transaktioner med samme `expected` → præcis én lykkes, den anden får 412; korrekt `version` efter opdatering; cross-tenant-ID giver 404 og ikke 412; audit skrives ikke ved 412.

## Punkter afgjort af produktejer 2026-12-12

- F0-04a: `412 PreconditionFailed` er tilføjet på `upsertAssessmentDraft` og `deleteAssessmentDraft`.
- F0-04b: Tilsigtet. `updateMyPreferences`, `deleteRiskUnitLink` og `deleteDocumentLink` har ingen `If-Match`; `CLAUDE.md` §3 er præciseret.
- F0-04c: Ikke særskilt besluttet. Kontrakten er gældende: `*` beskrives kun ved første oprettelse via PUT.

## Oprindelige spørgsmål (historik)

| Ref | Spørgsmål |
|---|---|
| F0-04a | `upsertAssessmentDraft` (PUT) og `deleteAssessmentDraft` (DELETE) kræver `If-Match`, men deklarerer ingen `412`. Skal `412` tilføjes i OpenAPI (anbefalet), eller skal versionskonflikt her returneres som `409 Conflict`? |
| F0-04b | `updateMyPreferences` (PATCH), `deleteRiskUnitLink` (DELETE) og `deleteDocumentLink` (DELETE) har ingen `If-Match`. Er det tilsigtet (last-write-wins / idempotent sletning), så `CLAUDE.md` §3 skal præciseres til »hvor OpenAPI deklarerer `If-Match`«? |
| F0-04c | Bekræft at `If-Match: *` kun er tilladt ved oprettelse af assessment draft. |

## Konsekvenser

- Ingen ændring af SQL eller migrationer.
- Ingen ændring af OpenAPI, medmindre F0-04a/b besluttes som kontraktrettelse (kræver CR, ny hash og manifestopdatering).
- Generisk CAS-hjælper i `backend/app/application/` (Fase 2/3), genbrugt af alle muterende use cases.
