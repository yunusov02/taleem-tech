"""S8-S10: tokens, logout, cookies and browser-facing settings."""

from datetime import timedelta

import pytest

import apps.db.redis as redis_module
from apps.auth.utils import create_access_token
from apps.types import UserTypes

API = "/api/v1"


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


async def test_logout_revokes_the_token(ceo):
    assert (await ceo.get(f"{API}/auth/me")).status_code == 200
    assert (await ceo.post(f"{API}/auth/logout")).status_code == 204
    assert (await ceo.get(f"{API}/auth/me")).status_code == 401


async def test_logout_keeps_other_sessions(own, client_for):
    first = await client_for(own.users[UserTypes.CEO])
    second = await client_for(own.users[UserTypes.CEO])
    await first.post(f"{API}/auth/logout")
    assert (await second.get(f"{API}/auth/me")).status_code == 200


async def test_revocation_lasts_until_the_token_expires(ceo):
    await ceo.post(f"{API}/auth/logout")
    store = redis_module.token_blocklist
    (key,) = await store.keys()
    assert await store.ttl(key) > 7 * 60 * 60  # tokens live for 8 hours


async def test_unavailable_token_store_denies_access(ceo, monkeypatch):
    class Down:
        async def get(self, *_):
            raise redis_module.RedisError("down")

        exists = get

    monkeypatch.setattr(redis_module, "token_blocklist", Down())
    assert (await ceo.get(f"{API}/auth/me")).status_code == 503


@pytest.mark.parametrize("kind", ["tampered", "expired", "garbage"])
async def test_bad_tokens(anonymous, own, kind):
    good = create_access_token({"username": "own-ceo"}, timedelta(hours=1))
    token = {
        "tampered": good[:-4] + ("AAAA" if good[-4:] != "AAAA" else "BBBB"),
        "expired": create_access_token({"username": "own-ceo"}, timedelta(hours=-1)),
        "garbage": "not-a-token",
    }[kind]
    api = await anonymous.get(f"{API}/auth/me", headers=bearer(token))
    assert api.status_code == 401
    page = await anonymous.get("/home", headers={"Cookie": f"access_token={token}"})
    assert page.status_code == 303
    assert "/login" in page.headers["location"]


@pytest.mark.parametrize("username", ["nobody", "own-ceo"])
async def test_wrong_credentials(anonymous, own, username):
    form = {"username": username, "password": "wrong"}
    assert (await anonymous.post(f"{API}/auth/token", data=form)).status_code == 401
    assert (await anonymous.post("/login", data=form)).status_code == 200


async def test_inactive_user_cannot_log_in(anonymous, own, session):
    user = own.users[UserTypes.TEACHER]
    user.is_active = False
    session.add(user)
    await session.commit()
    form = {"username": user.username, "password": "password"}
    response = await anonymous.post(f"{API}/auth/token", data=form)
    assert response.status_code == 401


async def test_page_login_cookie_and_logout(anonymous, own):
    form = {"username": "own-ceo", "password": "password"}
    response = await anonymous.post("/login", data=form)
    assert response.status_code == 303
    cookie = response.headers["set-cookie"].lower()
    assert "httponly" in cookie and "secure" in cookie and "samesite=lax" in cookie

    token = response.cookies["access_token"]
    headers = {"Cookie": f"access_token={token}"}
    assert (await anonymous.get("/home", headers=headers)).status_code == 200
    await anonymous.get("/logout", headers=headers)
    assert (await anonymous.get("/home", headers=headers)).status_code == 303


async def test_other_sites_are_not_allowed_by_cors(anonymous):
    response = await anonymous.get("/", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in response.headers


@pytest.mark.parametrize(
    "host,status", [("tizm.qtest.uz", 200), ("evil.example", 400)]
)
async def test_allowed_hosts(anonymous, host, status):
    assert (await anonymous.get("/", headers={"Host": host})).status_code == status
