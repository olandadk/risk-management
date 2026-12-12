"""Rene regler for Risk Objectives og risikokategorier (OBJ-*, CAT-*; F5-05–F5-08)."""

from enum import StrEnum

from app.domain.errors import ConflictError


class CatalogScope(StrEnum):
    """04 RiskObjective/RiskCategory.scopeType."""

    TENANT = "TENANT"
    PROGRAM = "PROGRAM"
    PROJECT = "PROJECT"


class CatalogNameTakenError(ConflictError):
    """Navnet findes allerede i samme scope (02 uq_*_tenant_name/uq_*_unit_name; F5-08)."""

    default_message = "An item with this name already exists in this scope"
