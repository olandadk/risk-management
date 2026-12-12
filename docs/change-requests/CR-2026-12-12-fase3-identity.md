# CR-2026-12-12-fase3-identity – Identitetsopslag, profilsprog, 0 profiler og tenantregler (F3-01–F3-04)

```text
CR-ID: CR-2026-12-12-fase3-identity
Status: GODKENDT – produktejer 2026-12-12 (før kodeændringer i Fase 3); implementeret ved
  Alembic-revision 0004 og Fase 3-koden (docs/change-requests/plan-Fase 3.md)
Titel: getMe-datakilde, profilsprog på tværs af tenants, 403 ved ingen aktiv profil og
  tenant-læse-/brandingregler
Baggrund:
  Fase 3 skal implementere getMe, updateMyPreferences, getTenant og updateTenant (06 §6).
  - F3-01: MeContext kræver user.displayName og preferredLanguage (04 MeContext/UserSummary),
    men GET /me må udelukkende bruge risk_identity_resolver til resolve_identity_tenants
    (03 »Initial identity resolution« pkt. 2; CLAUDE.md §2), og funktionen returnerede kun
    tenant_id, user_id, tenant_name, is_company_admin (02 linje 2129ff.).
  - F3-02: En person har én profil pr. tenant (IAM-011; 02 COMMENT ON TABLE users), mens
    MeContext har én user og ét preferredLanguage. updateMyPreferences har ingen X-Tenant-ID.
  - F3-03: Ved gyldigt token uden aktiv profil kan MeContext.user ikke udfyldes; UX-001 pkt. 4
    kræver en »kontakt administrator«-tilstand, og 401 kan ikke skelnes fra udløbet session.
  - F3-04: Rettighedsmatrixen (05 §3.3) nævner ikke læsning af tenantkonfiguration, og
    Branding.primaryColor er nullable i 04, mens tenant_branding.primary_color er NOT NULL.
Beslutninger (produktejer):
  1. F3-01: resolve_identity_tenants udvides til også at returnere display_name, email og
     preferred_language. Ny Alembic-revision 0004. risk_identity_resolver har fortsat ingen
     direkte SELECT på tabeller.
  2. F3-02: GET /me udleder MeContext.user og preferredLanguage deterministisk fra den primære
     aktive profil (første efter tenant_name ASC, user_id ASC). updateMyPreferences
     synkroniserer preferred_language på alle aktive users-rækker for samme
     (entra_tenant_id, entra_object_id) via en SECURITY DEFINER-funktion ejet af
     risk_identity_definer med EXECUTE til risk_identity_resolver – tenantless, uden X-Tenant-ID.
  3. F3-03: '403': $ref Forbidden tilføjes på getMe. 403 med Problem.code NO_ACTIVE_PROFILE
     returneres, når tokenet er gyldigt, men identiteten ikke har nogen aktiv profil i en aktiv
     tenant. NO_ACTIVE_PROFILE optages i Problem.code-kataloget (F1-01-konventionen).
  4. F3-04: Alle aktive medlemmer af den valgte tenant må kalde getTenant; kun TENANT_ADMIN må
     kalde updateTenant. branding.primaryColor: null afvises i updateTenant med 422.
     (Produktejerens »GET/PATCH /tenant« = operationerne getTenant/updateTenant på den uændrede
     sti /tenants/{tenantId}.)
Berørte krav-ID'er: IAM-001, IAM-011, IAM-012, I18N-002, I18N-003, ORG-005, ORG-006, ONB-005;
  01 §25 (branding).
Berørte SQL-objekter:
  - risk_management.resolve_identity_tenants(uuid, uuid): returtype udvidet med
    display_name text, email text, preferred_language preferred_language (DROP + CREATE).
  - NY risk_management.update_identity_preferred_language(uuid, uuid, preferred_language)
    RETURNS integer, LANGUAGE sql, SECURITY DEFINER, SET search_path = risk_management, pg_temp.
  - Grants (02b): risk_identity_definer får UPDATE (preferred_language) ON users (kun kolonnen);
    ejer begge funktioner; EXECUTE kun til risk_identity_resolver; tilbagekaldt fra risk_app og
    PUBLIC. Ingen tabeller, kolonner, triggers eller policies ændres.
Berørte OpenAPI-operationer/schemas: getMe (+ '403' Forbidden); ved tillæg pkt. 5 også
  updateMyPreferences (+ '403' Forbidden). Ingen schemas ændres.
Berørte UX-ID'er: UX-001 (»kontakt administrator« ved 403 NO_ACTIVE_PROFILE), UX-002, app-shell
  (05 §4.1), sprogskift (05 §10.2).
Sikkerheds- og tenantkonsekvens:
  - Resolveren returnerer kun kalderens egne profilfelter; ingen risikodata. Identiteten kommer
    altid fra et valideret Entra-token (tid, oid), aldrig fra klientparametre.
  - Opdateringsfunktionen kan kun ændre preferred_language for kalderens egen identitet; definer-
    rollen har kun kolonneprivilegiet. BYPASSRLS er nødvendig, fordi profilerne ligger i flere
    tenants (FORCE RLS); undtagelsen er begrænset som for resolveren (03 pkt. 5).
  - NO_ACTIVE_PROFILE afslører ikke, om identiteten har deaktiverede profiler.
Datamigration og rollback:
  Revision 0004 (migrations/sql/0004_identity_profile_resolution.sql, hash-låst): DROP/CREATE af
  resolveren, CREATE af den nye funktion og grants. Ingen data ændres. Downgrade 0004 → 0003
  dropper den nye funktion og kolonnegrant'en og genopretter resolveren fra den frosne 0001-kopi
  med 0002's ejerskab/grants. 0001–0003 er uændrede.
Testændringer: Se plan-Fase 3.md §5 – migrationskontrakt (02 = baseline + 0003 + 0004-blok;
  02b = 0002 + 0004-grantblok), integrationstests af resolver/synk/grants, API-tests af
  getMe 0/1/flere profiler og 403, updateMyPreferences-synk, getTenant/updateTenant-policy.
Dokumenter der opdateres: 02-database-schema.sql, 02b-database-roles.sql, 04-api-spec.yaml,
  06-implementation-guide.md (§2.1 hashes + provenance), scripts/contract-lock.sha256,
  docs/contract-register.md (§2c).
Godkendt af / dato: Produktejer / 2026-12-12
```

## Tillæg – punkter fundet under implementeringen (godkendt af produktejer 2026-12-12)

```text
5. F3-05: GODKENDT. '403': $ref Forbidden tilføjes på updateMyPreferences i 04 (samme
   NO_ACTIVE_PROFILE-semantik som getMe: identiteten har ingen aktiv profil i en aktiv tenant).
   Hash for 04-api-spec.yaml genberegnet i 06 §2.1; 06's hash i scripts/contract-lock.sha256.
   TODO-CONTRACT-markeringen i backend/app/application/identity.py er fjernet.
6. F3-06: LUKKET uden spec-ændring. Manglende/ugyldigt X-Tenant-ID (eller ikke-UUID tenantId)
   giver standard FastAPI/OpenAPI-request-validering (422 som Problem), også hvor operationen
   ikke deklarerer 422. Velformet, men fremmed/ukendt tenant giver 404.
Godkendt af / dato: Produktejer / 2026-12-12
```

| ID | Punkt | Status |
|---|---|---|
| `F3-05` | `403` på `updateMyPreferences` | LØST (04 opdateret) |
| `F3-06` | `422` ved ugyldige headers/path på tenant-scopede GET-operationer | LØST (accepteret standardadfærd, ingen spec-ændring) |
