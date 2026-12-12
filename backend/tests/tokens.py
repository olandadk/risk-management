"""Testtokens signeret med en lokal RSA-nøgle (erstatter Entras JWKS i tests)."""

import time
import uuid
from dataclasses import dataclass
from typing import Any

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa

from app.infrastructure.auth.entra import EntraTokenValidator, InvalidTokenError

AUDIENCE = "api://risk-management"
ISSUER_TEMPLATE = "https://login.microsoftonline.com/{tid}/v2.0"
SCOPE = "access_as_user"
KID = "test-kid-1"

_PRIVATE_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
_OTHER_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)


class StaticKeyProvider:
    async def get_signing_key(self, kid: str) -> Any:
        if kid != KID:
            raise InvalidTokenError("unknown_signing_key")
        return _PRIVATE_KEY.public_key()


def make_validator(**overrides: Any) -> EntraTokenValidator:
    options: dict[str, Any] = {
        "audience": AUDIENCE,
        "issuer_template": ISSUER_TEMPLATE,
        "required_scope": SCOPE,
        "key_provider": StaticKeyProvider(),
    }
    options.update(overrides)
    return EntraTokenValidator(**options)


@dataclass(frozen=True)
class TestIdentity:
    __test__ = False  # ikke en pytest-testklasse

    tid: uuid.UUID
    oid: uuid.UUID


def make_token(
    tid: uuid.UUID | str | None = None,
    oid: uuid.UUID | str | None = None,
    *,
    sign_with_other_key: bool = False,
    algorithm: str = "RS256",
    kid: str | None = KID,
    drop: tuple[str, ...] = (),
    **claims: Any,
) -> str:
    now = int(time.time())
    tid = tid if tid is not None else uuid.uuid4()
    payload: dict[str, Any] = {
        "aud": AUDIENCE,
        "iss": ISSUER_TEMPLATE.format(tid=tid),
        "tid": str(tid),
        "oid": str(oid if oid is not None else uuid.uuid4()),
        "scp": SCOPE,
        "iat": now,
        "nbf": now,
        "exp": now + 600,
        "name": "Token Name",
        "preferred_username": "someone@example.test",
    }
    payload.update(claims)
    for name in drop:
        payload.pop(name, None)
    headers = {"kid": kid} if kid is not None else {}
    key: Any = _OTHER_KEY if sign_with_other_key else _PRIVATE_KEY
    if algorithm == "HS256":
        key = "a-shared-secret-that-is-long-enough-32b"
    return jwt.encode(payload, key, algorithm=algorithm, headers=headers)


def bearer(tid: uuid.UUID, oid: uuid.UUID) -> dict[str, str]:
    return {"Authorization": f"Bearer {make_token(tid, oid)}"}
