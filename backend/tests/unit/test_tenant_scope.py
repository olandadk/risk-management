import uuid
from typing import Any

import pytest

from app.domain.tenant_scope import TenantScope
from app.infrastructure.db.tenant_session import tenant_transaction


def test_tenant_scope_requires_uuid() -> None:
    tenant_id = uuid.uuid4()
    assert TenantScope(tenant_id).tenant_id == tenant_id
    for bad in (str(tenant_id), None, 1):
        with pytest.raises(TypeError):
            TenantScope(bad)  # type: ignore[arg-type]


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.mark.anyio
async def test_tenant_transaction_rejects_raw_ids_without_touching_database() -> None:
    def factory() -> Any:  # pragma: no cover - må aldrig kaldes
        raise AssertionError("session factory må ikke kaldes")

    with pytest.raises(TypeError):
        async with tenant_transaction(factory, str(uuid.uuid4())):  # type: ignore[arg-type]
            pass
