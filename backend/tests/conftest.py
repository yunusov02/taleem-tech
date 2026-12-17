"""Test environment: a throwaway PostgreSQL database and an in-memory Redis.

Connection settings come from TEST_DB_* variables (see README). The database
name always ends with "_test" so a run can never touch a development database.
The schema is built by the real migrations: security policies live only there.
"""

import os
import subprocess
import sys

TEST_DB_NAME = os.environ.get("TEST_DB_NAME", "tizm_test")
if not TEST_DB_NAME.endswith("_test"):
    raise RuntimeError("TEST_DB_NAME must end with '_test'")

# Must be set before anything from `apps` is imported: settings load on import.
os.environ.update(
    DB_HOST=os.environ.get("TEST_DB_HOST", "localhost"),
    DB_PORT=os.environ.get("TEST_DB_PORT", "5432"),
    DB_USER=os.environ.get("TEST_DB_USER", "postgres"),
    DB_PASSWORD=os.environ.get("TEST_DB_PASSWORD", "postgres"),
    DB_NAME=TEST_DB_NAME,
    REDIS_HOST="localhost",
    REDIS_PORT="6379",
    SECRET_KEY="test-secret-key-that-is-long-enough-for-hs256",
    COOKIE_SECURE="true",
    ADMIN_USERNAME="platform-admin",
    ADMIN_PASSWORD="platform-admin-password",
)

from datetime import date, time, timedelta  # noqa: E402
from itertools import count  # noqa: E402
from types import SimpleNamespace  # noqa: E402

import asyncpg  # noqa: E402
import fakeredis  # noqa: E402
import httpx  # noqa: E402
import pytest  # noqa: E402
from sqlalchemy import text  # noqa: E402
from sqlmodel import SQLModel  # noqa: E402

import apps.db.redis as redis_module  # noqa: E402
from apps import clock  # noqa: E402
from apps.brand import dns, hosts  # noqa: E402
from apps.db.session import AsyncSessionLocal, engine  # noqa: E402
from apps.settings import pwd_context  # noqa: E402
from apps.types import RoleCode  # noqa: E402
from main import app  # noqa: E402

pwd_context.update(bcrypt__default_rounds=4)  # real strength would take minutes

from tests.factories import build_centre  # noqa: E402

TODAY = date(2026, 12, 16)  # a Wednesday


@pytest.fixture(scope="session")
async def database():
    connection = await asyncpg.connect(
        host=os.environ["DB_HOST"],
        port=int(os.environ["DB_PORT"]),
        user=os.environ["DB_USER"],
        password=os.environ["DB_PASSWORD"],
        database="postgres",
    )
    await connection.execute(f'DROP DATABASE IF EXISTS "{TEST_DB_NAME}" WITH (FORCE)')
    await connection.execute(f'CREATE DATABASE "{TEST_DB_NAME}"')
    await connection.close()
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], check=True)
    yield
    await engine.dispose()


@pytest.fixture(autouse=True)
def travel(monkeypatch):
    """`travel(day)` changes what the application thinks today is."""

    def to(day: date, at: time = time(12)) -> None:
        ticks = count()  # every call is a microsecond later than the one before
        start = clock.at(day, at)
        monkeypatch.setattr(
            clock, "_system_time", lambda: start + timedelta(microseconds=next(ticks))
        )

    to(TODAY)
    return to


@pytest.fixture(autouse=True)
def token_store(monkeypatch):
    monkeypatch.setattr(redis_module, "token_blocklist", fakeredis.FakeAsyncRedis())


@pytest.fixture(autouse=True)
def names(monkeypatch) -> dict[tuple[str, str], list[str]]:
    """The DNS: `names["ustoz.uz", "A"] = ["192.0.2.1"]`. The real one is never asked."""
    hosts.forget()
    zone = {("tizm.qtest.uz", "A"): ["192.0.2.1"]}

    async def ask(name: str, kind: str) -> list:
        if (name, "silent") in zone:
            raise dns.Silent
        found = zone.get((name, kind), [])
        if kind == "TXT":
            return [SimpleNamespace(strings=[text.encode()]) for text in found]
        return [SimpleNamespace(address=address) for address in found]

    monkeypatch.setattr(dns, "_ask", ask)
    yield zone
    hosts.forget()


@pytest.fixture
async def clean(database):
    tables = ", ".join(f'"{name}"' for name in SQLModel.metadata.tables)
    async with engine.begin() as connection:
        await connection.execute(text(f"TRUNCATE {tables} CASCADE"))


@pytest.fixture
async def session(clean):
    """Not bound to a centre: sees everything."""
    async with AsyncSessionLocal() as s:
        yield s


@pytest.fixture
async def own(clean):
    """The centre the requests are made from."""
    return await build_centre("own", 1)


@pytest.fixture
async def foreign(clean):
    """Another centre. Nothing in it may be visible or changeable."""
    return await build_centre("foreign", 2)


def new_client(**headers) -> httpx.AsyncClient:
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app, raise_app_exceptions=True),
        base_url="http://localhost/api/v1",
        headers=headers,
    )


@pytest.fixture
async def anonymous():
    async with new_client() as client:
        yield client


@pytest.fixture
async def log_in(anonymous):
    """Log in through the real endpoint: `client = await log_in(own, RoleCode.HR)`."""
    opened = []

    async def login(world, role: RoleCode = RoleCode.CEO) -> httpx.AsyncClient:
        form = {"username": f"{world.name}-{role.value}", "password": "password"}
        response = await anonymous.post("/auth/token", data=form)
        assert response.status_code == 200, response.text
        token = response.json()["access_token"]
        client = new_client(Authorization=f"Bearer {token}")
        opened.append(client)
        return client

    yield login
    for client in opened:
        await client.aclose()


@pytest.fixture
async def ceo(own, log_in):
    return await log_in(own)
