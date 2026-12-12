"""Valideret tenant-afgrænsning for repositories.

Et `TenantScope` må kun konstrueres efter, at tenant-ID'et er valideret mod brugerens
medlemskab (policy-laget, Fase 3). Klientens `X-Tenant-ID` er kun en selector (ORG-006).
"""

import uuid
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class TenantScope:
    tenant_id: uuid.UUID

    def __post_init__(self) -> None:
        if not isinstance(self.tenant_id, uuid.UUID):
            raise TypeError("tenant_id skal være en uuid.UUID")
