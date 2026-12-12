"""Gate E: access token valideres for signatur, issuer, audience, expiry og algoritme."""

import time
import uuid

import jwt
import pytest

from app.domain.identity import EntraIdentity
from app.infrastructure.auth.entra import InvalidTokenError
from tests.tokens import make_token, make_validator

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


async def test_valid_token_yields_tid_and_oid() -> None:
    tid, oid = uuid.uuid4(), uuid.uuid4()
    identity = await make_validator().validate(make_token(tid, oid))
    assert identity == EntraIdentity(tid, oid)


async def test_identity_ignores_email_and_upn_claims() -> None:
    tid, oid = uuid.uuid4(), uuid.uuid4()
    a = await make_validator().validate(make_token(tid, oid, preferred_username="a@x.test"))
    b = await make_validator().validate(make_token(tid, oid, preferred_username="b@x.test"))
    assert a == b


def _none_alg_token() -> str:
    header = jwt.utils.base64url_encode(b'{"alg":"none","kid":"test-kid-1"}').decode()
    body = jwt.utils.base64url_encode(b'{"tid":"x"}').decode()
    return f"{header}.{body}."


@pytest.mark.parametrize(
    ("token_factory", "reason"),
    [
        (lambda: "not-a-jwt", "malformed"),
        (_none_alg_token, "algorithm_not_allowed"),
        (lambda: make_token(algorithm="HS256"), "algorithm_not_allowed"),
        (lambda: make_token(kid=None), "missing_kid"),
        (lambda: make_token(kid="unknown"), "unknown_signing_key"),
        (lambda: make_token(sign_with_other_key=True), "invalid"),
        (lambda: make_token(exp=int(time.time()) - 3600), "expired"),
        (lambda: make_token(nbf=int(time.time()) + 3600), "not_yet_valid"),
        (lambda: make_token(aud="api://other-app"), "audience"),
        (lambda: make_token(iss="https://evil.example/v2.0"), "issuer"),
        (
            lambda: make_token(
                tid=uuid.uuid4(), iss=f"https://login.microsoftonline.com/{uuid.uuid4()}/v2.0"
            ),
            "issuer",
        ),
        (lambda: make_token(drop=("oid",)), "missing_claim"),
        (lambda: make_token(drop=("tid",)), "missing_claim"),
        (lambda: make_token(drop=("exp",)), "missing_claim"),
        (lambda: make_token(oid="not-a-uuid"), "invalid_oid"),
        (lambda: make_token(scp="User.Read"), "scope"),
        (lambda: make_token(drop=("scp",)), "scope"),
    ],
)
async def test_invalid_tokens_are_rejected(token_factory, reason: str) -> None:  # type: ignore[no-untyped-def]
    with pytest.raises(InvalidTokenError) as excinfo:
        await make_validator().validate(token_factory())
    assert excinfo.value.reason == reason


async def test_tenant_allow_list() -> None:
    allowed = uuid.uuid4()
    validator = make_validator(allowed_tenant_ids={allowed})
    assert (await validator.validate(make_token(allowed))).entra_tenant_id == allowed
    with pytest.raises(InvalidTokenError, match="tenant_not_allowed"):
        await validator.validate(make_token(uuid.uuid4()))


def test_issuer_template_must_contain_tid() -> None:
    with pytest.raises(ValueError, match="tid"):
        make_validator(issuer_template="https://login.microsoftonline.com/common/v2.0")
