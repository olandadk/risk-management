# CR-2026-12-13-fase11-ux-completion

Status: **Godkendt**. F11-01 er godkendt af produktejer 2026-12-13 og lukket med ændring af 04; F11-02–F11-07 er fortolkninger. · Fase: 11 · Dato: 2026-12-13 · Plan: `docs/change-requests/plan-Fase 11.md`.

**Kontraktændringer: ja, kun 04 (F11-01).**
- 04: valgfrit `onboardingCompletedAt` (`date-time`, `nullable`, `readOnly`) på `Tenant`. Hashen er opdateret i 06 §2.1 (provenansnote), og 06's hash er opdateret i `scripts/contract-lock.sha256`.
- 01, 02, 02b, 03, 05 og 07 er uændrede. Der er ingen ny Alembic-migration (head `0006`); feltet læses fra den eksisterende kolonne `tenants.onboarding_completed_at`.

Fase 11 implementerer `completeTenantOnboarding` (`POST /tenants/{tenantId}/onboarding/complete`), som F5-11 havde allokeret hertil. Desuden leveres opsætningsguiden UX-022 på `/onboarding` med menupunktet »Opsætningsguide« (05 §4.3 pkt. 7).

Fase 11 tilføjer også følgende fælles UX-komponenter:
- `UnsavedChangesGuard` (05 §6.3, §11.2);
- navigations-drawer på smalle skærme (05 §11.4);
- en automatiseret port mod hardkodede labels og manglende i18n-nøgler (06 §6 Fase 11 exit-kriterie, Gate D).

## Kontraktpunkt (godkendt og lukket 2026-12-13)

| ID | Hul | Konsekvens og forslag |
|---|---|---|
| `F11-01` (LØST) | ONB-002 og 05 §7.22/§8.1 pkt. 8 kræver, at guiden **tilbydes ved første login**. 04 eksponerer imidlertid ikke `tenants.onboarding_completed_at`: `Tenant`, `TenantSummary` og `MeContext` har intet felt, og der findes ingen læseoperation. Frontend kan derfor ikke afgøre, om guiden er afsluttet eller sprunget over. | **Beslutning (produktejer 2026-12-13):** `onboardingCompletedAt` er tilføjet til 04 `Tenant` og returneres af `getTenant`/`updateTenant`. `TenantSummary`/`MeContext` er ikke ændret: `getTenant` kaldes allerede ved hvert tenantvalg (topbjælkens tenantkontekst), og en ændring af `MeContext` ville kræve ændring af SQL-funktionen `resolve_identity_tenants`. Klienten er regenereret. `OnboardingOffer` viser en ikke-blokerende meddelelse over sidens indhold for TENANT_ADMIN, når feltet er `null`, med »Start opsætningsguiden« og »Spring guiden over« (`completeTenantOnboarding` med `skipped: true`). Meddelelsen vises ikke på `/onboarding`, og `TODO-CONTRACT: F11-01` er fjernet. 05 er uændret, fordi 05 §7.22/§8.1 allerede beskriver adfærden. |

## Fortolkninger (uden kontraktændring)

| ID | Emne | Fortolkning |
|---|---|---|
| `F11-02` | Afslut vs. spring over | Begge varianter sætter `onboarding_completed_at = now()` (02 har kun den ene kolonne). Forskellen ses i audit: `tenant.onboarding_completed` eller `tenant.onboarding_skipped` med `after = {"skipped": bool}`. Et gentaget kald registrerer det seneste tidspunkt. Svaret er `200 {"success": true}`. Kun TENANT_ADMIN (`Permission.TENANT_UPDATE`), `Idempotency-Key` (`run_idempotent`) og audit i samme transaktion. `tenants.row_version` øges af den eksisterende trigger. |
| `F11-03` | Trinvis gemning | Hvert trin gemmes eksplicit mod sit eget endpoint (05 §7.22). »Næste« og »Forrige« gemmer ikke, men ugemte ændringer udløser `UnsavedChangesGuard`. Trin 2–4 genbruger `MatrixEditor` med `sections` og publicerer hver en ny matrixversion. Trin 5–6 genbruger katalogvisningen (`TenantCatalogSection`). |
| `F11-04` | Trin i URL | `?step=1..7`; ugyldige værdier giver trin 1. URL'en giver ikke adgang. |
| `F11-05` | Tenantoplysninger | Kun `name` (`TenantUpdate`). Branding forbliver på UX-023. |
| `F11-06` | Ugemte ændringer | Ændringer blokeres ved navigation i appen (react-router `useBlocker`, også ved ændring af query) med dialogen »Bliv på siden« / »Forlad uden at gemme«. Lukning af fanen udløser `beforeunload`. Gælder risikooverblik (UX-008), opret kladde (UX-007), rapportbranding (UX-023), matrixeditor (UX-021/UX-022) og guidens trin 1. |
| `F11-07` | Drawer | Gælder ved ≤ 48rem: knappen »Vis menu«/»Skjul menu« har `aria-expanded` og `aria-controls`. Escape lukker draweren og returnerer fokus til knappen, og navigation til en ny route lukker den. |

## Rollback

Revertér fase-commit'en. Der er ingen migration. Allerede skrevne `audit_events` (`tenant.onboarding_*`) er append-only og bliver stående. `tenants.onboarding_completed_at` bliver også stående: værdien læses ikke af nogen anden funktion, og 04 eksponerer den ikke.
