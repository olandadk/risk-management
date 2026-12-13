"""OpenTelemetry → Azure Application Insights (06 §3.1; 03 »audit observability«).

Telemetrien aktiveres kun, når `APPLICATIONINSIGHTS_CONNECTION_STRING` er sat. Redaktion
(03 »redacted logs«, 06 §3.2):
- request-headers fanges ikke (ingen `Authorization`/tokens);
- query-strenge fjernes fra spans (fx søgetekst i registeret kan være brugerindhold);
- kun `app.*`-loggere eksporteres, og de logger aldrig tokens, body eller risikotekst;
- health-probes udelades;
- databaseinstrumentering er ikke slået til, så SQL-parametre aldrig eksporteres.
"""

import logging
from typing import Any

from fastapi import FastAPI

logger = logging.getLogger(__name__)

EXCLUDED_URLS = "api/v1/health/.*"
# Attributter, der i gamle og stabile semantiske konventioner kan indeholde query-strengen.
_PATH_ATTRIBUTES = ("http.target", "url.path")
_URL_ATTRIBUTES = ("http.url", "url.full")
_QUERY_ATTRIBUTES = ("url.query",)
_DISABLED_INSTRUMENTATIONS = (
    "azure_sdk",
    "django",
    "flask",
    "psycopg2",
    "requests",
    "urllib",
    "urllib3",
    "fastapi",  # instrumenteres eksplicit nedenfor med redaktion
)


def redact_server_span(span: Any, scope: dict[str, Any]) -> None:
    """`server_request_hook`: overskriv URL-attributter med sti uden query-streng."""
    if span is None or not getattr(span, "is_recording", lambda: False)():
        return
    path = str(scope.get("path", ""))
    attributes = getattr(span, "attributes", None) or {}
    for name in _PATH_ATTRIBUTES:
        if name in attributes:
            span.set_attribute(name, path)
    for name in _URL_ATTRIBUTES:
        if name in attributes:
            span.set_attribute(name, str(attributes[name]).split("?", 1)[0])
    for name in _QUERY_ATTRIBUTES:
        if name in attributes:
            span.set_attribute(name, "")


def configure_telemetry(app: FastAPI, connection_string: str | None, environment: str) -> bool:
    if not connection_string:
        return False
    from azure.monitor.opentelemetry import configure_azure_monitor
    from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
    from opentelemetry.sdk.resources import Resource

    configure_azure_monitor(
        connection_string=connection_string,
        logger_name="app",
        enable_live_metrics=False,
        resource=Resource.create(
            {"service.name": "risk-management-api", "deployment.environment": environment}
        ),
        instrumentation_options={name: {"enabled": False} for name in _DISABLED_INSTRUMENTATIONS},
    )
    FastAPIInstrumentor.instrument_app(
        app,
        server_request_hook=redact_server_span,
        excluded_urls=EXCLUDED_URLS,
        http_capture_headers_server_request=[],
        http_capture_headers_server_response=[],
    )
    logger.info("telemetry enabled", extra={"fields": {"exporter": "azure_monitor"}})
    return True
