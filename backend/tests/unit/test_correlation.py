import uuid

import pytest

from app.core.correlation import is_valid_correlation_id, new_correlation_id


@pytest.mark.parametrize("value", ["abc", "a" * 100, str(uuid.uuid4()), "req-1.2:3_4"])
def test_valid_ids(value: str) -> None:
    assert is_valid_correlation_id(value)


@pytest.mark.parametrize("value", ["", "a" * 101, "a b", "x\r\nSet-Cookie: y", "<script>", "æøå"])
def test_invalid_ids(value: str) -> None:
    assert not is_valid_correlation_id(value)


def test_generated_id_is_uuid4() -> None:
    assert uuid.UUID(new_correlation_id()).version == 4
