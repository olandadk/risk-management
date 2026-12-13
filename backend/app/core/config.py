"""Miljøkonfiguration. Secrets læses fra miljøet og ligger aldrig i repository."""

import uuid
from functools import lru_cache
from typing import Self

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# F12-06: miljøer, hvor ufuldstændig sikkerhedskonfiguration skal stoppe opstarten.
HARDENED_ENVIRONMENTS = frozenset({"test", "prod"})


class Settings(BaseSettings):
    # Inputværdier (fx database-URL'er med adgangskode) må aldrig stå i fejlbeskeder eller logs.
    model_config = SettingsConfigDict(env_prefix="RISK_", extra="ignore", hide_input_in_errors=True)

    environment: str = Field(default="local", max_length=32)
    log_level: str = Field(default="INFO", pattern="^(DEBUG|INFO|WARNING|ERROR)$")
    # Runtime-forbindelse (SQLAlchemy async URL, fx postgresql+psycopg://...): LOGIN-rolle med
    # medlemskab af risk_app. Mangler den, er tjenesten levende men ikke klar (readiness = 503).
    database_url: SecretStr | None = None
    # Tenantless identitetsopslag (getMe/updateMyPreferences): LOGIN-rolle med medlemskab af
    # risk_identity_resolver (02b) – udelukkende EXECUTE på identitetsfunktionerne (03).
    identity_resolver_database_url: SecretStr | None = None
    readiness_timeout_seconds: float = Field(default=2.0, gt=0, le=10)

    # Microsoft Entra ID (03 »Binding decisions«, IAM-015). Tom audience = ingen
    # tokenvalidering mulig → alle beskyttede endpoints fejler lukket med 401.
    entra_audience: str | None = Field(default=None, max_length=200)
    entra_jwks_url: str = "https://login.microsoftonline.com/common/discovery/v2.0/keys"
    # v2.0-tokens: issuer er tenant-specifik; `{tid}` erstattes med tokenets validerede tid.
    entra_issuer_template: str = "https://login.microsoftonline.com/{tid}/v2.0"
    # Delegeret scope fra 04 securitySchemes.entraBearer (api://risk-management/access_as_user).
    entra_required_scope: str = "access_as_user"
    # Valgfri allowlist af Entra-tenant-ID'er (dedikeret installation). Tom = alle Entra-tenants,
    # hvis brugere har en aktiv profil i applikationen.
    entra_allowed_tenant_ids: frozenset[uuid.UUID] = frozenset()
    entra_clock_skew_seconds: int = Field(default=60, ge=0, le=300)

    # Excel-import (SYNC-004, 06 Gate E; F9-06). Grænser håndhæves server-side.
    import_max_bytes: int = Field(default=5 * 1024 * 1024, gt=0)
    import_max_uncompressed_bytes: int = Field(default=50 * 1024 * 1024, gt=0)
    import_max_compression_ratio: int = Field(default=100, gt=1)
    import_max_risks: int = Field(default=1_000, gt=0)
    import_max_actions: int = Field(default=5_000, gt=0)
    # Fase 10 (SYNC-004, F10-13): grænser for synkron rapportgenerering.
    report_max_risks: int = Field(default=1_000, gt=0)
    report_render_timeout_seconds: float = Field(default=60.0, gt=0)

    # Fase 12 (03 »CSP, HSTS, CORS allowlist, rate limits«; F12-05/F12-06).
    # CORS: tom liste = ingen CORS-headers (SPA'en kalder same-origin via nginx-proxy).
    cors_allowed_origins: list[str] = Field(default_factory=list)
    hsts_max_age_seconds: int = Field(default=31_536_000, ge=0)
    # Rate limits pr. valideret identitet og proces på de operationer, der deklarerer 429.
    rate_limit_import_per_minute: int = Field(default=20, gt=0)
    rate_limit_report_per_minute: int = Field(default=10, gt=0)
    report_max_concurrent: int = Field(default=2, gt=0)
    # Azure Application Insights (OpenTelemetry). Standardnavnet fra Azure, uden RISK_-præfiks.
    applicationinsights_connection_string: SecretStr | None = Field(
        default=None, validation_alias="APPLICATIONINSIGHTS_CONNECTION_STRING"
    )

    @model_validator(mode="after")
    def _require_hardened_configuration(self) -> Self:
        """F12-06: fail fast i test/prod frem for at starte usikkert eller halvt konfigureret."""
        if self.environment not in HARDENED_ENVIRONMENTS:
            return self
        missing = [
            name
            for name, value in (
                ("RISK_ENTRA_AUDIENCE", self.entra_audience),
                ("RISK_DATABASE_URL", self.database_url),
                ("RISK_IDENTITY_RESOLVER_DATABASE_URL", self.identity_resolver_database_url),
            )
            if not value
        ]
        if missing:
            raise ValueError(f"Mangler konfiguration for {self.environment}: {', '.join(missing)}")
        for origin in self.cors_allowed_origins:
            if origin == "*" or not origin.startswith("https://"):
                raise ValueError("RISK_CORS_ALLOWED_ORIGINS må kun indeholde https-origins")
        if self.hsts_max_age_seconds < 31_536_000:
            raise ValueError("RISK_HSTS_MAX_AGE_SECONDS skal være mindst ét år i test/prod")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
