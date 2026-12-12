"""Persistens af `Idempotency-Key` for synkrone POST-mutationer (02 idempotency_keys; F4-08).

Nøglen er tenant-scopet (PK `tenant_id, idempotency_key`). Kun 2xx-svar gemmes (02 CHECK).
Samtidige requests med samme nøgle serialiseres med en transaktionslokal advisory lock.
"""

import uuid
from dataclasses import dataclass
from typing import Any

from sqlalchemy import func, literal_column, select, text
from sqlalchemy.dialects.postgresql import insert

from app.infrastructure.db.models import IdempotencyKey
from app.infrastructure.db.tenant_session import TenantSession

_LOCK = text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))")


@dataclass(frozen=True, slots=True)
class StoredResponse:
    operation_id: str
    request_sha256: str
    status: int
    body: dict[str, Any] | None


class IdempotencyRepository:
    def __init__(self, tx: TenantSession) -> None:
        self._tx = tx

    @property
    def _tenant_id(self) -> uuid.UUID:
        return self._tx.scope.tenant_id

    async def lock(self, key: str) -> None:
        await self._tx.session.execute(_LOCK, {"key": f"idempotency:{self._tenant_id}:{key}"})

    async def find_unexpired(self, key: str) -> StoredResponse | None:
        row = (
            await self._tx.session.execute(
                select(
                    IdempotencyKey.operation_id,
                    IdempotencyKey.request_sha256,
                    IdempotencyKey.response_status,
                    IdempotencyKey.response_body,
                ).where(
                    IdempotencyKey.tenant_id == self._tenant_id,
                    IdempotencyKey.idempotency_key == key,
                    IdempotencyKey.expires_at > func.now(),
                )
            )
        ).first()
        if row is None:
            return None
        return StoredResponse(
            row.operation_id, row.request_sha256, int(row.response_status), row.response_body
        )

    async def save(
        self,
        key: str,
        *,
        operation_id: str,
        request_sha256: str,
        status: int,
        body: dict[str, Any] | None,
    ) -> None:
        """Gem svaret. En udløbet række med samme nøgle erstattes (F4-08)."""
        values = {
            "operation_id": operation_id,
            "request_sha256": request_sha256,
            "response_status": status,
            "response_body": body,
        }
        stmt = insert(IdempotencyKey).values(
            tenant_id=self._tenant_id, idempotency_key=key, **values
        )
        stmt = stmt.on_conflict_do_update(
            index_elements=[IdempotencyKey.tenant_id, IdempotencyKey.idempotency_key],
            set_={
                **values,
                "created_at": func.now(),
                "expires_at": literal_column("now() + interval '24 hours'"),
            },
            where=IdempotencyKey.expires_at <= func.now(),
        )
        await self._tx.session.execute(stmt)
