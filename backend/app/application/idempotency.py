"""`Idempotency-Key` for synkrone POST-mutationer (05 §13.1; 06 »Kontraktremediering«; F4-08).

Kontrollen kører efter policy og i samme transaktion som mutationen:
1. advisory lock på (tenant, nøgle);
2. findes et uudløbet svar med samme fingeraftryk → returnér det gemte svar uden ny mutation;
   med et andet fingeraftryk → 409 (`IdempotencyKeyReusedError`);
3. ellers udføres mutationen, og 2xx-svaret gemmes, før transaktionen committes.
Fejl ruller alt tilbage, og intet gemmes; samme nøgle kan derfor forsøges igen.
"""

import hashlib
import json
import uuid
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from typing import Any

from app.domain.errors import IdempotencyKeyReusedError
from app.infrastructure.db.repositories.idempotency import IdempotencyRepository
from app.infrastructure.db.tenant_session import TenantSession

JsonBody = dict[str, Any]


@dataclass(frozen=True, slots=True)
class IdempotentRequest:
    key: str
    operation_id: str
    path_params: Mapping[str, str]
    payload: Mapping[str, Any]


@dataclass(frozen=True, slots=True)
class MutationResponse:
    status: int
    body: JsonBody
    replayed: bool = False


def fingerprint(request: IdempotentRequest, actor_user_id: uuid.UUID) -> str:
    """SHA-256 over operation, aktør, path-parametre og kanonisk JSON-body."""
    canonical = json.dumps(
        {
            "operationId": request.operation_id,
            "actor": str(actor_user_id),
            "path": dict(sorted(request.path_params.items())),
            "body": request.payload,
        },
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    )
    return hashlib.sha256(canonical.encode()).hexdigest()


async def run_idempotent(
    tx: TenantSession,
    request: IdempotentRequest,
    actor_user_id: uuid.UUID,
    mutation: Callable[[], Awaitable[tuple[int, JsonBody]]],
) -> MutationResponse:
    repo = IdempotencyRepository(tx)
    digest = fingerprint(request, actor_user_id)
    await repo.lock(request.key)
    stored = await repo.find_unexpired(request.key)
    if stored is not None:
        if stored.operation_id != request.operation_id or stored.request_sha256 != digest:
            raise IdempotencyKeyReusedError()
        return MutationResponse(stored.status, stored.body or {}, replayed=True)
    status, body = await mutation()
    await repo.save(
        request.key,
        operation_id=request.operation_id,
        request_sha256=digest,
        status=status,
        body=body,
    )
    return MutationResponse(status, body)
