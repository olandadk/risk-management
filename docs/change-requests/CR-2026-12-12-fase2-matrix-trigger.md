```text
CR-ID: CR-2026-12-12-fase2-matrix-trigger
Status: GODKENDT – produktejer 2026-12-12; Løsning A; implementeret ved Alembic-revision 0003
Titel: Tvetydig variabel `row_version` i prevent_published_matrix_component_change() (F2-05)
Baggrund:
  Under Fase 2 (docs/change-requests/plan-2.md) blev 02-database-schema.sql kørt på ren
  PostgreSQL 16 via Alembic (07 stopkriterie 1 / F-015). Triggerfunktionen
  prevent_published_matrix_component_change() (02 linje 1063–1092) erklærer
      DECLARE row_version uuid;
  og kører
      SELECT status INTO version_status FROM matrix_versions
       WHERE tenant_id = row_tenant AND id = row_version;
  »Contract extension v2« (02 linje 1850ff.) tilføjede kolonnen matrix_versions.row_version.
  PL/pgSQL (standard plpgsql.variable_conflict = error) afviser derfor sætningen:
      ERROR 42702: column reference "row_version" is ambiguous
  Triggeren er BEFORE INSERT OR UPDATE OR DELETE på matrix_cells og matrix_level_labels
  (trg_matrix_cells_immutable, trg_matrix_labels_immutable). Konsekvens: INGEN matrixceller
  eller labels kan skrives af nogen rolle med standardindstillinger. Dermed kan ingen
  matrixversion publiceres (kræver 25 celler/10 labels), ingen vurdering gemmes (kræver gældende
  publiceret matrix) og ingen risiko aktiveres (kræver gemt vurdering).
  Reproduceret af backend/tests/integration/test_constraints_triggers.py::
  test_f2_05_matrix_component_write_fails_for_runtime_role (strict xfail).
Berørte krav-ID'er: MAT-* (publicering, 25 celler), ASM-* (gem vurdering), RSK-* (aktivering),
  ONB-* (standardmatrix ved onboarding); 01 §26 (25 celler håndhævet i databasen).
Berørte SQL-objekter: risk_management.prevent_published_matrix_component_change() (kun
  funktionskroppen). Ingen tabeller, kolonner, triggers eller policies ændres.
Berørte OpenAPI-operationer/schemas: Ingen ændring. Blokerer fra Fase 5: matrixoperationer
  (tenant-/enhedsmatrix, publicering) og fra Fase 6 al vurdering/aktivering.
Berørte UX-ID'er: Ingen ændring. UX-021/UX-022 (matrix) og vurderingsflows blokeres funktionelt.
Sikkerheds- og tenantkonsekvens: Ingen ny adgang. Immutability af publicerede matricer skal
  bevares uændret.
Mulige løsninger (produktejer vælger; kodegeneratoren har ikke valgt):
  A) Omdøb den lokale variabel i 02 (fx row_version → v_matrix_version_id) og brug den i
     WHERE-sætningen. Ingen adfærdsændring ud over at funktionen virker.
  B) Tilføj `#variable_conflict use_variable` øverst i funktionskroppen i 02.
  For både A og B: CREATE OR REPLACE FUNCTION i en NY Alembic-revision 0003 (0001/0002 må ikke
  redigeres), opdatér 02-database-schema.sql, genberegn SHA-256 i 06 §2.1, og lad den frosne
  kopi/kontrakttest pege på den nye baseline.
  Ikke anbefalet: sætte plpgsql.variable_conflict som server-/rolleindstilling (skjult
  driftsafhængighed; superuser-GUC; uden for kontrakten).
Datamigration og rollback: Ingen data (matrixceller kan i dag ikke eksistere). Rollback =
  revision 0003 kan nedgraderes til den nuværende (defekte) funktionskrop.
Testændringer: test_f2_05_… ændres fra strict xfail til almindelig test; den test-only
  fixture `matrix_seed_factory` (plpgsql.variable_conflict=use_variable på en owner-forbindelse)
  fjernes, og matrixtests køres som risk_app.
Dokumenter der opdateres: 02-database-schema.sql, 06-implementation-guide.md §2.1 (hash),
  docs/contract-register.md (F2-05), backend/migrations (ny revision), backend/tests.
Beslutning: Løsning A – variablen omdøbes til v_row_version, og kolonnereferencerne
  kvalificeres eksplicit (alias mv). row_tenant og version_status er uændrede.
Implementering: docs/02-database-schema.sql opdateret; SHA-256 genberegnet i 06 §2.1 (og 06's
  egen hash i scripts/contract-lock.sha256); ny revision
  backend/migrations/versions/20261212_0003_fix_matrix_component_trigger.py med frosset SQL
  backend/migrations/sql/0003_fix_matrix_component_trigger.sql (CREATE OR REPLACE FUNCTION).
  Revision 0001 er uændret. Strict-xfail og test-only fixture matrix_seed_factory er fjernet.
Godkendt af / dato: Produktejer / 2026-12-12
```
