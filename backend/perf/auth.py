"""Delt RSA-testnøgle mellem loadgenerator og uvicorn-workers.

`tests.tokens` genererer en ny nøgle ved hver import, så den kan ikke deles på tværs af
processer. Her skrives nøglen én gang til en PEM-fil (sti i `PERF_KEY_FILE`); serveren
validerer med `tests.tokens.make_validator()` og en nøgleudbyder for den delte offentlige nøgle,
og loadgeneratoren signerer tokens med samme claims-format som `tests.tokens.make_token()`.
"""

import os
import time
import uuid
from pathlib import Path
from typing import Any

import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from app.infrastructure.auth.entra import EntraTokenValidator, InvalidTokenError
from tests.tokens import AUDIENCE, ISSUER_TEMPLATE, KID, SCOPE, make_validator

KEY_FILE_ENV = "PERF_KEY_FILE"  # bevidst uden RISK_-præfiks (se tests/__init__.py)
TOKEN_LIFETIME_SECONDS = 4 * 3600


def write_private_key(path: Path) -> None:
    key = rsa.generate_private_key(public_exponent=65537, key_size=3072)
    pem = key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )
    path.write_bytes(pem)
    path.chmod(0o600)


def load_private_key(path: Path) -> rsa.RSAPrivateKey:
    key = serialization.load_pem_private_key(path.read_bytes(), password=None)
    if not isinstance(key, rsa.RSAPrivateKey):
        raise TypeError("Perf-nøglen skal være en RSA-nøgle")
    return key


class SharedKeyProvider:
    def __init__(self, public_key: rsa.RSAPublicKey) -> None:
        self._public_key = public_key

    async def get_signing_key(self, kid: str) -> Any:
        if kid != KID:
            raise InvalidTokenError("unknown_signing_key")
        return self._public_key


def validator_from_env() -> EntraTokenValidator:
    key = load_private_key(Path(os.environ[KEY_FILE_ENV]))
    return make_validator(key_provider=SharedKeyProvider(key.public_key()))


class TokenSigner:
    def __init__(self, key_file: Path) -> None:
        self._key = load_private_key(key_file)

    def token(self, tid: uuid.UUID, oid: uuid.UUID, name: str) -> str:
        now = int(time.time())
        payload = {
            "aud": AUDIENCE,
            "iss": ISSUER_TEMPLATE.format(tid=tid),
            "tid": str(tid),
            "oid": str(oid),
            "scp": SCOPE,
            "iat": now,
            "nbf": now,
            "exp": now + TOKEN_LIFETIME_SECONDS,
            "name": name,
            "preferred_username": f"{oid.hex[:8]}@perf.example.test",
        }
        return jwt.encode(payload, self._key, algorithm="RS256", headers={"kid": KID})
