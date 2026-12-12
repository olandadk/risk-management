"""Validering af Microsoft Entra ID access tokens (Gate E; 03 »Initial identity resolution« 1).

Kontroller: kun RS256; signatur mod Entras JWKS (via `kid`); `exp`, `nbf`, `iat`; `aud`;
`iss` = konfigureret skabelon med tokenets egen `tid` (multi-tenant v2.0-tokens); `tid` og `oid`
som UUID; delegeret scope (`scp`). Tokenet og dets claims logges aldrig.
"""

import asyncio
import logging
import uuid
from collections.abc import Collection
from typing import Any, Protocol

import jwt
from jwt import PyJWKClient

from app.domain.identity import EntraIdentity

logger = logging.getLogger(__name__)

ALLOWED_ALGORITHMS = ("RS256",)
_REQUIRED_CLAIMS = ("exp", "nbf", "iat", "iss", "aud", "tid", "oid")


class InvalidTokenError(Exception):
    """Tokenet er ugyldigt. Årsagen er en kort, ikke-følsom kategori (til logning)."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


class SigningKeyProvider(Protocol):
    async def get_signing_key(self, kid: str) -> Any: ...


class JwksKeyProvider:
    """Henter Entras offentlige nøgler (JWKS) med cache; netværkskald køres i en tråd."""

    def __init__(self, jwks_url: str, *, timeout_seconds: float = 5.0) -> None:
        if not jwks_url.startswith("https://"):
            raise ValueError("JWKS-URL skal være https")
        self._client = PyJWKClient(
            jwks_url, cache_keys=True, lifespan=3600, timeout=int(max(1, timeout_seconds))
        )

    async def get_signing_key(self, kid: str) -> Any:
        try:
            jwk = await asyncio.to_thread(self._client.get_signing_key, kid)
        except jwt.PyJWKClientError as exc:
            raise InvalidTokenError("unknown_signing_key") from exc
        return jwk.key


class EntraTokenValidator:
    def __init__(
        self,
        *,
        audience: str,
        issuer_template: str,
        required_scope: str,
        key_provider: SigningKeyProvider,
        allowed_tenant_ids: Collection[uuid.UUID] = (),
        clock_skew_seconds: int = 60,
    ) -> None:
        if "{tid}" not in issuer_template:
            raise ValueError("issuer_template skal indeholde {tid}")
        if not audience or not required_scope:
            raise ValueError("audience og required_scope er påkrævet")
        self._audience = audience
        self._issuer_template = issuer_template
        self._required_scope = required_scope
        self._keys = key_provider
        self._allowed_tenants = frozenset(allowed_tenant_ids)
        self._leeway = clock_skew_seconds

    async def validate(self, token: str) -> EntraIdentity:
        try:
            header = jwt.get_unverified_header(token)
        except jwt.InvalidTokenError as exc:
            raise InvalidTokenError("malformed") from exc
        if header.get("alg") not in ALLOWED_ALGORITHMS:
            raise InvalidTokenError("algorithm_not_allowed")
        kid = header.get("kid")
        if not isinstance(kid, str) or not kid:
            raise InvalidTokenError("missing_kid")

        key = await self._keys.get_signing_key(kid)
        try:
            claims: dict[str, Any] = jwt.decode(
                token,
                key=key,
                algorithms=list(ALLOWED_ALGORITHMS),
                audience=self._audience,
                leeway=self._leeway,
                options={"require": list(_REQUIRED_CLAIMS), "verify_iss": False},
            )
        except jwt.ExpiredSignatureError as exc:
            raise InvalidTokenError("expired") from exc
        except jwt.ImmatureSignatureError as exc:
            raise InvalidTokenError("not_yet_valid") from exc
        except jwt.InvalidAudienceError as exc:
            raise InvalidTokenError("audience") from exc
        except jwt.MissingRequiredClaimError as exc:
            raise InvalidTokenError("missing_claim") from exc
        except jwt.InvalidTokenError as exc:
            raise InvalidTokenError("invalid") from exc

        tid = _as_uuid(claims.get("tid"), "tid")
        oid = _as_uuid(claims.get("oid"), "oid")
        # Issuer valideres mod tokenets *signerede* tid (multi-tenant: én issuer pr. Entra-tenant).
        if claims.get("iss") != self._issuer_template.format(tid=tid):
            raise InvalidTokenError("issuer")
        if self._allowed_tenants and tid not in self._allowed_tenants:
            raise InvalidTokenError("tenant_not_allowed")
        scopes = claims.get("scp")
        if not isinstance(scopes, str) or self._required_scope not in scopes.split():
            raise InvalidTokenError("scope")
        return EntraIdentity(entra_tenant_id=tid, entra_object_id=oid)


def _as_uuid(value: object, claim: str) -> uuid.UUID:
    if not isinstance(value, str):
        raise InvalidTokenError(f"invalid_{claim}")
    try:
        return uuid.UUID(value)
    except ValueError as exc:
        raise InvalidTokenError(f"invalid_{claim}") from exc
