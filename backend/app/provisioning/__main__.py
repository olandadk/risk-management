"""`python -m app.provisioning provision-tenant` – leverandørstyret tenantprovisionering (ONB-007).

CR-2026-12-14-onb007-tenant-provisioning. Køres som Container Apps Job `job-risk-<env>-provision`
(se docs/operations/runbook.md §3.4) eller lokalt mod en udviklingsdatabase.

Hvert argument kan også gives som miljøvariabel `RISK_PROVISION_<NAVN>` (fx
`RISK_PROVISION_CODE`), så jobbet kan startes uden at ændre containerens kommando. Et
kommandolinjeargument har forrang. Databaseforbindelser: `RISK_DATABASE_URL` (runtime-rollen,
medlem af risk_app) og `RISK_IDENTITY_RESOLVER_DATABASE_URL` (risk_identity_resolver).

Exitkoder: 0 created/already_provisioned · 1 uventet fejl · 2 ugyldigt input/konfiguration ·
3 konflikt · 4 ingen publiceret produktskabelon. Stdout får én JSON-linje uden personoplysninger.
"""

import argparse
import asyncio
import json
import os
import sys
from collections.abc import Mapping, Sequence
from typing import Any, TextIO

from app.application.provisioning import ProvisioningResult, TenantProvisioningService
from app.core.config import Settings
from app.core.logging import configure_logging
from app.domain.provisioning import (
    NoPublishedTemplateError,
    ProvisioningConflictError,
    ProvisioningInputError,
    TenantProvisioningRequest,
    parse_provisioning_request,
)
from app.infrastructure.database import create_engine, create_session_factory

EXIT_OK = 0
EXIT_ERROR = 1
EXIT_INVALID = 2
EXIT_CONFLICT = 3
EXIT_NO_TEMPLATE = 4

ENV_PREFIX = "RISK_PROVISION_"
# (argument, hjælpetekst). Miljøvariablen er ENV_PREFIX + navnet med _ i stedet for -.
_ARGUMENTS: tuple[tuple[str, str], ...] = (
    ("code", "Tenantkode, ^[A-Z0-9][A-Z0-9_-]{1,30}$ (unik)."),
    ("name", "Tenantnavn."),
    ("entra-directory-id", "Kundens Entra tenant-ID (tid)."),
    ("admin-object-id", "Første administrators Entra object ID (oid)."),
    ("admin-display-name", "Første administrators visningsnavn."),
    ("admin-email", "Valgfri e-mail for første administrator (B3)."),
    ("admin-language", "da eller en (standard da)."),
    ("dedicated-entra-client-id", "Kun dedikeret installation: kundens app-registrering (B5)."),
)
# Container Apps sætter execution-navnet; bruges som korrelations-/request-ID i audit.
_EXECUTION_ENV = "CONTAINER_APP_JOB_EXECUTION_NAME"


def _env_name(argument: str) -> str:
    return ENV_PREFIX + argument.upper().replace("-", "_")


def build_parser(env: Mapping[str, str]) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m app.provisioning",
        description="Leverandørstyret provisionering (ONB-007). Ingen HTTP-flade.",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    provision = commands.add_parser(
        "provision-tenant",
        help="Opret tenant og første TENANT_ADMIN (idempotent).",
        description=f"Hvert argument kan også sættes som {ENV_PREFIX}<NAVN>.",
    )
    for argument, help_text in _ARGUMENTS:
        variable = _env_name(argument)
        provision.add_argument(
            f"--{argument}",
            default=env.get(variable),
            metavar="VALUE",
            help=f"{help_text} [{variable}]",
        )
    return parser


def _emit(stream: TextIO, payload: dict[str, Any]) -> None:
    stream.write(json.dumps(payload, separators=(",", ":")) + "\n")
    stream.flush()


async def _provision(
    request: TenantProvisioningRequest, app_url: str, resolver_url: str, correlation: str | None
) -> ProvisioningResult:
    app_engine = create_engine(app_url, pool_size=1)
    resolver_engine = create_engine(resolver_url, pool_size=1)
    try:
        service = TenantProvisioningService(create_session_factory(app_engine), resolver_engine)
        return await service.provision(request, correlation=correlation)
    finally:
        await app_engine.dispose()
        await resolver_engine.dispose()


def main(
    argv: Sequence[str] | None = None,
    *,
    env: Mapping[str, str] | None = None,
    settings: Settings | None = None,
    stdout: TextIO | None = None,
) -> int:
    environ = os.environ if env is None else env
    out = sys.stdout if stdout is None else stdout
    args = build_parser(environ).parse_args(argv)
    try:
        request = parse_provisioning_request(
            code=args.code,
            name=args.name,
            entra_directory_id=args.entra_directory_id,
            admin_object_id=args.admin_object_id,
            admin_display_name=args.admin_display_name,
            admin_email=args.admin_email,
            admin_language=args.admin_language,
            dedicated_entra_client_id=args.dedicated_entra_client_id,
        )
    except ProvisioningInputError as exc:
        _emit(out, {"result": "invalid", "field": exc.field, "message": exc.message})
        return EXIT_INVALID

    try:
        config = Settings() if settings is None else settings
    except ValueError:
        # Pydantic-fejl uden inputværdier (hide_input_in_errors); ingen secrets i output.
        _emit(out, {"result": "invalid", "message": "Invalid RISK_* configuration"})
        return EXIT_INVALID
    app_url, resolver_url = config.database_url, config.identity_resolver_database_url
    if app_url is None or resolver_url is None:
        _emit(
            out,
            {
                "result": "invalid",
                "message": "RISK_DATABASE_URL and RISK_IDENTITY_RESOLVER_DATABASE_URL are required",
            },
        )
        return EXIT_INVALID
    configure_logging(config.log_level)

    try:
        result = asyncio.run(
            _provision(
                request,
                app_url.get_secret_value(),
                resolver_url.get_secret_value(),
                environ.get(_EXECUTION_ENV),
            )
        )
    except ProvisioningConflictError:
        _emit(
            out,
            {
                "result": "conflict",
                "message": "Tenant code, Entra directory or first administrator conflicts with "
                "an existing tenant. Nothing was changed.",
            },
        )
        return EXIT_CONFLICT
    except NoPublishedTemplateError:
        _emit(out, {"result": "no_published_template", "message": "Nothing was changed."})
        return EXIT_NO_TEMPLATE
    except Exception as exc:  # neutral besked: kun fejltypen, aldrig detaljer eller input
        _emit(out, {"result": "error", "errorType": type(exc).__name__})
        return EXIT_ERROR
    _emit(
        out,
        {
            "result": result.result,
            "tenantId": str(result.tenant_id),
            "adminUserId": str(result.admin_user_id),
        },
    )
    return EXIT_OK


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
