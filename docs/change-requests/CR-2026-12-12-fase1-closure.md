```text
CR-ID: CR-2026-12-12-fase1-closure
Titel: Lukning af Fase 1-kontraktpunkter (F1-01, F1-02, F1-03, F1-04)
Baggrund: Fase 1 (docs/change-requests/plan-Fase 1.md) registrerede fire punkter i
  docs/contract-register.md §2a. Produktejer har besluttet lukningen 2026-12-12.
Berørte krav-ID'er: Ingen adfærdsændring. I18N-002/I18N-003 præciseret for tiden før login (F1-03).
Berørte SQL-objekter: Ingen.
Berørte OpenAPI-operationer/schemas: Ingen ændring af 04-api-spec.yaml.
  - components.schemas.Problem.code: kodekonvention fastsat ved denne CR (F1-01).
  - getReadiness, components.parameters.CorrelationId: adfærd godkendt som implementeret (F1-02).
Berørte UX-ID'er: Ingen skærm. 05 §6.2 (reference/trace-ID) og §12 pkt. 10 uændret.
Sikkerheds- og tenantkonsekvens: Ingen ny adgang. Fejlkoder lækker ikke interne detaljer;
  500 returnerer kun INTERNAL_ERROR uden fejltekst.
Datamigration og rollback: Ingen migration. Rollback = git revert af denne ændring.
Testændringer: Ingen. Eksisterende tests dækker koderne (backend/tests/unit/test_problem.py,
  backend/tests/contract/test_openapi_contract.py).
Dokumenter der opdateres: docs/contract-register.md, backend/app/api/problem.py (kommentar).
  Hashbeskyttede dokumenter (01–05, 02b, 06, 07) ændres ikke; denne CR er autoritativ kilde
  for kodekonventionen, indtil den evt. optages i 04 ved en senere kontraktrevision.
Godkendt af / dato: Produktejer / 2026-12-12
```

## Beslutninger

| # | Punkt | Beslutning |
|---|---|---|
| 1 | `F1-01` | Godkendt. Officiel konvention for `Problem.code` (se tabel nedenfor). Nye koder kræver en ny CR. |
| 2 | `F1-02` | Godkendt som implementeret: `getReadiness` returnerer `200` uden body og `503` som `Problem` (`SERVICE_UNAVAILABLE`). `X-Correlation-ID` accepteres på alle requests (1–100 tegn, `[A-Za-z0-9._:-]`, ellers genereres UUID v4), spejles i svaret og bruges som `Problem.traceId`. |
| 3 | `F1-03` | Godkendt som implementeret: før brugerens profilsprog kendes, bruges `da`; `en` kun hvis browserens foretrukne sprog er engelsk. Fra Fase 3 gælder `MeContext.preferredLanguage`. |
| 4 | `F1-04` | Løst: git-repository-roden er flyttet til `risk-management-mvp/` (commit `cdccb3b`). |

## Officiel `Problem.code`-konvention (F1-01)

| HTTP | `code` | Grundlag |
|---|---|---|
| 400 | `BAD_REQUEST` | `components.responses.BadRequest` |
| 401 | `UNAUTHORIZED` | `components.responses.Unauthorized` |
| 403 | `FORBIDDEN` | `components.responses.Forbidden` |
| 404 | `NOT_FOUND` | `components.responses.NotFound` |
| 405 | `METHOD_NOT_ALLOWED` | Denne CR |
| 409 | `CONFLICT` | `components.responses.Conflict` |
| 412 | `PRECONDITION_FAILED` | `components.responses.PreconditionFailed` |
| 413 | `PAYLOAD_TOO_LARGE` | `components.responses.PayloadTooLarge` |
| 415 | `UNSUPPORTED_MEDIA_TYPE` | `components.responses.UnsupportedMediaType` |
| 422 | `VALIDATION_FAILED` | `components.responses.ValidationError` + `Problem.code`-eksemplet |
| 429 | `RATE_LIMITED` | `components.responses.RateLimited` |
| 500 | `INTERNAL_ERROR` | Denne CR |
| 503 | `SERVICE_UNAVAILABLE` | Denne CR |

Implementeret i `backend/app/api/problem.py` (`PROBLEM_CODES`). Frontenden mapper på HTTP-status (`frontend/src/api/problem.ts`), ikke på `code`.
