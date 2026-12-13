"""Midlertidig perf-database (samme mønster som `tests/integration/conftest.py::test_database`).

`CREATE DATABASE risk_perf_<suffix>`, `alembic upgrade head` som migrations-/ejerrolle og
midlertidige LOGIN-roller `IN ROLE risk_app` / `risk_identity_resolver` (02b), så API'et kører med
runtime-privilegier. Alt fjernes igen, medmindre `--keep-db` er angivet; oplysninger om en bevaret
database gemmes i en lille JSON-fil, så en ny kørsel kan genbruge den.
"""

import json
import os
import secrets
import uuid
from dataclasses import asdict, dataclass
from pathlib import Path

import psycopg
from alembic import command
from alembic.config import Config
from psycopg import sql
from sqlalchemy.engine import URL, make_url

from app.infrastructure.database import SEARCH_PATH

BACKEND_DIR = Path(__file__).resolve().parents[1]


@dataclass(frozen=True)
class PerfDatabase:
    name: str
    admin_url: str
    owner_url: str
    app_url: str
    resolver_url: str
    app_role: str
    resolver_role: str

    def save(self, path: Path) -> None:
        path.write_text(json.dumps(asdict(self), indent=2))
        path.chmod(0o600)

    @classmethod
    def load(cls, path: Path) -> "PerfDatabase":
        return cls(**json.loads(path.read_text()))


def libpq(url: str) -> str:
    """psycopg-forbindelsesstreng (uden SQLAlchemy-driverpræfiks)."""
    return make_url(url).set(drivername="postgresql").render_as_string(hide_password=False)


def connect_owner(database: "PerfDatabase", *, autocommit: bool = False) -> psycopg.Connection:
    """Ejer-/migrationsforbindelse med applikationens search_path (seed og EXPLAIN)."""
    conn = psycopg.connect(libpq(database.owner_url), autocommit=autocommit)
    conn.execute(sql.SQL("SET search_path TO {}").format(sql.SQL(SEARCH_PATH)))
    if not autocommit:
        conn.commit()
    return conn


def _sa(url: URL) -> str:
    return url.render_as_string(hide_password=False)


def _alembic_upgrade(owner_url: str) -> None:
    previous = os.environ.get("RISK_MIGRATION_DATABASE_URL")
    os.environ["RISK_MIGRATION_DATABASE_URL"] = owner_url
    try:
        command.upgrade(Config(str(BACKEND_DIR / "alembic.ini")), "head")
    finally:
        if previous is None:
            os.environ.pop("RISK_MIGRATION_DATABASE_URL", None)
        else:
            os.environ["RISK_MIGRATION_DATABASE_URL"] = previous


def create_database(admin_url: str) -> PerfDatabase:
    admin = make_url(admin_url)
    suffix = uuid.uuid4().hex[:10]
    db_name = f"risk_perf_{suffix}"
    app_role, resolver_role = f"risk_app_p{suffix}", f"risk_resolver_p{suffix}"
    app_pw, resolver_pw = secrets.token_hex(16), secrets.token_hex(16)
    with psycopg.connect(libpq(admin_url), autocommit=True) as conn:
        conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(db_name)))
    owner = admin.set(database=db_name)
    database = PerfDatabase(
        name=db_name,
        admin_url=admin_url,
        owner_url=_sa(owner),
        app_url=_sa(owner.set(username=app_role, password=app_pw)),
        resolver_url=_sa(owner.set(username=resolver_role, password=resolver_pw)),
        app_role=app_role,
        resolver_role=resolver_role,
    )
    try:
        _alembic_upgrade(database.owner_url)
        with psycopg.connect(libpq(database.owner_url), autocommit=True) as conn:
            for role, pw, member_of in (
                (app_role, app_pw, "risk_app"),
                (resolver_role, resolver_pw, "risk_identity_resolver"),
            ):
                conn.execute(
                    sql.SQL("CREATE ROLE {} LOGIN PASSWORD {} IN ROLE {}").format(
                        sql.Identifier(role), sql.Literal(pw), sql.Identifier(member_of)
                    )
                )
    except BaseException:
        drop_database(database)
        raise
    return database


def drop_database(database: PerfDatabase) -> None:
    """Fjerner kun den database og de roller, harnessen selv har oprettet."""
    if not database.name.startswith("risk_perf_"):
        raise ValueError(f"Nægter at slette {database.name!r}: ikke en perf-database")
    with psycopg.connect(libpq(database.admin_url), autocommit=True) as conn:
        conn.execute(
            sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(database.name))
        )
        for role in (database.app_role, database.resolver_role):
            conn.execute(sql.SQL("DROP ROLE IF EXISTS {}").format(sql.Identifier(role)))


def server_version(database: PerfDatabase) -> str:
    with psycopg.connect(libpq(database.owner_url)) as conn:
        row = conn.execute("SELECT version()").fetchone()
    return str(row[0]) if row else "ukendt"
