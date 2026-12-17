"""Logging in with a phone number and a one-time code from the bot."""

import re

import httpx
import pytest

from apps.db.session import AsyncSessionLocal
from apps.messaging.models import TelegramAccount
from apps.settings import settings
from apps.types import RoleCode
from main import app
from tests.conftest import TODAY
from tests.test_auth import csrf
from tests.test_messages import world  # noqa: F401  (a fixture)
from tests.test_telegram import contact, message, tell  # noqa: F401

DIRECTOR = "+998901000000"
CHAT = 900


async def open_bot(phone: str = DIRECTOR, telegram_id: int = CHAT, language="uz"):
    async with AsyncSessionLocal() as session:
        account = TelegramAccount(
            telegram_id=telegram_id, phone_number=phone, name="A", language=language
        )
        session.add(account)
        await session.commit()


def code_in(text: str) -> str:
    return re.search(r"<code>(\d{6})</code>", text)[1]


class Person:
    def __init__(self, client, world):  # noqa: F811
        self.client, self.world = client, world

    async def ask(self, phone=DIRECTOR, expected=204) -> None:
        response = await self.client.post("/auth/code", json={"phone_number": phone})
        assert response.status_code == expected, response.text

    async def code(self, phone=DIRECTOR) -> str:
        await self.ask(phone)
        return code_in(self.world.telegram[-1][1])

    async def enter(self, code: str, phone=DIRECTOR) -> int:
        body = {"phone_number": phone, "code": code}
        response = await self.client.post("/auth/session/code", json=body)
        if response.status_code == 401:
            assert response.json()["code"] == "wrong_code"
        return response.status_code


@pytest.fixture
async def person(own, world):  # noqa: F811
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="https://localhost/api/v1"
    ) as client:
        yield Person(client, world)


def another(code: str) -> str:
    return f"{(int(code) + 1) % 10**6:06}"


async def test_code_opens_a_session(person):
    await open_bot()
    code = await person.code("90 100 00 00")  # as people write it
    assert person.world.telegram[0][0] == CHAT
    assert await person.enter(code) == 204
    me = (await person.client.get("/auth/me")).json()
    assert me["user"]["phone_number"] == DIRECTOR
    assert await person.enter(code) == 401  # it worked once


async def test_code_gets_old(person, token_store):
    from apps.db import redis

    await open_bot()
    await person.code()
    [key] = await redis.token_blocklist.keys("kept:login-code:*")
    assert 0 < await redis.token_blocklist.ttl(key) <= 300
    # Nobody who looks in there learns the code.
    assert len(await redis.token_blocklist.get(key)) == 64


async def test_new_code_replaces_the_old_one(person):
    await open_bot()
    old, new = await person.code(), await person.code()
    if old != new:
        assert await person.enter(old) == 401
    assert await person.enter(new) == 204


async def test_code_belongs_to_one_number(person):
    await open_bot()
    code = await person.code()
    assert await person.enter(code, "+998901000003") == 401


async def test_guessing_spoils_the_code(person):
    await open_bot()
    code = await person.code()
    for _ in range(5):
        assert await person.enter(another(code)) == 401
    assert await person.enter(code) == 401
    assert await person.enter(await person.code()) == 204


async def test_codes_are_not_sent_without_end(person):
    await open_bot()
    for _ in range(5):
        await person.ask()
    await person.ask(expected=429)
    assert len(person.world.telegram) == 5


async def test_answer_does_not_tell_who_works_here(person):
    await person.ask("+998995555555")
    await person.ask()  # works here, but has never opened the bot
    assert person.world.telegram == []


async def test_dismissed_person_gets_no_way_in(person, ceo, own):
    await open_bot("+998901000003")
    code = await person.code("+998901000003")
    path = f"/staff/{own.staff[RoleCode.TEACHER]}"
    response = await ceo.patch(path, json={"is_active": False})
    assert response.status_code == 200, response.text
    assert await person.enter(code, "+998901000003") == 403


async def test_bot_gives_the_code_after_the_number(person, tell):  # noqa: F811
    """Asked for a code first, opened the bot afterwards."""
    await person.ask()
    answer = await tell(message=message(CHAT))
    assert "<code>" not in answer["text"]
    answer = await tell(message=contact(DIRECTOR, CHAT, telegram_id=CHAT))
    assert await person.enter(code_in(answer["text"])) == 204
    answer = await tell(message=message(CHAT))
    assert "<code>" not in answer["text"]  # only when it was asked for


async def test_bot_was_blocked(person, tell):  # noqa: F811
    await open_bot()
    refusal = {"ok": False, "error_code": 403, "description": "bot was blocked"}
    person.world.answers = [httpx.Response(403, json=refusal)]
    await person.ask()
    answer = await tell(message=message(CHAT))
    assert await person.enter(code_in(answer["text"])) == 204


async def test_stranger_gets_no_code_from_the_bot(person, tell):  # noqa: F811
    """The number has to be the person's own, proven by Telegram."""
    await person.ask()
    answer = await tell(message=contact(DIRECTOR, CHAT, telegram_id=66))
    assert "<code>" not in answer["text"]
    answer = await tell(message=contact("+998995555555", 66, telegram_id=66))
    assert "<code>" not in answer["text"]


async def test_telegram_is_down(person):
    await open_bot()
    person.world.answers = [httpx.ConnectError("no network")]
    await person.ask()  # they press the button again
    assert await person.enter(await person.code()) == 204


async def test_russian_text(person):
    await open_bot(language="ru")
    await person.ask()
    assert person.world.telegram[0][1].startswith("Код для входа")


async def test_without_a_bot(person, monkeypatch):
    monkeypatch.setattr(settings, "TELEGRAM_BOT_NAME", "tizm_bot")
    ways = await person.client.get("/auth/ways")
    assert ways.json() == {"telegram_bot": "tizm_bot"}
    monkeypatch.setattr(settings, "TELEGRAM_BOT_TOKEN", None)
    ways = await person.client.get("/auth/ways")
    assert ways.json() == {"telegram_bot": None}
    await person.ask(expected=409)


# --- the permanent password -----------------------------------------------


async def test_forgotten_password_is_replaced(person, travel, anonymous):
    await open_bot()
    assert await person.enter(await person.code()) == 204
    me = (await person.client.get("/auth/me")).json()
    assert me["can_set_password"] and me["has_password"]
    body = {"new": "my own password"}
    headers = await csrf(person.client)
    response = await person.client.put("/auth/password", json=body, headers=headers)
    assert response.status_code == 204, response.text
    login = {"login": DIRECTOR, "password": "my own password"}
    assert (await anonymous.post("/auth/session", json=login)).status_code == 204
    # Once is enough: the next change needs the new password.
    headers = await csrf(person.client)
    response = await person.client.put("/auth/password", json=body, headers=headers)
    assert response.json()["code"] == "wrong_current_password"


async def test_session_that_was_left_open_does_not_give_the_account_away(
    person, travel
):
    from datetime import time

    await open_bot()
    assert await person.enter(await person.code()) == 204
    travel(TODAY, time(12, 16))
    assert not (await person.client.get("/auth/me")).json()["can_set_password"]
    body = {"new": "my own password"}
    headers = await csrf(person.client)
    response = await person.client.put("/auth/password", json=body, headers=headers)
    assert response.json()["code"] == "wrong_current_password"


async def test_new_colleague_needs_no_password(person, ceo, own):
    body = {
        "first_name": "Yangi",
        "last_name": "Ustoz",
        "phone_number": "+998935554433",
        "role_ids": [own.roles[RoleCode.TEACHER]],
    }
    response = await ceo.post("/staff", json=body)
    assert response.status_code == 201, response.text
    login = {"login": body["phone_number"], "password": ""}
    assert (await person.client.post("/auth/session", json=login)).status_code == 401
    await open_bot(body["phone_number"])
    code = await person.code(body["phone_number"])
    assert await person.enter(code, body["phone_number"]) == 204
    me = (await person.client.get("/auth/me")).json()
    assert me["can_set_password"] and not me["has_password"]
