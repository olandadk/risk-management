"""uvicorn-factory til belastningsmålingen: `uvicorn perf.app:create_perf_app --factory`.

Samme opbygning som `api`-fixturen i `tests/integration/conftest.py`: `create_app(Settings)`
med runtime-URL'er fra miljøet (`RISK_DATABASE_URL`, `RISK_IDENTITY_RESOLVER_DATABASE_URL`) og
en testvalidator i stedet for Entras JWKS. Ingen ændring af applikationskoden.

`Settings()` læses, *før* `tests`-pakken importeres: `tests/__init__.py` fjerner RISK_*-variabler
fra miljøet (F12-10), og validatoren importeres derfor først inde i factory'en.
"""

from fastapi import FastAPI

from app.core.config import Settings
from app.main import create_app


def create_perf_app() -> FastAPI:
    settings = Settings()
    from perf.auth import validator_from_env

    app = create_app(settings)
    app.state.token_validator = validator_from_env()
    return app
