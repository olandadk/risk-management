"""Fase 10 end-to-end mod PostgreSQL: `createRiskReport` (UX-015; REP-001–REP-006; F10-04–F10-13).

Dækker 06 §10 »Rapport«: samme risikosæt i PDF og PPTX, lukkede med, kladder/slettede/tilknyttede
ude, filformat og headers, audit, idempotens, adgang og grænser. Renderingen er rigtig Chromium og
python-pptx, så testene kontrollerer filernes tekstindhold.
"""

import io
import re
import uuid
from typing import Any

import httpx
import pytest
from pptx import Presentation
from pypdf import PdfReader
from sqlalchemy import func, select, text

from app.application.reports import SNAPSHOT_ISOLATION, ReportLimits
from app.infrastructure.db.models import AuditEvent
from app.infrastructure.db.repositories.dashboard import DashboardRepository
from app.infrastructure.db.tenant_session import selected_tenant_transaction, tenant_transaction
from tests.integration.factories import create_tenant
from tests.integration.test_phase4_api import Factory, V, _create_unit, _validate, admin_of
from tests.integration.test_phase6_api import Env, _active_risk, _draft, _env, _get
from tests.integration.test_phase7_api import _cross, _link
from tests.integration.test_phase8_api import _close, _trash

pytestmark = [pytest.mark.integration, pytest.mark.anyio]

REPORTS = "/units/{unitType}/{unitId}/reports"
PDF = "application/pdf"
PPTX = "application/vnd.openxmlformats-officedocument.presentationml.presentation"


async def _report(
    api: httpx.AsyncClient,
    env: Env,
    *,
    fmt: str = "PDF",
    language: str = "da",
    actor: Any = None,
    unit_id: str | None = None,
    key: str | None = None,
) -> httpx.Response:
    return await api.post(
        f"{V}/units/PROJECT/{unit_id or env.unit_id}/reports",
        headers=(actor or env.user).post(key),
        json={"format": fmt, "language": language},
    )


def _assert_binary_contract(spec: dict[str, Any], response: httpx.Response, media: str) -> None:
    declared = spec["paths"][REPORTS]["post"]["responses"]["200"]
    assert response.status_code == 200, response.text
    assert response.headers["content-type"] == media
    assert media in declared["content"]
    assert "Content-Disposition" in declared["headers"]


def _pdf_text(data: bytes) -> str:
    reader = PdfReader(io.BytesIO(data))
    return re.sub(r"\s+", " ", "".join(page.extract_text() for page in reader.pages))


def _pptx_text(data: bytes) -> str:
    texts = []
    for slide in Presentation(io.BytesIO(data)).slides:
        for shape in slide.shapes:
            if shape.has_text_frame:
                texts.append(shape.text_frame.text)
            if shape.has_table:
                texts += [c.text_frame.text for row in shape.table.rows for c in row.cells]
    return "\n".join(texts)


def _ids(text: str, candidates: list[str]) -> set[str]:
    """Risk ID'er, der forekommer som hele ord i den udtrukne tekst.

    Risk ID'er kan være præfikser af hinanden (R-1/R-10), derfor ordgrænser. pypdf indsætter
    afhængigt af glyfafstanden af og til et mellemrum inde i et ID (fx »UF9 1D40-003«). Det
    afhænger af den tilfældige enhedskode og gjorde testen periodisk ustabil (F12-10). Derfor
    tolereres ét mellemrum mellem ID'ets tegn.
    """

    def pattern(code: str) -> str:
        return r"\s?".join(re.escape(ch) for ch in code)

    return {c for c in candidates if re.search(rf"(?<![\w-]){pattern(c)}(?![\w-])", text)}


async def _audit_count(factory: Factory, env: Env) -> int:
    async with tenant_transaction(factory, env.tenant.scope) as tx:
        return int(
            await tx.session.scalar(
                select(func.count())
                .select_from(AuditEvent)
                .where(AuditEvent.action_type == "report.generated")
            )
            or 0
        )


# --------------------------------------------------------------------------- omfang


async def test_pdf_and_pptx_contain_the_same_owned_reportable_risks(
    api: httpx.AsyncClient, session_factory: Factory, openapi_spec: dict[str, Any]
) -> None:
    """REP-002/003, DEL-003, LNK-006, UX-A33: ejede aktiverede inkl. lukkede; resten udeladt."""
    cross = await _cross(api, session_factory)
    env = cross.env
    active = await _active_risk(api, env, title="Aktiv risiko")
    closed = await _active_risk(api, env, title="Lukket risiko")
    await _close(api, env, closed)
    linked = await _active_risk(api, env, title="Tværgående risiko")
    assert (await _link(api, cross, linked["id"])).status_code == 201
    draft = await _draft(api, env, title="Kladde-risiko")
    trashed = await _active_risk(api, env, title="Slettet risiko")
    await _trash(api, env, await _get(api, env, trashed["id"]))
    foreign_env = Env(**{**env.__dict__, "unit": cross.unit_b, "user": cross.user_b})
    foreign = await _active_risk(api, foreign_env, title="Anden enheds risiko")

    everything = [r["riskCode"] for r in (active, closed, linked, draft, trashed, foreign)]
    expected = {active["riskCode"], closed["riskCode"], linked["riskCode"]}

    pdf = await _report(api, env, fmt="PDF")
    _assert_binary_contract(openapi_spec, pdf, PDF)
    pptx = await _report(api, env, fmt="PPTX", language="en")
    _assert_binary_contract(openapi_spec, pptx, PPTX)

    pdf_text, pptx_text = _pdf_text(pdf.content), _pptx_text(pptx.content)
    assert _ids(pdf_text, everything) == expected
    assert _ids(pptx_text, everything) == expected
    assert "Lukket" in pdf_text and "Closed" in pptx_text  # lukkede medtages (REP-002)
    assert "Kladde-risiko" not in pdf_text and "Slettet risiko" not in pptx_text

    code = env.unit["code"]
    assert re.fullmatch(
        rf'attachment; filename="risikorapport-{code}-\d{{4}}-\d{{2}}-\d{{2}}\.pdf"; '
        rf"filename\*=UTF-8''risikorapport-{code}-\d{{4}}-\d{{2}}-\d{{2}}\.pdf",
        pdf.headers["content-disposition"],
    )
    assert pptx.headers["content-disposition"].startswith(
        f'attachment; filename="risk-report-{code}-'
    )
    assert pdf.headers["cache-control"] == "no-store"

    # Den tilknyttede enhed rapporterer kun egne risici; den tværgående tælles hos ejeren (LNK-006).
    other = await _report(api, env, actor=cross.user_b, unit_id=cross.b)
    assert _ids(_pdf_text(other.content), everything) == {foreign["riskCode"]}


async def test_audit_and_idempotent_replay(
    api: httpx.AsyncClient, session_factory: Factory, openapi_spec: dict[str, Any]
) -> None:
    """F10-06/F10-07: auditeret én gang; gentagelse giver filen igen; anden payload → 409."""
    env = await _env(api, session_factory)
    await _active_risk(api, env)
    key = f"key-{uuid.uuid4()}"
    first = await _report(api, env, key=key)
    replay = await _report(api, env, key=key)
    assert first.status_code == replay.status_code == 200
    assert replay.content.startswith(b"%PDF")
    assert await _audit_count(session_factory, env) == 1
    reused = await _report(api, env, key=key, fmt="PPTX")
    assert reused.status_code == 409
    _validate(openapi_spec, REPORTS, "post", reused)

    events = await api.get(
        f"{V}/tenants/{env.tenant.scope.tenant_id}/audit-events",
        headers=env.admin.headers(),
        params={"objectId": env.unit_id},
    )
    (event,) = [e for e in events.json()["items"] if e["action"] == "report.generated"]
    assert event["after"] == {
        "format": "PDF",
        "language": "da",
        "riskCount": 1,
        "fileName": first.headers["content-disposition"].split('"')[1],
    }


# --------------------------------------------------------------------------- adgang og fejl


async def test_access_is_limited_to_visible_units(
    api: httpx.AsyncClient, session_factory: Factory, openapi_spec: dict[str, Any]
) -> None:
    """F10-04: synlig enhed (medlem/virksomhedsadmin); ellers neutral 404 – også cross-tenant."""
    env = await _env(api, session_factory)
    await _active_risk(api, env)
    assert (await _report(api, env, actor=env.admin)).status_code == 200  # admin uden medlemskab
    assert (await _report(api, env, actor=env.unit_admin, fmt="PPTX")).status_code == 200
    for response in (
        await _report(api, env, actor=env.outsider),
        await _report(api, env, unit_id=str(uuid.uuid4())),
        await _report(api, env, actor=admin_of(await create_tenant(session_factory))),
    ):
        assert response.status_code == 404
        _validate(openapi_spec, REPORTS, "post", response)
    wrong_type = await api.post(
        f"{V}/units/PROGRAM/{env.unit_id}/reports",
        headers=env.user.post(),
        json={"format": "PDF", "language": "da"},
    )
    assert wrong_type.status_code == 404


@pytest.mark.parametrize(
    "body",
    [{"format": "DOCX", "language": "da"}, {"format": "PDF", "language": "de"}, {"format": "PDF"}],
)
async def test_invalid_request_is_422(
    api: httpx.AsyncClient,
    session_factory: Factory,
    openapi_spec: dict[str, Any],
    body: dict[str, Any],
) -> None:
    env = await _env(api, session_factory)
    response = await api.post(
        f"{V}/units/PROJECT/{env.unit_id}/reports", headers=env.user.post(), json=body
    )
    assert response.status_code == 422
    _validate(openapi_spec, REPORTS, "post", response)


async def test_limits_and_empty_unit(
    api: httpx.AsyncClient,
    session_factory: Factory,
    openapi_spec: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """SYNC-004/F10-13: over grænsen → 409 uden audit; tom enhed → gyldig rapport."""
    env = await _env(api, session_factory)
    empty = await _report(api, env, fmt="PPTX")
    assert empty.status_code == 200
    assert "Enheden ejer ingen aktiverede risici." in _pptx_text(empty.content)

    await _active_risk(api, env)
    await _active_risk(api, env, title="Endnu en")
    service = api._transport.app.state.report_service  # type: ignore[attr-defined]
    monkeypatch.setattr(service, "_limits", ReportLimits(max_risks=1, render_timeout_seconds=60))
    too_many = await _report(api, env)
    assert too_many.status_code == 409
    _validate(openapi_spec, REPORTS, "post", too_many)
    assert await _audit_count(session_factory, env) == 1  # kun den tomme rapport


async def test_snapshot_transaction_is_repeatable_read(session_factory: Factory) -> None:
    """F10-05: rapportsnapshot i REPEATABLE READ; niveauet lækker ikke til næste transaktion."""
    tenant = await create_tenant(session_factory)
    tenant_id = tenant.scope.tenant_id
    async with selected_tenant_transaction(
        session_factory, tenant_id, isolation_level=SNAPSHOT_ISOLATION
    ) as session:
        assert await session.scalar(text("SHOW transaction_isolation")) == "repeatable read"
    async with selected_tenant_transaction(session_factory, tenant_id) as session:
        assert await session.scalar(text("SHOW transaction_isolation")) == "read committed"


async def test_program_report_excludes_risks_of_its_projects(
    api: httpx.AsyncClient, session_factory: Factory, openapi_spec: dict[str, Any]
) -> None:
    """REP-002/UX-A33: programrapporten indeholder kun programmets egne risici."""
    env = await _env(api, session_factory)
    admin_id = str(env.tenant.admin_user_id)
    program = await _create_unit(api, env.admin, "programs", admin_id)
    child = await _create_unit(api, env.admin, "projects", admin_id, program_id=program["id"])
    child_env = Env(**{**env.__dict__, "unit": child, "user": env.admin})
    child_risk = await _active_risk(api, child_env, title="Projektets risiko")
    response = await api.post(
        f"{V}/units/PROGRAM/{program['id']}/reports",
        headers=env.admin.post(),
        json={"format": "PDF", "language": "en"},
    )
    _assert_binary_contract(openapi_spec, response, PDF)
    text = _pdf_text(response.content)
    assert _ids(text, [program["code"]]) == {program["code"]}
    assert not _ids(text, [child_risk["riskCode"]]) and "Projektets risiko" not in text


async def test_no_effective_matrix_is_409(
    api: httpx.AsyncClient,
    session_factory: Factory,
    openapi_spec: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """F10-13: uden gældende matrix kan zonerne ikke slås op (MAT-007) → 409 uden audit."""
    env = await _env(api, session_factory)

    async def none(*_: Any, **__: Any) -> None:
        return None

    monkeypatch.setattr(DashboardRepository, "effective_matrix_version_id", none)
    response = await _report(api, env)
    assert response.status_code == 409
    _validate(openapi_spec, REPORTS, "post", response)
    assert await _audit_count(session_factory, env) == 0
