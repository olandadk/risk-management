"""Fixtures for databaseintegrationstests (Fase 2, Gate B).

Pr. testsession oprettes en midlertidig, tom database via `RISK_TEST_DATABASE_URL` (en rolle
med CREATEDB/CREATEROLE – lokalt og i CI superuser), og `alembic upgrade head` køres mod den.
Derefter oprettes midlertidige LOGIN-roller med medlemskab af `risk_app` hhv.
`risk_identity_resolver` (02b), så tests kører med de samme privilegier som runtime.
Alt fjernes igen ved sessionens afslutning.
"""

import os
import secrets
import uuid
from collections.abc import AsyncIterator, Iterator
from dataclasses import dataclass
from pathlib import Path

import httpx
import psycopg
import pytest
from alembic import command
from alembic.config import Config
from psycopg import sql
from pydantic import SecretStr
from sqlalchemy.engine import URL, make_url
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.infrastructure.database import create_engine, create_session_factory
from app.main import create_app
from tests.tokens import make_validator

ADMIN_URL = os.environ.get("RISK_TEST_DATABASE_URL")
BACKEND_DIR = Path(__file__).resolve().parents[2]

requires_db = pytest.mark.skipif(not ADMIN_URL, reason="RISK_TEST_DATABASE_URL er ikke sat")


@dataclass(frozen=True)
class MigratedDatabase:
    name: str
    owner_url: str  # migrations-/ejerrolle (superuser lokalt) – kun til opsætning og kontrol
    app_url: str  # LOGIN-rolle med medlemskab af risk_app
    resolver_url: str  # LOGIN-rolle med medlemskab af risk_identity_resolver
    app_role: str
    resolver_role: str


def _libpq(url: URL) -> str:
    return url.set(drivername="postgresql").render_as_string(hide_password=False)


def _sa(url: URL) -> str:
    return url.render_as_string(hide_password=False)


def run_alembic_upgrade(database_url: str) -> None:
    previous = os.environ.get("RISK_MIGRATION_DATABASE_URL")
    os.environ["RISK_MIGRATION_DATABASE_URL"] = database_url
    try:
        command.upgrade(Config(str(BACKEND_DIR / "alembic.ini")), "head")
    finally:
        if previous is None:
            os.environ.pop("RISK_MIGRATION_DATABASE_URL", None)
        else:
            os.environ["RISK_MIGRATION_DATABASE_URL"] = previous


@pytest.fixture(scope="session")
def test_database() -> Iterator[MigratedDatabase]:
    if not ADMIN_URL:
        pytest.skip("RISK_TEST_DATABASE_URL er ikke sat")
    admin = make_url(ADMIN_URL)
    suffix = uuid.uuid4().hex[:10]
    db_name = f"risk_test_{suffix}"
    app_role, resolver_role = f"risk_app_t{suffix}", f"risk_resolver_t{suffix}"
    app_pw, resolver_pw = secrets.token_hex(16), secrets.token_hex(16)

    with psycopg.connect(_libpq(admin), autocommit=True) as conn:
        conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(db_name)))
    owner = admin.set(database=db_name)
    try:
        run_alembic_upgrade(_sa(owner))
        with psycopg.connect(_libpq(owner), autocommit=True) as conn:
            for role, pw, member_of in (
                (app_role, app_pw, "risk_app"),
                (resolver_role, resolver_pw, "risk_identity_resolver"),
            ):
                conn.execute(
                    sql.SQL("CREATE ROLE {} LOGIN PASSWORD {} IN ROLE {}").format(
                        sql.Identifier(role), sql.Literal(pw), sql.Identifier(member_of)
                    )
                )
        yield MigratedDatabase(
            name=db_name,
            owner_url=_sa(owner),
            app_url=_sa(owner.set(username=app_role, password=app_pw)),
            resolver_url=_sa(owner.set(username=resolver_role, password=resolver_pw)),
            app_role=app_role,
            resolver_role=resolver_role,
        )
    finally:
        with psycopg.connect(_libpq(admin), autocommit=True) as conn:
            conn.execute(
                sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(db_name))
            )
            for role in (app_role, resolver_role):
                conn.execute(sql.SQL("DROP ROLE IF EXISTS {}").format(sql.Identifier(role)))


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
async def app_engine(test_database: MigratedDatabase) -> AsyncIterator[AsyncEngine]:
    engine = create_engine(test_database.app_url, pool_size=10, max_overflow=20)
    yield engine
    await engine.dispose()


@pytest.fixture
async def owner_engine(test_database: MigratedDatabase) -> AsyncIterator[AsyncEngine]:
    engine = create_engine(test_database.owner_url)
    yield engine
    await engine.dispose()


@pytest.fixture
async def resolver_engine(test_database: MigratedDatabase) -> AsyncIterator[AsyncEngine]:
    engine = create_engine(test_database.resolver_url)
    yield engine
    await engine.dispose()


@pytest.fixture
def session_factory(app_engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return create_session_factory(app_engine)


@pytest.fixture
async def api(test_database: MigratedDatabase) -> AsyncIterator[httpx.AsyncClient]:
    app = create_app(
        Settings(
            database_url=SecretStr(test_database.app_url),
            identity_resolver_database_url=SecretStr(test_database.resolver_url),
        )
    )
    app.state.token_validator = make_validator()
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        yield client
    await app.state.tenant_service._contexts._session_factory.kw["bind"].dispose()
    await app.state.identity_service._engine.dispose()
