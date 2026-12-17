"""The bot learns phone numbers; the Mini App opens for those whose number is known."""

import json
from datetime import timedelta
from urllib.parse import urlencode

import pytest
from sqlmodel import select

from apps import clock
from apps.messaging.models import TelegramAccount
from apps.settings import settings
from apps.telegram.launch import sign
from apps.telegram.routes import webhook_secret
from tests.conftest import TODAY, new_client
from tests.test_money import Office

BOT = "123:secret"
MOTHER = "+998907778899"  # of the student of `own`
TEACHER = "+998901000003"


@pytest.fixture(autouse=True)
def bot(monkeypatch):
    monkeypatch.setattr(settings, "TELEGRAM_BOT_TOKEN", BOT)


@pytest.fixture
async def office(ceo, own) -> Office:
    return Office(ceo, own)


def launch(telegram_id: int = 77, bot_token: str = BOT, **changes) -> str:
    """What Telegram gives to the page that it opens."""
    fields = {
        "auth_date": str(int(clock.now().timestamp())),
        "user": json.dumps({"id": telegram_id, "first_name": "Vali"}),
        "signature": "only-for-others",
        **changes,
    }
    return urlencode({**fields, "hash": sign(fields, bot_token)})


@pytest.fixture
def tell(anonymous):
    """An event from Telegram. Returns the answer of the bot."""

    async def tell(secret=None, expected=200, **update):
        headers = {"X-Telegram-Bot-Api-Secret-Token": secret or webhook_secret()}
        response = await anonymous.post(
            "/telegram/webhook", json={"update_id": 1, **update}, headers=headers
        )
        assert response.status_code == expected, response.text
        return response.json() if response.content else None

    return tell


def message(telegram_id=77, language="uz", chat="private", **content) -> dict:
    person = {"id": telegram_id, "first_name": "Vali", "language_code": language}
    return {
        "from": person,
        "chat": {"id": telegram_id, "type": chat},
        **({"text": "/start"} if not content else content),
    }


def contact(number: str, owner=77, **kwargs) -> dict:
    return message(**kwargs, contact={"phone_number": number, "user_id": owner})


@pytest.fixture
def open_app(anonymous):
    async def open_app(init_data=None, expected=200) -> dict:
        response = await anonymous.post(
            "/telegram/session", json={"init_data": init_data or launch()}
        )
        assert response.status_code == expected, response.text
        return response.json()

    return open_app


@pytest.fixture
async def family(tell, open_app, own):
    """The mother has shared her number and opened the Mini App."""
    await tell(message=contact("998907778899"))
    tokens = await open_app()
    async with new_client(Authorization=f"Bearer {tokens['family']}") as client:
        yield client


async def accounts(session) -> list[TelegramAccount]:
    session.expire_all()
    return (await session.exec(select(TelegramAccount))).all()


# --- the bot --------------------------------------------------------------


async def test_bot_asks_for_the_number_once(tell, session):
    reply = await tell(message=message())
    assert reply["method"] == "sendMessage" and reply["chat_id"] == 77
    assert reply["reply_markup"]["keyboard"][0][0]["request_contact"]

    reply = await tell(message=contact("998907778899", language="ru"))
    button = reply["reply_markup"]["inline_keyboard"][0][0]
    assert button["web_app"]["url"] == "https://tizm.qtest.uz/tg"
    assert button["text"] == "Открыть Tizm"
    (account,) = await accounts(session)
    assert (account.phone_number, account.language) == (MOTHER, "ru")

    reply = await tell(message=message())
    assert "inline_keyboard" in reply["reply_markup"]


async def test_number_of_somebody_else(tell, session):
    """The card of another person proves nothing."""
    for owner in (78, None):
        reply = await tell(message=contact("998907778899", owner=owner))
        assert "keyboard" in reply["reply_markup"]
    assert await accounts(session) == []


async def test_number_moves_to_its_new_owner(tell, session):
    await tell(message=contact("998907778899"))
    await tell(message=contact("998907778899", telegram_id=78, owner=78))
    await tell(message=contact("998935554433", telegram_id=78, owner=78))
    (account,) = await accounts(session)
    assert (account.telegram_id, account.phone_number) == (78, "+998935554433")


async def test_blocked_and_opened_again(tell, session):
    await tell(message=contact("998907778899"))
    change = {**message(), "new_chat_member": {"status": "kicked"}}
    assert await tell(my_chat_member=change) is None
    assert (await accounts(session))[0].blocked_at is not None
    await tell(message=message())
    assert (await accounts(session))[0].blocked_at is None


async def test_bot_is_silent_in_groups(tell, session):
    assert await tell(message=contact("998907778899", chat="group")) is None
    assert await tell(edited_message=message()) is None
    assert await accounts(session) == []


async def test_only_telegram_may_speak_to_the_bot(tell, session, monkeypatch):
    await tell(secret="guess", expected=403, message=contact("998907778899"))
    secret = webhook_secret()
    monkeypatch.setattr(settings, "TELEGRAM_BOT_TOKEN", None)
    await tell(secret=secret, expected=403, message=contact("998907778899"))
    assert await accounts(session) == []


# --- opening the Mini App -------------------------------------------------


async def test_forged_and_old_launches(open_app, own, travel):
    old = launch()
    good = launch()
    for wrong in (
        "user=1",
        launch(bot_token="123:guess"),
        good.replace("77", "78"),
        good.partition("&hash=")[0],
        launch(user="[]"),
        launch(auth_date="soon"),
    ):
        assert (await open_app(wrong, 400))["code"] == "telegram_launch"
    travel(TODAY + timedelta(days=1), clock.local_time(clock.now()))
    await open_app(old, 400)


async def test_stranger_has_to_share_the_number(open_app, clean):
    nothing = {"phone_number": None, "staff": None, "family": None}
    assert await open_app() == nothing


async def test_number_that_no_centre_knows(tell, open_app, own):
    await tell(message=contact("998935554433"))
    tokens = await open_app()
    assert tokens == {"phone_number": "+998935554433", "staff": None, "family": None}


async def test_teacher_works_without_a_password(tell, open_app, own, log_in):
    await tell(message=contact(TEACHER))
    tokens = await open_app()
    async with new_client(Authorization=f"Bearer {tokens['staff']}") as client:
        me = (await client.get("/auth/me")).json()
        assert me["user"]["username"] == "own-teacher"
        marks = [{"student_id": own.ids["student_id"], "status": "present"}]
        path = f"/lessons/{own.ids['lesson_id']}/attendance"
        response = await client.put(path, json={"marks": marks})
        assert response.status_code == 200, response.text
    assert tokens["family"] is None  # no children here


async def test_former_teacher(tell, open_app, own, ceo):
    await tell(message=contact(TEACHER))
    teacher = own.ids["staff_id"]
    response = await ceo.patch(f"/staff/{teacher}", json={"is_active": False})
    assert response.status_code == 200, response.text
    assert (await open_app())["staff"] is None


# --- students and parents -------------------------------------------------


async def test_family_sees_its_children_everywhere(family, own, foreign):
    """The same numbers are written down in two centres."""
    students = (await family.get("/family/students")).json()
    assert [row["centre"]["name"] for row in students] == ["own", "foreign"]
    assert {row["id"] for row in students} == {
        own.ids["student_id"],
        foreign.ids["student_id"],
    }
    for world in (own, foreign):
        url = f"/family/students/{world.ids['student_id']}"
        assert (await family.get(url)).status_code == 200


async def test_family_sees_what_is_agreed(family, ceo, own):
    student = own.ids["student_id"]
    url = f"/family/students/{student}"
    assert (await family.get(url)).json()["instalments"] is None
    debt = {"kind": "adjustment", "amount": "-900000", "description": "Eski qarz"}
    await ceo.post(f"/students/{student}/ledger", json=debt)
    parts = [{"due_on": "2026-12-20", "amount": "300000"}]
    body = {"parts": parts, "note": "Faqat xodimlarga"}
    answer = await ceo.put(f"/students/{student}/instalments", json=body)
    assert answer.status_code == 200, answer.text
    page = (await family.get(url)).json()["instalments"]
    assert page["parts"] == [
        {"due_on": "2026-12-20", "amount": "300000.00", "paid": "0.00"}
    ]
    assert "note" not in page  # it is for the people of the centre


async def test_family_sees_nobody_else(family, own, foreign):
    for student in (own.free_student, foreign.free_student, own.ids["group_id"]):
        response = await family.get(f"/family/students/{student}")
        assert response.status_code == 404
    assert (await family.get("/family/students/abc")).status_code == 422


async def test_family_is_no_staff(family, own):
    for path in ("/students", f"/students/{own.ids['student_id']}", "/auth/me"):
        assert (await family.get(path)).status_code == 401


async def test_number_given_to_somebody_else(family, tell):
    """The old token stops working at once."""
    await tell(message=contact("998907778899", telegram_id=78, owner=78))
    assert (await family.get("/family/students")).status_code == 401


async def test_removed_parent(family, office, own):
    path = f"/students/{office.student}/guardians/{own.ids['guardian_id']}"
    await office.call("DELETE", path)
    assert (await family.get("/family/students")).json() == []
    url = f"/family/students/{office.student}"
    assert (await family.get(url)).status_code == 404


async def test_page_of_a_student(family, office, own):
    await office.teach([TODAY - timedelta(days=2), TODAY])
    await office.pay(500_000)
    mistake = await office.pay(70_000)
    path = f"/payments/{mistake['id']}/cancel"
    await office.call("POST", path, {"reason": "xato"})
    friday = await office.lesson(TODAY + timedelta(days=2))
    await office.call("POST", f"/lessons/{friday}/cancel", {"reason": "kasal"})

    body = {"room_id": own.ids["room_id"]}
    await office.call("PATCH", f"/lessons/{friday}", body)

    page = (await family.get(f"/family/students/{office.student}")).json()
    assert page["balance"] == f"{await office.balance():.2f}"

    first, second = page["lessons"][:2]
    assert (first["status"], second["status"]) == ("held", "cancelled")
    assert (first["group"], second["room"]) == ("Group A", "Room 1")
    assert first["teacher"] == "Teacher Own"
    assert "kasal" not in json.dumps(page)

    assert [mark["status"] for mark in page["marks"]] == ["present", "present"]
    kinds = [(entry["kind"], entry["period"]) for entry in page["entries"]]
    # Two lessons of one month are one line, the cancelled payment is not there.
    assert sorted(kinds) == [("charge", "2026-12-01"), ("payment", None)]
    total = sum(float(entry["amount"]) for entry in page["entries"])
    assert f"{total:.2f}" == page["balance"]


async def test_no_lessons_after_leaving(family, office, own):
    await office.lesson(TODAY)
    await office.lesson(TODAY + timedelta(days=2))
    await office.lesson(TODAY + timedelta(days=5))
    url = f"/family/students/{office.student}"
    assert len((await family.get(url)).json()["lessons"]) == 3
    path = f"/enrollments/{own.ids['enrollment_id']}/leave"
    await office.call("POST", path, {})  # today is the last day
    assert len((await family.get(url)).json()["lessons"]) == 1
