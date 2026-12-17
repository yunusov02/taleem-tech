"""Colleagues write to each other: nobody else reads it."""

import asyncio
from datetime import time, timedelta

import pytest
from sqlmodel import func, select

from apps.audit.models import AuditLog
from apps.auth.models import Membership, MembershipBranch
from apps.chat import service
from apps.chat.models import ChatMessage, ChatPicture
from apps.messaging.models import Message
from apps.types import MessageKind, RoleCode
from apps.worker import send_all
from tests.conftest import TODAY
from tests.test_logo import PNG
from tests.test_messages import messages, world  # noqa: F401


@pytest.fixture
async def teacher(own, log_in):
    return await log_in(own, RoleCode.TEACHER)


@pytest.fixture
async def hr(own, log_in):
    return await log_in(own, RoleCode.HR)


async def start(client, *people, name=None) -> dict:
    made = await client.post("/chats", json={"people": people, "name": name})
    assert made.status_code == 201, made.text
    return made.json()


async def say(client, chat: dict, text: str) -> dict:
    sent = await client.post(f"/chats/{chat['id']}/messages", json={"text": text})
    assert sent.status_code == 201, sent.text
    return sent.json()


async def texts(client, chat: dict) -> list[str]:
    page = (await client.get(f"/chats/{chat['id']}")).json()
    return [message["text"] for message in page["messages"]]


async def row(client, chat: dict) -> dict | None:
    rows = (await client.get("/chats")).json()
    return next((row for row in rows if row["id"] == chat["id"]), None)


async def unread(client) -> int:
    return (await client.get("/chats/unread")).json()["chats"]


async def read(client, chat: dict, number: int):
    body = {"read_number": number}
    return await client.patch(f"/chats/{chat['id']}/own", json=body)


# --- two people -----------------------------------------------------------


async def test_two_people(own, hr, teacher):
    chat = await start(hr, own.staff[RoleCode.TEACHER])
    assert (chat["name"], chat["is_group"], chat["messages"]) == (
        "Teacher Own",
        False,
        [],
    )
    # An empty one is shown to nobody yet.
    assert await row(hr, chat) is None and await row(teacher, chat) is None

    first = await say(hr, chat, "  Ertaga soat 9 da yig'ilish  ")
    assert (first["number"], first["text"]) == (1, "Ertaga soat 9 da yig'ilish")
    seen = await row(teacher, chat)
    assert (seen["name"], seen["unread"]) == ("Hr Own", 1)
    assert (seen["last"]["author"], seen["last"]["is_own"]) == ("Hr Own", False)
    assert (await row(hr, chat))["unread"] == 0  # one's own message is not news
    assert (await unread(teacher), await unread(hr)) == (1, 0)

    assert (await read(teacher, chat, 1)).status_code == 204
    assert await unread(teacher) == 0
    page = (await hr.get(f"/chats/{chat['id']}")).json()
    seen_by = {person["name"]: person["read_number"] for person in page["people"]}
    assert seen_by == {"Hr Own": 1, "Teacher Own": 1}

    # The other one finds the same chat.
    same = await start(teacher, own.staff[RoleCode.HR])
    assert (same["id"], same["name"]) == (chat["id"], "Hr Own")


async def test_two_people_who_start_at_once_have_one_chat(own, hr, teacher, session):
    made = await asyncio.gather(
        *(start(hr, own.staff[RoleCode.TEACHER]) for _ in range(3)),
        *(start(teacher, own.staff[RoleCode.HR]) for _ in range(3)),
    )
    assert len({chat["id"] for chat in made}) == 1


async def test_nobody_else_reads_it(own, ceo, hr, teacher, foreign, log_in, session):
    """Not the director either, and not the log of changes."""
    chat = await start(hr, own.staff[RoleCode.TEACHER])
    message = await say(hr, chat, "Maxfiy gap")
    assert await row(ceo, chat) is None
    path = f"/chats/{chat['id']}"
    for client in (ceo, await log_in(foreign, RoleCode.HR)):
        for answer in (
            await client.get(path),
            await client.get(f"{path}/messages?before=9"),
            await client.post(f"{path}/messages", json={"text": "Men ham"}),
            await client.patch(f"{path}/own", json={"read_number": 1}),
            await client.delete(f"{path}/messages/{message['id']}"),
        ):
            assert answer.status_code == 404
    log = await session.exec(select(AuditLog).where(AuditLog.entity.startswith("chat")))
    assert log.all() == []
    assert "Maxfiy" not in (await ceo.get("/audit?limit=100")).text


async def test_whom_one_may_write_to(own, hr, foreign, session):
    people = (await hr.get("/chats/people")).json()
    assert {"name": "Teacher Own", "roles": ["O'qituvchi"]}.items() <= next(
        person for person in people if person["id"] == own.staff[RoleCode.TEACHER]
    ).items()
    assert own.staff[RoleCode.HR] not in [person["id"] for person in people]

    async def refused(*ids, name=None) -> str:
        answer = await hr.post("/chats", json={"people": ids, "name": name})
        return answer.json()["code"]

    assert await refused(foreign.staff[RoleCode.TEACHER]) == "not_found"
    assert await refused(own.staff[RoleCode.HR]) == "chat_needs_people"
    assert await refused(*list(own.staff.values())[:2]) == "chat_needs_name"

    # Whoever works in one branch writes to those of the same branch.
    me = await session.get_one(Membership, own.staff[RoleCode.HR])
    other = await session.get_one(Membership, own.staff[RoleCode.MARKETING])
    for person, branch in ((me, own.ids["branch_id"]), (other, own.other_branch)):
        person.all_branches = False
        session.add(
            MembershipBranch(
                membership_id=person.id, branch_id=branch, centre_id=own.centre_id
            )
        )
    await session.commit()
    assert await refused(own.staff[RoleCode.MARKETING]) == "not_found"
    await start(hr, own.staff[RoleCode.TEACHER])


async def test_somebody_who_has_left_the_centre(own, ceo, hr):
    teacher_id = own.staff[RoleCode.TEACHER]
    chat = await start(hr, teacher_id)
    await say(hr, chat, "Salom")
    gone = await ceo.patch(f"/staff/{teacher_id}", json={"is_active": False})
    assert gone.status_code == 200, gone.text
    page = (await hr.get(f"/chats/{chat['id']}")).json()
    assert (page["can_write"], len(page["messages"])) == (False, 1)
    answer = await hr.post(f"/chats/{chat['id']}/messages", json={"text": "Hey"})
    assert answer.json()["code"] == "chat_closed"
    assert (await row(hr, chat))["name"] == "Teacher Own"


# --- groups ---------------------------------------------------------------


async def test_a_group(own, ceo, hr, teacher, log_in):
    admin_id, hr_id = own.staff[RoleCode.ADMIN], own.staff[RoleCode.HR]
    chat = await start(ceo, own.staff[RoleCode.TEACHER], hr_id, name="Ustozlar")
    assert (chat["is_group"], chat["is_admin"], len(chat["people"])) == (True, True, 3)
    await say(ceo, chat, "Birinchi")
    await say(teacher, chat, "Ikkinchi")
    assert (await row(hr, chat))["unread"] == 2

    path = f"/chats/{chat['id']}"
    # Only who manages the group changes it.
    assert (await hr.patch(path, json={"name": "Boshqa"})).status_code == 403
    body = {"people": [admin_id]}
    assert (await hr.post(f"{path}/people", json=body)).status_code == 403
    assert (await hr.delete(f"{path}/people/{admin_id}")).status_code == 403
    assert (await ceo.patch(path, json={"name": "Ustozlar 2027"})).status_code == 204
    assert (await ceo.post(f"{path}/people", json=body)).status_code == 204
    assert (await ceo.post(f"{path}/people", json=body)).status_code == 204  # again

    # A newcomer does not see what was said before.
    newcomer = await log_in(own, RoleCode.ADMIN)
    seen = await row(newcomer, chat)
    assert (seen["name"], seen["unread"], seen["last"]) == ("Ustozlar 2027", 0, None)
    assert await texts(newcomer, chat) == []
    earlier = (await newcomer.get(f"{path}/messages?before=3")).json()
    assert earlier == {"messages": [], "has_earlier": False}
    await say(hr, chat, "Xush kelibsiz")
    assert await texts(newcomer, chat) == ["Xush kelibsiz"]
    assert not (await newcomer.get(path)).json()["has_earlier"]

    # Whoever has been removed reads nothing more, also not what they have seen.
    assert (await ceo.delete(f"{path}/people/{hr_id}")).status_code == 204
    assert (await hr.get(path)).status_code == 404 and await row(hr, chat) is None
    people = (await ceo.get(path)).json()["people"]
    assert [p["is_here"] for p in people if p["name"] == "Hr Own"] == [False]


async def test_a_group_is_never_without_a_head(own, ceo, hr, teacher):
    chat = await start(
        ceo, own.staff[RoleCode.TEACHER], own.staff[RoleCode.HR], name="Guruh"
    )
    path = f"/chats/{chat['id']}"
    own_id = (await ceo.get("/auth/me")).json()["membership_id"]
    assert (await ceo.delete(f"{path}/people/{own_id}")).status_code == 204
    heads = [(await c.get(path)).json()["is_admin"] for c in (hr, teacher)]
    assert sorted(heads) == [False, True]


async def test_two_people_are_not_a_group(own, hr):
    chat = await start(hr, own.staff[RoleCode.TEACHER])
    path = f"/chats/{chat['id']}"
    me = own.staff[RoleCode.HR]
    body = {"people": [own.staff[RoleCode.ADMIN]]}
    for answer in (
        await hr.patch(path, json={"name": "Guruh"}),
        await hr.post(f"{path}/people", json=body),
        await hr.delete(f"{path}/people/{me}"),
    ):
        assert answer.json()["code"] == "chat_of_two"


async def test_a_group_has_a_limit(own, ceo, monkeypatch):
    monkeypatch.setattr(service, "MOST_PEOPLE", 3)
    chat = await start(
        ceo, own.staff[RoleCode.TEACHER], own.staff[RoleCode.HR], name="Guruh"
    )
    body = {"people": [own.staff[RoleCode.ADMIN]]}
    answer = await ceo.post(f"/chats/{chat['id']}/people", json=body)
    assert (answer.status_code, answer.json()["code"]) == (409, "chat_is_full")


# --- messages -------------------------------------------------------------


async def test_everybody_writes_at_once(own, hr, teacher, session):
    """No number is given twice, and none is missing."""
    chat = await start(hr, own.staff[RoleCode.TEACHER])
    await asyncio.gather(
        *(say(client, chat, str(i)) for i in range(5) for client in (hr, teacher))
    )
    numbers = await session.exec(
        select(ChatMessage.number).where(ChatMessage.chat_id == chat["id"])
    )
    assert sorted(numbers.all()) == list(range(1, 11))


async def test_long_conversations_are_read_in_parts(own, hr, monkeypatch):
    monkeypatch.setattr(service, "AT_ONCE", 3)
    chat = await start(hr, own.staff[RoleCode.TEACHER])
    for number in range(1, 8):
        await say(hr, chat, str(number))
    path = f"/chats/{chat['id']}"
    page = (await hr.get(path)).json()
    assert [m["text"] for m in page["messages"]] == ["5", "6", "7"]
    assert page["has_earlier"]
    part = (await hr.get(f"{path}/messages?before=5")).json()
    assert [m["text"] for m in part["messages"]] == ["2", "3", "4"]
    part = (await hr.get(f"{path}/messages?before=2")).json()
    assert ([m["text"] for m in part["messages"]], part["has_earlier"]) == (
        ["1"],
        False,
    )


async def test_changing_a_message(own, hr, teacher, travel, session):
    chat = await start(hr, own.staff[RoleCode.TEACHER])
    message = await say(hr, chat, "Soat 9 da")
    path = f"/chats/{chat['id']}/messages/{message['id']}"
    for answer in (
        await teacher.patch(path, json={"text": "Soat 7 da"}),
        await teacher.delete(path),
    ):
        assert answer.status_code == 404  # somebody else's
    edited = (await hr.patch(path, json={"text": "Soat 10 da"})).json()
    assert edited["text"] == "Soat 10 da" and edited["edited_at"]

    travel(TODAY, time(13, 1))
    late = await hr.patch(path, json={"text": "Men bunday demaganman"})
    assert late.json()["code"] == "message_too_old"
    # It can be taken back at any time, but everybody sees that it was there.
    assert (await hr.delete(path)).status_code == 204
    [seen] = (await teacher.get(f"/chats/{chat['id']}")).json()["messages"]
    assert (seen["text"], seen["is_erased"]) == ("", True)
    assert (await row(teacher, chat))["last"]["is_erased"]
    assert (await hr.patch(path, json={"text": "Qaytdi"})).status_code == 404
    kept = select(ChatMessage.text).where(ChatMessage.id == message["id"])
    assert await session.scalar(kept) == ""


async def test_reading_never_goes_back(own, hr, teacher):
    chat = await start(hr, own.staff[RoleCode.TEACHER])
    for text in "abc":
        await say(hr, chat, text)
    for number in (2, 1, 99):
        await read(teacher, chat, number)
        if number != 99:
            assert (await row(teacher, chat))["unread"] == 1
    assert (await row(teacher, chat))["unread"] == 0
    await say(hr, chat, "d")  # 99 was not taken literally
    assert (await row(teacher, chat))["unread"] == 1


async def test_pictures(own, ceo, hr, teacher, session):
    chat = await start(hr, own.staff[RoleCode.TEACHER])
    path = f"/chats/{chat['id']}/pictures"
    sent = await hr.post(path, files={"file": ("a.png", PNG)}, data={"text": " Doska "})
    assert sent.status_code == 201, sent.text
    url = sent.json()["picture_url"].removeprefix("/api/v1")
    assert sent.json()["text"] == "Doska"
    shown = await teacher.get(url)
    assert (shown.content, shown.headers["content-type"]) == (PNG, "image/png")
    assert shown.headers["cache-control"] == "private, no-store"
    assert (await ceo.get(url)).status_code == 404
    assert (await row(teacher, chat))["last"]["has_picture"]

    bad = await hr.post(path, files={"file": ("a.png", b"<svg/>")})
    assert bad.json()["code"] == "not_a_picture"
    await hr.delete(f"/chats/{chat['id']}/messages/{sent.json()['id']}")
    assert (await teacher.get(url)).status_code == 404
    kept = select(func.count()).where(ChatPicture.chat_id == chat["id"])
    assert await session.scalar(kept) == 0


async def test_nobody_floods_a_chat(own, hr, monkeypatch):
    monkeypatch.setattr(service, "PER_MINUTE", 2)
    chat = await start(hr, own.staff[RoleCode.TEACHER])
    await say(hr, chat, "1")
    await say(hr, chat, "2")
    answer = await hr.post(f"/chats/{chat['id']}/messages", json={"text": "3"})
    assert answer.status_code == 429


# --- notifications --------------------------------------------------------


async def told(session) -> list[Message]:
    return await messages(session, Message.kind == MessageKind.CHAT)


async def test_unread_messages_are_told_about_once(
    own,
    ceo,
    hr,
    teacher,
    session,
    world,  # noqa: F811
    travel,
):
    """Without what is in them: the list of notifications is read by others."""
    chat = await start(hr, own.staff[RoleCode.TEACHER])
    await say(hr, chat, "Maxfiy gap")
    await send_all()
    assert await told(session) == []  # perhaps they are reading it right now

    travel(TODAY, time(12, 2))
    await say(hr, chat, "Yana bir gap")
    await send_all()
    await send_all()
    [first] = await told(session)
    assert "Hr Own" in first.text and "gap" not in first.text
    travel(TODAY, time(12, 10))
    await send_all()
    assert len(await told(session)) == 1  # they know that something is waiting

    await read(teacher, chat, 2)
    await say(hr, chat, "Keyingi kun")
    travel(TODAY, time(12, 20))
    await send_all()
    assert len(await told(session)) == 2

    # It is nobody else's business who writes to whom.
    assert "Hr Own" not in (await ceo.get("/messages?limit=100")).text


async def test_who_is_not_told(
    own,
    hr,
    teacher,
    session,
    world,  # noqa: F811
    travel,
):
    chat = await start(hr, own.staff[RoleCode.TEACHER])
    muted = await teacher.patch(f"/chats/{chat['id']}/own", json={"is_muted": True})
    assert muted.status_code == 204
    message = await say(hr, chat, "Salom")
    assert (await unread(teacher), (await row(teacher, chat))["unread"]) == (0, 1)
    travel(TODAY, time(12, 5))
    await send_all()
    assert await told(session) == []

    # A message that was taken back is no news either.
    await teacher.patch(f"/chats/{chat['id']}/own", json={"is_muted": False})
    await hr.delete(f"/chats/{chat['id']}/messages/{message['id']}")
    await send_all()
    assert await told(session) == []

    # Nor is anybody woken up: the morning is soon enough.
    travel(TODAY, time(22))
    await say(hr, chat, "Ertaga kech qolmang")
    travel(TODAY, time(22, 5))
    await send_all()
    assert await told(session) == []
    travel(TODAY + timedelta(days=1), time(8, 1))
    await send_all()
    assert len(await told(session)) == 1


async def test_a_group_is_named_in_the_notification(
    own,
    hr,
    session,
    world,  # noqa: F811
    travel,
):
    people = [own.staff[RoleCode.TEACHER], own.staff[RoleCode.ADMIN]]
    chat = await start(hr, *people, name="Ustozlar")
    await say(hr, chat, "Salom")
    travel(TODAY, time(12, 5))
    await send_all()
    rows = await told(session)
    assert len(rows) == 2 and all("Ustozlar" in r.text for r in rows)
    assert all(str(chat["id"]) in r.key for r in rows)
