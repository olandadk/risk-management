"""Fase 12b (ONB-007): inputvalidering og CLI uden database.

Exitkode 2 skal komme før enhver databaseforbindelse, og hverken output eller fejlmeddelelser
må gentage personoplysninger. Leverandørfunktionen må ikke have en HTTP-route (B1).
"""

import io
import json
import uuid
from typing import Any

import pytest
from fastapi.routing import APIRoute

from app.core.config import Settings
from app.domain.provisioning import ProvisioningInputError, parse_provisioning_request
from app.main import create_app
from app.provisioning.__main__ import EXIT_INVALID, build_parser, main

VALID: dict[str, str | None] = {
    "code": "OLANDA",
    "name": "Olanda ApS",
    "entra_directory_id": str(uuid.uuid4()),
    "admin_object_id": str(uuid.uuid4()),
    "admin_display_name": "Olanda Admin",
}


def _parse(**overrides: str | None) -> Any:
    return parse_provisioning_request(**{**VALID, **overrides})  # type: ignore[arg-type]


def test_valid_request_defaults() -> None:
    request = _parse(name="  Olanda ApS  ")
    assert request.name == "Olanda ApS"
    assert request.admin_language == "da"
    assert request.admin_email is None
    assert request.uses_central_saas_app is True
    assert request.admin_identity.entra_tenant_id == uuid.UUID(VALID["entra_directory_id"])


@pytest.mark.parametrize(
    ("overrides", "field"),
    [
        ({"code": "olanda"}, "--code"),
        ({"code": "A"}, "--code"),
        ({"code": "-ABC"}, "--code"),
        ({"code": "A" * 32}, "--code"),
        ({"code": None}, "--code"),
        ({"name": "   "}, "--name"),
        ({"name": "x" * 201}, "--name"),
        ({"entra_directory_id": "not-a-uuid"}, "--entra-directory-id"),
        ({"entra_directory_id": None}, "--entra-directory-id"),
        ({"admin_object_id": ""}, "--admin-object-id"),
        ({"admin_display_name": ""}, "--admin-display-name"),
        ({"admin_email": "no-at-sign"}, "--admin-email"),
        ({"admin_language": "de"}, "--admin-language"),
        ({"dedicated_entra_client_id": "xyz"}, "--dedicated-entra-client-id"),
    ],
)
def test_invalid_input_names_the_field_without_echoing_the_value(
    overrides: dict[str, str | None], field: str
) -> None:
    with pytest.raises(ProvisioningInputError) as error:
        _parse(**overrides)
    assert error.value.field == field
    for value in overrides.values():
        if value and len(value) > 3:
            assert value not in str(error.value)


def test_dedicated_client_and_codes_at_the_boundaries() -> None:
    client_id = uuid.uuid4()
    request = _parse(code="A" * 31, dedicated_entra_client_id=str(client_id), admin_language="en")
    assert request.uses_central_saas_app is False
    assert request.dedicated_entra_client_id == client_id
    assert _parse(code="AB").code == "AB"


def test_parser_reads_environment_and_command_line_wins() -> None:
    env = {"RISK_PROVISION_CODE": "FROMENV", "RISK_PROVISION_ADMIN_LANGUAGE": "en"}
    args = build_parser(env).parse_args(["provision-tenant", "--code", "FROMCLI"])
    assert (args.code, args.admin_language, args.name) == ("FROMCLI", "en", None)


def _main(argv: list[str], settings: Settings) -> tuple[int, dict[str, Any]]:
    out = io.StringIO()
    status = main(argv, env={}, settings=settings, stdout=out)
    return status, json.loads(out.getvalue())


def test_invalid_input_exits_2_before_any_database_access() -> None:
    status, body = _main(
        ["provision-tenant", "--code", "bad", "--admin-display-name", "Secret Person"],
        Settings(database_url=None),
    )
    assert status == EXIT_INVALID
    assert body == {
        "result": "invalid",
        "field": "--code",
        "message": "must match ^[A-Z0-9][A-Z0-9_-]{1,30}$",
    }


def test_missing_database_configuration_exits_2() -> None:
    argv = ["provision-tenant"] + [
        token
        for key, value in VALID.items()
        for token in (f"--{key.replace('_', '-')}", str(value))
    ]
    status, body = _main(argv, Settings(database_url=None, identity_resolver_database_url=None))
    assert status == EXIT_INVALID and body["result"] == "invalid"
    assert "Olanda" not in json.dumps(body)


def test_no_http_route_for_supplier_provisioning() -> None:
    """B1: ingen HTTP-flade. 04 er uændret; ingen route nævner tenant-oprettelse/provisionering."""
    app = create_app(Settings(database_url=None))
    for route in app.routes:
        if isinstance(route, APIRoute):
            assert "provision" not in route.path.lower()
            assert not (route.path.rstrip("/").endswith("/tenants") and "POST" in route.methods)
