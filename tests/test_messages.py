"""Who hears what: absences, debts, lessons that move, trial lessons, one way or another."""

import json
import uuid
from datetime import date, time, timedelta
from decimal import Decimal

import httpx
import pytest
from sqlmodel import select

from apps import clock
from apps.auth.models import Membership
from apps.lessons.models import Lesson
from apps.messaging import channels
from apps.messaging.models import Message, TelegramAccount
from apps.messaging.templates import DEFAULTS, render, unknown_fields
from apps.settings import settings
from apps.types import MessageKind, MessageStatus, RoleCode
from apps.users.models import User
from apps.worker import send_all
from tests.conftest import TODAY
from tests.test_money import Office

MOTHER = "+998907778899"  # of the student of `own`
STUDENT = "+998901112233"


@pytest.fixture
async def office(ceo, own) -> Office:
    return Office(ceo, own)


class World:
    """Telegram and Eskiz. Remembers what they were asked to send."""

    def __init__(self):
        self.telegram, self.sms, self.logins = [], [], 0
        self.answers: list[httpx.Response | Exception] = []  # instead of success

    def answer(self, request: httpx.Request) -> httpx.Response:
        if "auth/login" in request.url.path:
            self.logins += 1
            return httpx.Response(200, json={"data": {"token": f"t{self.logins}"}})
        if self.answers:
            answer = self.answers.pop(0)
            if isinstance(answer, Exception):
                raise answer
            return answer
        if request.url.host == "api.telegram.org":
            body = json.loads(request.content)
            self.telegram.append((body["chat_id"], body["text"]))
            return httpx.Response(200, json={"ok": True, "result": {}})
        form = httpx.QueryParams(request.content.decode())
        self.sms.append((form["mobile_phone"], form["message"]))
        return httpx.Response(200, json={"status": "waiting"})


@pytest.fixture
def world(monkeypatch):
    world = World()
    transport = httpx.MockTransport(world.answer)
    monkeypatch.setattr(
        channels, "_client", lambda: httpx.AsyncClient(transport=transport)
    )
    monkeypatch.setattr(settings, "TELEGRAM_BOT_TOKEN", "1:secret")
    monkeypatch.setattr(channels, "_eskiz_token", None)
    return world


@pytest.fixture
def sms_account(monkeypatch):
    monkeypatch.setattr(settings, "ESKIZ_EMAIL", "a@b.uz")
    monkeypatch.setattr(settings, "ESKIZ_PASSWORD", "secret")


@pytest.fixture
async def mother(session, own):
    """She has opened the bot."""
    session.add(
        TelegramAccount(telegram_id=77, phone_number=MOTHER, name="V", language="uz")
    )
    await session.commit()


async def messages(session, *conditions) -> list[Message]:
    session.expire_all()
    statement = select(Message).where(*conditions).order_by(Message.created_at)
    return (await session.exec(statement)).all()


# --- somebody did not come ------------------------------------------------


async def test_absence(office, session, world, mother, travel):
    lesson = await office.lesson(TODAY)
    await office.mark(lesson, "absent")
    await send_all()
    assert world.telegram == []  # the teacher may still correct it

    travel(TODAY, time(12, 11))
    await send_all()
    await send_all()
    assert world.telegram == [
        (77, "Ali Valiyev 16-dekabr, 09:00 dagi Group A darsiga kelmadi. own")
    ]
    (message,) = await messages(session)
    assert message.status is MessageStatus.SENT and message.channel == "telegram"
    assert str(message.student_id) == office.student


@pytest.mark.parametrize("status", ["present", "late", "excused"])
async def test_corrected_mark_is_not_told(
    office, session, world, mother, travel, status
):
    lesson = await office.lesson(TODAY)
    await office.mark(lesson, "absent")
    travel(TODAY, time(12, 5))
    await office.mark(lesson, status)
    travel(TODAY, time(13))
    await send_all()
    assert await messages(session) == []


async def test_late_absence_waits_for_the_morning(office, world, mother, travel):
    travel(TODAY, time(20, 55))
    await office.mark(await office.lesson(TODAY), "absent")
    travel(TODAY, time(21, 10))
    await send_all()
    travel(TODAY + timedelta(days=1), time(7, 59))
    await send_all()
    assert world.telegram == []
    travel(TODAY + timedelta(days=1), time(8, 1))
    await send_all()
    assert len(world.telegram) == 1


async def test_old_journal_is_not_told(office, session, world, mother):
    """Marks of last week, typed in today, are not news."""
    await office.mark(await office.lesson(TODAY - timedelta(days=5)), "absent")
    await send_all()
    assert await messages(session) == []


# --- lessons --------------------------------------------------------------


async def test_moved_moved_back_and_cancelled(office, session, world, mother, travel):
    """What was said last is always true."""
    day = TODAY + timedelta(days=2)  # Friday
    lesson = await office.lesson(day)

    async def after(method, path, body=None) -> list[str]:
        world.telegram.clear()
        await office.call(method, f"/lessons/{lesson}{path}", body)
        now = clock.local_time(clock.now())
        travel(TODAY, time(now.hour, now.minute + 11))
        await send_all()
        await send_all()
        return [text for _, text in world.telegram]

    moved = {"starts_at": f"{day}T15:00+05:00"}
    back = {"starts_at": f"{day}T09:00+05:00"}
    new = "Group A: dars vaqti o'zgardi. Dars 18-dekabr, {} da bo'ladi. own"
    off = "Group A: 18-dekabr, 09:00 dagi dars bo'lmaydi. own"
    assert await after("POST", "/move", moved) == [new.format("15:00")]
    assert await after("POST", "/move", back) == [new.format("09:00")]
    assert await after("POST", "/cancel", {"reason": "kasal"}) == [off]
    assert await after("POST", "/restore") == [new.format("09:00")]
    assert await after("POST", "/cancel", {"reason": "kasal"}) == [off]
    # The student has an own phone, but is not in Telegram.
    unreachable = Message.status == MessageStatus.UNREACHABLE
    assert {m.phone_number for m in await messages(session, unreachable)} == {STUDENT}


async def test_other_changes_of_a_lesson_are_silent(
    office, own, session, world, travel
):
    lesson = await office.lesson(TODAY + timedelta(days=2))
    body = {"substitute_teacher_id": own.ids["staff_id"]}
    await office.call("PATCH", f"/lessons/{lesson}", body)
    travel(TODAY, time(13))
    await send_all()
    assert await messages(session) == []


async def test_night_change_of_the_first_lesson_is_urgent(
    office, world, mother, travel
):
    travel(TODAY, time(22))
    tomorrow = TODAY + timedelta(days=1)
    lesson = await office.lesson(TODAY + timedelta(days=2))
    body = {"starts_at": f"{tomorrow}T08:00+05:00"}
    await office.call("POST", f"/lessons/{lesson}/move", body)
    travel(TODAY, time(22, 11))
    await send_all()
    assert len(world.telegram) == 1

    # This one leaves enough time in the morning.
    body = {"starts_at": f"{tomorrow}T10:30+05:00"}
    await office.call("POST", f"/lessons/{lesson}/move", body)
    travel(TODAY, time(22, 30))
    await send_all()
    assert len(world.telegram) == 1
    travel(tomorrow, time(8))
    await send_all()
    assert len(world.telegram) == 2


async def test_holidays_are_not_told_lesson_by_lesson(office, session, world, travel):
    body = {"name": "Bayram", "starts_on": "2026-12-18", "ends_on": "2026-12-21"}
    await office.call("POST", "/holidays", body)
    travel(TODAY, time(13))
    await send_all()
    assert await messages(session) == []


async def test_siblings_have_one_mother(office, own, world, mother, travel):
    sister = {
        "first_name": "Lola",
        "last_name": "Valiyeva",
        "branch_id": own.ids["branch_id"],
        "guardians": [
            {"full_name": "Vali", "phone_number": MOTHER, "is_primary": True}
        ],
    }
    sister = (await office.call("POST", "/students", sister))["id"]
    body = {"student_id": sister, "group_id": office.group}
    await office.call("POST", "/enrollments", body)
    lesson = await office.lesson(TODAY + timedelta(days=2))
    await office.call("POST", f"/lessons/{lesson}/cancel", {"reason": "kasal"})
    travel(TODAY, time(13))
    await send_all()
    assert len(world.telegram) == 1


async def test_trial_reminder_follows_the_lesson(office, own, session, world, travel):
    lead = own.ids["lead_id"]
    await office.call("PATCH", f"/leads/{lead}", {"phone_number": "+998935554433"})
    lesson = await office.lesson(TODAY + timedelta(days=2))
    await office.call("PUT", f"/leads/{lead}/trial", {"lesson_id": lesson})
    await send_all()
    assert await messages(session, Message.kind == MessageKind.TRIAL) == []

    body = {"starts_at": f"{TODAY + timedelta(days=1)}T11:00+05:00"}
    await office.call("POST", f"/lessons/{lesson}/move", body)
    await send_all()
    (message,) = await messages(session, Message.kind == MessageKind.TRIAL)
    assert message.text.startswith("Sizni sinov darsiga kutamiz: 17-dekabr, 11:00")
    assert str(message.lead_id) == lead

    await office.call("POST", f"/lessons/{lesson}/cancel", {"reason": "kasal"})
    travel(TODAY, time(13))
    await send_all()
    (message,) = await messages(
        session,
        Message.kind == MessageKind.LESSON_CANCELLED,
        Message.lead_id.is_not(None),
    )
    assert message.phone_number == "+998935554433"


# --- debts ----------------------------------------------------------------


async def test_debt_once_a_month(office, session, world, mother, travel):
    await office.teach([date(2026, 12, 2), date(2026, 12, 4)])
    await send_all()
    assert world.telegram == []  # the day to pay is the 5th, it has passed

    travel(date(2027, 1, 5), time(9, 59))
    await send_all()
    assert world.telegram == []
    for day, hour in ((5, 10), (5, 18), (6, 11)):
        travel(date(2027, 1, day), time(hour))
        await send_all()
    (told,) = world.telegram
    debt = -await office.balance()
    amount = f"{debt:,.0f}".replace(",", " ")
    assert f"Ali Valiyevning o'qish uchun {amount} so'm qarzi bor" in told[1]
    travel(date(2027, 2, 5), time(10))
    await send_all()
    assert len(world.telegram) == 2


async def test_nobody_is_reminded_after_paying(office, session, world, mother, travel):
    await office.teach([date(2026, 12, 2)])
    await office.pay(600_000, "click")
    travel(date(2027, 1, 5), time(10))
    await send_all()
    assert await messages(session, Message.kind == MessageKind.DEBT) == []


# --- the way to a person --------------------------------------------------


@pytest.fixture
async def absent(office, travel):
    """There is something to say to the mother."""
    await office.mark(await office.lesson(TODAY), "absent")
    travel(TODAY, time(12, 11))


async def allow_sms(office) -> None:
    rule = {"kind": "absence", "is_enabled": True, "use_sms": True, "text": None}
    await office.call("PUT", "/message-rules", {"rules": [rule]})


async def test_sms_only_if_allowed(office, session, world, sms_account, absent):
    await send_all()
    assert world.sms == []
    (message,) = await messages(session)
    assert message.status is MessageStatus.UNREACHABLE


async def test_sms_for_those_without_telegram(
    office, session, world, sms_account, absent
):
    await allow_sms(office)
    await send_all()
    (sent,) = world.sms
    assert sent[0] == "998907778899" and "kelmadi" in sent[1]
    (message,) = await messages(session)
    assert message.channel == "sms"


async def test_blocked_bot(office, session, world, mother, sms_account, absent):
    """She has stopped the bot: the next way, and no more attempts in Telegram."""
    await allow_sms(office)
    no = {"ok": False, "error_code": 403, "description": "bot was blocked by the user"}
    world.answers = [httpx.Response(403, json=no)]
    await send_all()
    assert len(world.sms) == 1
    account = (await session.exec(select(TelegramAccount))).one()
    await session.refresh(account)
    assert account.blocked_at is not None


async def test_expired_sms_login(office, world, sms_account, absent, monkeypatch):
    monkeypatch.setattr(channels, "_eskiz_token", "old")
    await allow_sms(office)
    world.answers = [httpx.Response(401, json={"message": "Expired"})]
    await send_all()
    assert (world.logins, len(world.sms)) == (1, 1)


async def test_trouble_on_the_way(office, session, world, mother, absent, travel):
    wait = {"error_code": 429, "parameters": {"retry_after": 30}, "description": "Slow"}
    world.answers = [httpx.ConnectError("no network"), httpx.Response(429, json=wait)]
    await send_all()
    (message,) = await messages(session)
    assert (message.status, message.error) == (MessageStatus.PENDING, "ConnectError")
    await send_all()
    assert len(world.answers) == 1  # not at once

    travel(TODAY, time(12, 14))
    await send_all()
    travel(TODAY, time(12, 15))
    await send_all()
    assert len(world.telegram) == 1
    (message,) = await messages(session)
    assert message.status is MessageStatus.SENT and message.error is None


async def test_gives_up(office, session, world, mother, absent, travel):
    world.answers = [httpx.Response(502)] * 9
    for hour in range(13, 20):
        travel(TODAY, time(hour))
        await send_all()
    (message,) = await messages(session)
    assert (message.status, message.attempts) == (MessageStatus.FAILED, 5)


async def test_too_late(office, session, world, mother, absent, travel):
    world.answers = [httpx.Response(502)]
    await send_all()
    travel(TODAY + timedelta(days=2))
    await send_all()
    (message,) = await messages(session)
    assert message.status is MessageStatus.EXPIRED and world.telegram == []


async def test_nothing_is_collected_without_a_channel(office, session, absent):
    await send_all()
    assert await messages(session) == []


# --- rules and the log ----------------------------------------------------


async def test_centre_changes_text_and_turns_off(
    office, session, world, mother, absent
):
    rules = (await office.call("GET", "/message-rules"))["rules"]
    assert {rule["kind"] for rule in rules} == {kind.value for kind in MessageKind}
    assert all(rule["is_enabled"] and not rule["use_sms"] for rule in rules)

    text = "Где {student}? {centre}"
    rule = {"kind": "absence", "is_enabled": True, "use_sms": False, "text": text}
    off = {"kind": "debt", "is_enabled": False, "use_sms": False, "text": None}
    await office.call("PUT", "/message-rules", {"rules": [rule, off]})
    rules = (await office.call("GET", "/message-rules"))["rules"]
    changed = {rule["kind"]: rule for rule in rules}
    assert changed["absence"]["text"] == text
    assert not changed["debt"]["is_enabled"]
    await send_all()
    assert world.telegram == [(77, "Где Ali Valiyev? own")]


async def test_unknown_words_in_a_text(office):
    rule = {"kind": "debt", "is_enabled": True, "use_sms": False}
    body = {"rules": [{**rule, "text": "{student} {grade} {}"}]}
    error = await office.call("PUT", "/message-rules", body, expected=400)
    assert error["code"] == "message_unknown_words"
    assert error["details"]["words"] == "{}, {grade}"


def test_texts_cannot_reach_into_objects():
    assert render("{student.__class__} {a}", {"a": "1"}) == "{student.__class__} 1"
    for kind, template in DEFAULTS.items():
        assert unknown_fields(kind, template.text) == []


async def test_log(office, own, world, mother, absent, log_in, ceo):
    await send_all()
    page = await office.call("GET", f"/messages?student_id={office.student}")
    (row,) = page["items"]
    assert row["status"] == "sent" and row["student"]["name"] == "Ali Valiyev"
    assert (await office.call("GET", "/messages?status=failed"))["total"] == 0

    # Somebody from the other branch does not see it.
    admin_id = own.staff["admin"]
    await ceo.patch(f"/staff/{admin_id}", json={"branch_ids": [own.other_branch]})
    admin = await log_in(own, RoleCode.ADMIN)
    assert (await admin.get("/messages")).json()["total"] == 0


async def test_centres_do_not_mix(office, own, foreign, session, world, mother, absent):
    """The other centre has a student with the same numbers."""
    await send_all()
    (message,) = await messages(session)
    assert str(message.centre_id) == own.centre_id
    lessons = (await session.exec(select(Lesson))).all()
    assert len({lesson.centre_id for lesson in lessons}) == 2


# --- the day is over ------------------------------------------------------


@pytest.fixture
async def director(session, own):
    """They have opened the bot."""
    member = await session.get(Membership, uuid.UUID(own.staff[RoleCode.CEO]))
    user = await session.get(User, member.user_id)
    session.add(
        TelegramAccount(
            telegram_id=1, phone_number=user.phone_number, name="D", language="uz"
        )
    )
    await session.commit()


async def test_evening_report(office, own, session, world, director, travel):
    lesson = await office.lesson(TODAY)
    await office.mark(lesson)
    await office.pay(250_000)
    lead = {
        "name": "Nodira",
        "phone_number": "+998935550000",
        "source": "instagram",
        "branch_id": own.ids["branch_id"],
    }
    await office.call("POST", "/leads", lead)

    for at in (time(20, 29), time(20, 30), time(20, 31), time(21, 15), time(21, 31)):
        travel(TODAY, at)
        await send_all()
    reports = [text for who, text in world.telegram if who == 1]
    (report,) = reports  # once, at half past eight
    (message,) = await messages(session, Message.kind == MessageKind.DAILY_REPORT)
    assert message.status == MessageStatus.SENT
    lines = report.splitlines()
    assert lines[0] == f"own, {TODAY.day}-dekabr"
    assert "Davomat: 1 kishidan 1 tasi keldi" in lines
    assert not any("ketdi" in line for line in lines)  # what is zero is not said

    # The same numbers as on the first page.
    page = await office.call("GET", "/dashboard")
    lessons, money = page["lessons"], page["money"]
    assert Decimal(money["received_today"]) >= 250_000
    received, debt = (
        f"{Decimal(money[name]):,.0f}".replace(",", " ")
        for name in ("received_today", "debt")
    )
    assert f"O'tilgan darslar: {lessons['held_today']} ta" in lines
    assert f"Davomati belgilanmagan: {lessons['unmarked']} ta dars" in lines
    assert f"Bugungi tushum: {received} so'm" in lines
    if money["debtors"]:
        assert f"Qarzdorlar: {money['debtors']} kishi, {debt} so'm" in lines


async def test_no_report_about_an_empty_day(office, world, director, travel):
    sunday = date(2027, 1, 3)
    travel(sunday, time(20, 30))
    await send_all()
    assert world.telegram == []


async def test_report_can_be_turned_off(office, world, director, travel):
    await office.pay(250_000)
    rule = {"kind": "daily_report", "is_enabled": False, "use_sms": True}
    rules = (await office.call("PUT", "/message-rules", {"rules": [rule]}))["rules"]
    (saved,) = [row for row in rules if row["kind"] == "daily_report"]
    assert not saved["use_sms"]  # it is too long for an SMS
    travel(TODAY, time(20, 30))
    await send_all()
    assert world.telegram == []


async def test_only_those_who_manage_the_centre_read_old_reports(
    office, own, world, director, travel, log_in
):
    await office.pay(250_000)
    travel(TODAY, time(20, 30))
    await send_all()
    path = "/messages?kind=daily_report"
    assert (await office.call("GET", path))["total"] == 1
    admin = Office(await log_in(own, RoleCode.ADMIN), own)
    assert (await admin.call("GET", path))["total"] == 0
