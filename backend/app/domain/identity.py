"""Verificeret Entra-identitet.

Den stabile identitetsnøgle er Entra tenant-ID (`tid`) + objekt-ID (`oid`) (06 §6 Fase 3).
E-mail/UPN bruges aldrig til identitetsmatch (Gate E).
"""

import uuid
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class EntraIdentity:
    entra_tenant_id: uuid.UUID
    entra_object_id: uuid.UUID

    def __post_init__(self) -> None:
        if not isinstance(self.entra_tenant_id, uuid.UUID) or not isinstance(
            self.entra_object_id, uuid.UUID
        ):
            raise TypeError("tid/oid skal være uuid.UUID")
