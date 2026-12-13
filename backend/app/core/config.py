"""Miljøkonfiguration. Secrets læses fra miljøet og ligger aldrig i repository."""

import uuid
from functools import lru_cache

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="RISK_", extra="ignore")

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


@lru_cache
def get_settings() -> Settings:
    return Settings()
