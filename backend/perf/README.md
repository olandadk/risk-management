# Belastningsharness (Fase 12, F12-07)

Verificerer p95-målene i 01 §23.4 og 06 §6 Fase 12: dashboard ≤ 3 s, risikoregister ≤ 2 s,
åbning og gemning af risiko ≤ 2 s ved realistisk kapacitet (50 tenants, 100 brugere og 5.000
risici pr. tenant, 20 samtidige brugere pr. tenant). Harnessen er ikke en del af applikationen
eller testsuiten og ændrer hverken applikationskode, skema eller migrationer.

## Kørsel

```bash
cd backend
export RISK_TEST_DATABASE_URL=postgresql+psycopg://risk_owner:local_dev_password@localhost:5432/risk_mvp
.venv/bin/python -m perf.run --seed-jobs 6            # fuld kørsel (seed, måling, oprydning)
.venv/bin/python -m perf.run --help                   # alle parametre
```

Nyttige varianter:

- `--keep-db` bevarer databasen og rollerne; `--reuse-db perf/results/database.json` genbruger
  dem (springer seeding over). Slet til sidst ved at køre uden `--keep-db` eller med
  `DROP DATABASE … WITH (FORCE)` og `DROP ROLE` for de to `risk_*_p<suffix>`-roller.
- `--tenants 5 --full-tenants 2` giver en hurtig kørsel; `--phases single` kun én fase.
- `--notes fund.md` indsætter et afsnit med fund i rapporten.

Exit-kode 1, hvis et p95-mål overskrides, eller der er fejl.

## Opbygning

| Fil | Indhold |
|---|---|
| `database.py` | Midlertidig database (`risk_perf_<suffix>`), `alembic upgrade head`, LOGIN-roller `IN ROLE risk_app`/`risk_identity_resolver` |
| `seed.py` | Mængdebaseret seeding pr. tenant i én transaktion med `SET LOCAL app.tenant_id`; alle triggers aktive |
| `auth.py` | Delt RSA-nøgle (PEM-fil i `PERF_KEY_FILE`) mellem loadgenerator og uvicorn-workers |
| `app.py` | uvicorn-factory: `create_app(Settings())` + testvalidator (som integrationstesternes `api`-fixture) |
| `load.py` | Virtuelle brugere; sidevisninger modelleret efter frontendens kald |
| `report.py` | Percentiler, serverside `durationMs` pr. rute, miljøoplysninger og markdown-rapport |
| `run.py` | CLI og orkestrering |

Output: `perf/results/results-<tid>.json` (resumé) og `samples-<tid>.jsonl` (rå målinger), serverlog
samt rapporten i `docs/operations/performance-report-<dato>.md`.

Bemærk: `tests/__init__.py` fjerner `RISK_*`-variabler ved import (F12-10). `perf.app` læser derfor
`Settings()`, før `tests.tokens` importeres, og nøglestien hedder `PERF_KEY_FILE`.
