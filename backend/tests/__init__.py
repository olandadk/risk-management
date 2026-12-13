"""Testpakken. Importeres før conftest og dermed før `app.main` (som opretter en app ved import).

F12-10 (deterministisk suite): kun `RISK_TEST_DATABASE_URL` og `RISK_MIGRATION_DATABASE_URL` må
påvirke testene. Øvrige RISK_*-værdier og App Insights fra udviklerens shell eller CI fjernes, så
fx `RISK_ENVIRONMENT=prod` ikke ændrer adfærden eller får `Settings()` til at fejle.
"""

import os

_TEST_ENV_ALLOWLIST = frozenset({"RISK_TEST_DATABASE_URL", "RISK_MIGRATION_DATABASE_URL"})

for _name in list(os.environ):
    if (
        _name.startswith("RISK_") and _name not in _TEST_ENV_ALLOWLIST
    ) or _name == "APPLICATIONINSIGHTS_CONNECTION_STRING":
        del os.environ[_name]
