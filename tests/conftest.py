"""Test environment: a throwaway PostgreSQL database and an in-memory Redis.

Connection settings come from TEST_DB_* variables (see README). The database
name always ends with "_test" so a run can never touch a development database.
"""

import os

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
    ADMIN_USERNAME="platform-admin",
    ADMIN_PASSWORD="platform-admin-password",
)

import asyncpg
import fakeredis
import httpx
import pytest
from sqlalchemy import text
from sqlmodel import SQLModel

import apps.db.redis as redis_module
from apps.db.engine import AsyncSessionLocal, engine
from apps.types import UserTypes
from main import app

from tests.factories import build_centre


@pytest.fixture(scope="session", autouse=True)
async def database():
    connection = await asyncpg.connect(
        host=os.environ["DB_HOST"],
        port=int(os.environ["DB_PORT"]),
        user=os.environ["DB_USER"],
        password=os.environ["DB_PASSWORD"],
        database="postgres",
    )
    exists = await connection.fetchval(
        "SELECT 1 FROM pg_database WHERE datname = $1", TEST_DB_NAME
    )
    if not exists:
        await connection.execute(f'CREATE DATABASE "{TEST_DB_NAME}"')
    await connection.close()

    async with engine.begin() as conn:
        await conn.run_sync(SQLModel.metadata.drop_all)
        await conn.run_sync(SQLModel.metadata.create_all)
    yield
    await engine.dispose()


@pytest.fixture(autouse=True)
async def clean_state(database, monkeypatch):
    tables = ", ".join(f'"{name}"' for name in SQLModel.metadata.tables)
    async with engine.begin() as conn:
        await conn.execute(text(f"TRUNCATE {tables} CASCADE"))
    monkeypatch.setattr(redis_module, "token_blocklist", fakeredis.FakeAsyncRedis())


@pytest.fixture
async def session():
    async with AsyncSessionLocal() as s:
        yield s


@pytest.fixture
async def own(session):
    """The centre the requests are made from."""
    return await build_centre(session, "own")


@pytest.fixture
async def foreign(session):
    """Another centre. Nothing in it may be visible or changeable."""
    return await build_centre(session, "foreign")


@pytest.fixture
async def anonymous():
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://localhost") as c:
        yield c


@pytest.fixture
async def client_for(anonymous):
    """Log in through the real endpoint: `client = await client_for(user)`."""
    opened = []

    async def login(user):
        response = await anonymous.post(
            "/api/v1/auth/token",
            data={"username": user.username, "password": "password"},
        )
        assert response.status_code == 200, response.text
        client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app, raise_app_exceptions=False),
            base_url="http://localhost",
            headers={"Authorization": f"Bearer {response.json()['access_token']}"},
        )
        opened.append(client)
        return client

    yield login
    for client in opened:
        await client.aclose()


@pytest.fixture
async def ceo(own, client_for):
    return await client_for(own.users[UserTypes.CEO])
