"""Bearer-autentifikation (03 »Binding decisions«; Gate E).

Kun `Authorization: Bearer <token>` accepteres (ingen cookies/BFF). Mangler tokenet, er det
ugyldigt, eller mangler auth-konfigurationen, svares 401 med `WWW-Authenticate: Bearer` (fail
closed). Tokenet og headeren logges aldrig; kun en kort afvisningskategori.
"""

import logging
from typing import Annotated

from fastapi import Depends, Request

from app.api.problem import ProblemError
from app.domain.identity import EntraIdentity
from app.infrastructure.auth.entra import EntraTokenValidator, InvalidTokenError

logger = logging.getLogger(__name__)


def _unauthorized() -> ProblemError:
    return ProblemError(401, headers={"WWW-Authenticate": "Bearer"})


async def require_identity(request: Request) -> EntraIdentity:
    validator = getattr(request.app.state, "token_validator", None)
    header = request.headers.get("Authorization", "")
    scheme, _, token = header.partition(" ")
    token = token.strip()
    if scheme.lower() != "bearer" or not token:
        raise _unauthorized()
    if not isinstance(validator, EntraTokenValidator):
        logger.warning("token rejected", extra={"fields": {"reason": "auth_not_configured"}})
        raise _unauthorized()
    try:
        return await validator.validate(token)
    except InvalidTokenError as exc:
        logger.info("token rejected", extra={"fields": {"reason": exc.reason}})
        raise _unauthorized() from None


IdentityDep = Annotated[EntraIdentity, Depends(require_identity)]
