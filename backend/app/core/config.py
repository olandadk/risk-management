"""Miljøkonfiguration. Secrets læses fra miljøet og ligger aldrig i repository."""

from functools import lru_cache

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="RISK_", extra="ignore")

    environment: str = Field(default="local", max_length=32)
    log_level: str = Field(default="INFO", pattern="^(DEBUG|INFO|WARNING|ERROR)$")
    # Runtime-forbindelse (SQLAlchemy async URL, fx postgresql+psycopg://...).
    # Mangler den, er tjenesten levende men ikke klar (readiness = 503).
    database_url: SecretStr | None = None
    readiness_timeout_seconds: float = Field(default=2.0, gt=0, le=10)


@lru_cache
def get_settings() -> Settings:
    return Settings()
