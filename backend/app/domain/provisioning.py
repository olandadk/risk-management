"""Leverandørstyret tenantprovisionering (ONB-007, CR-2026-12-14-onb007-tenant-provisioning).

Ren inputvalidering før databaseforbindelse. Reglerne spejler eksisterende kontrakter:
- `tenants.code` CHECK `^[A-Z0-9][A-Z0-9_-]{1,30}$` og `name`/`display_name` ikke blanke (02);
- e-mail som 04 `TenantMemberCreate.email` (`format: email`, samme mønster som API'et);
- `preferred_language` er 02-enummet (`da`/`en`);
- Entra-identiteter er UUID'er (tid + oid, 06 Fase 3; B2).
Fejlmeddelelser gentager aldrig inputværdien (navne og e-mail er personoplysninger).
"""

import re
import uuid
from dataclasses import dataclass

from app.domain.identity import EntraIdentity

TENANT_CODE_PATTERN = re.compile(r"^[A-Z0-9][A-Z0-9_-]{1,30}$")
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
EMAIL_MAX_LENGTH = 320
NAME_MAX_LENGTH = 200
# 02 `preferred_language`-enum (samme værdier som 04 `Language`).
LANGUAGES = ("da", "en")
DEFAULT_LANGUAGE = "da"


class ProvisioningInputError(ValueError):
    """Ugyldigt input. `field` er argumentnavnet; meddelelsen indeholder ikke værdien."""

    def __init__(self, field: str, message: str) -> None:
        super().__init__(f"{field}: {message}")
        self.field = field
        self.message = message


class ProvisioningConflictError(Exception):
    """Kode, directory eller administrator er allerede brugt af en anden provisionering."""


class NoPublishedTemplateError(Exception):
    """Der findes ingen publiceret produktskabelon at fastlåse tenanten til (B4)."""


@dataclass(frozen=True, slots=True)
class TenantProvisioningRequest:
    code: str
    name: str
    entra_directory_id: uuid.UUID
    admin_object_id: uuid.UUID
    admin_display_name: str
    admin_email: str | None
    admin_language: str
    dedicated_entra_client_id: uuid.UUID | None

    @property
    def admin_identity(self) -> EntraIdentity:
        # IAM-011: profilen tilhører tenantens directory.
        return EntraIdentity(
            entra_tenant_id=self.entra_directory_id, entra_object_id=self.admin_object_id
        )

    @property
    def uses_central_saas_app(self) -> bool:
        return self.dedicated_entra_client_id is None


def _uuid(field: str, value: str | None, *, required: bool) -> uuid.UUID | None:
    if value is None or not value.strip():
        if required:
            raise ProvisioningInputError(field, "is required")
        return None
    try:
        return uuid.UUID(value.strip())
    except ValueError:
        raise ProvisioningInputError(field, "must be a UUID") from None


def _text(field: str, value: str | None) -> str:
    if value is None or not value.strip():
        raise ProvisioningInputError(field, "must not be blank")
    stripped = value.strip()
    if len(stripped) > NAME_MAX_LENGTH:
        raise ProvisioningInputError(field, f"must be at most {NAME_MAX_LENGTH} characters")
    return stripped


def parse_provisioning_request(
    *,
    code: str | None,
    name: str | None,
    entra_directory_id: str | None,
    admin_object_id: str | None,
    admin_display_name: str | None,
    admin_email: str | None = None,
    admin_language: str | None = None,
    dedicated_entra_client_id: str | None = None,
) -> TenantProvisioningRequest:
    """Validér rå CLI-/miljøværdier. Rejser `ProvisioningInputError` ved første fejl."""
    if code is None or not TENANT_CODE_PATTERN.fullmatch(code.strip()):
        raise ProvisioningInputError("--code", "must match ^[A-Z0-9][A-Z0-9_-]{1,30}$")
    directory = _uuid("--entra-directory-id", entra_directory_id, required=True)
    admin_oid = _uuid("--admin-object-id", admin_object_id, required=True)
    if directory is None or admin_oid is None:  # pragma: no cover – required=True rejser
        raise ProvisioningInputError("--entra-directory-id", "is required")
    email: str | None = None
    if admin_email is not None and admin_email.strip():
        email = admin_email.strip()
        if len(email) > EMAIL_MAX_LENGTH or not EMAIL_PATTERN.fullmatch(email):
            raise ProvisioningInputError("--admin-email", "must be a valid e-mail address")
    language = (admin_language or DEFAULT_LANGUAGE).strip()
    if language not in LANGUAGES:
        raise ProvisioningInputError("--admin-language", f"must be one of {'/'.join(LANGUAGES)}")
    return TenantProvisioningRequest(
        code=code.strip(),
        name=_text("--name", name),
        entra_directory_id=directory,
        admin_object_id=admin_oid,
        admin_display_name=_text("--admin-display-name", admin_display_name),
        admin_email=email,
        admin_language=language,
        dedicated_entra_client_id=_uuid(
            "--dedicated-entra-client-id", dedicated_entra_client_id, required=False
        ),
    )
