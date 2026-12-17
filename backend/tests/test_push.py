"""Notifications in the browser: what is told to staff, and how it gets there."""

import json
import uuid
from datetime import time, timedelta

import httpx
import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from sqlmodel import select

from apps import clock
from apps.auth.models import Membership
from apps.db.session import AsyncSessionLocal, Scope, enter_centre
from apps.marketing.campaigns import receive
from apps.messaging import channels, webpush
from apps.messaging.models import Message, PushDevice, TelegramAccount
from apps.messaging.webpush import CURVE, decode, encode, encrypt, is_push_service
from apps.settings import settings
from apps.types import MessageChannel, MessageKind, MessageStatus, RoleCode
from apps.users.models import User
from apps.worker import send_all
from tests.conftest import TODAY
from tests.test_messages import World, messages
from tests.test_money import Office

GOOGLE = "https://fcm.googleapis.com/fcm/send/"


class Browser:
    """Keeps its private key, so it can read what was sent to it."""

    def __init__(self, name: str):
        self.endpoint = GOOGLE + name
        self.key = ec.generate_private_key(CURVE)
        self.public, self.secret = webpush._point(self.key), b"s" * 16

    def registration(self, **changes) -> dict[str, str]:
        keys = {"p256dh": encode(self.public), "auth": encode(self.secret)}
        return {"endpoint": self.endpoint, **keys, **changes}

    def read(self, body: bytes) -> dict[str, str]:
        salt, size = body[:16], body[20]
        theirs, sealed = body[21 : 21 + size], body[21 + size :]
        shared = self.key.exchange(
            ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(CURVE, theirs)
        )
        secret = webpush._derive(
            shared, self.secret, b"WebPush: info\0" + self.public + theirs, 32
        )
        key = webpush._derive(secret, salt, b"Content-Encoding: aes128gcm\0", 16)
        nonce = webpush._derive(secret, salt, b"Content-Encoding: nonce\0", 12)
        text = AESGCM(key).decrypt(nonce, sealed, None)
        assert text.endswith(b"\x02")
        return json.loads(text[:-1])


class PushWorld(World):
    def __init__(self):
        super().__init__()
        self.pushed: list[httpx.Request] = []
        self.push_answers: dict[str, int] = {}

    def answer(self, request: httpx.Request) -> httpx.Response:
        if is_push_service(str(request.url)):
            status = self.push_answers.get(str(request.url), 201)
            if status == 201:
                self.pushed.append(request)
            return httpx.Response(status)
        return super().answer(request)


@pytest.fixture
def world(monkeypatch):
    world = PushWorld()
    transport = httpx.MockTransport(world.answer)
    monkeypatch.setattr(
        channels, "_client", lambda: httpx.AsyncClient(transport=transport)
    )
    monkeypatch.setattr(settings, "TELEGRAM_BOT_TOKEN", "1:secret")
    monkeypatch.setattr(settings, "PUSH_PRIVATE_KEY", webpush.create_key())
    return world


@pytest.fixture
async def office(ceo, own) -> Office:
    return Office(ceo, own)


async def phone_of(session, membership_id: str) -> str:
    member = await session.get(Membership, uuid.UUID(membership_id))
    return (await session.get(User, member.user_id)).phone_number


def test_example_of_the_standard():
    """RFC 8291, appendix A."""
    secret = decode("yfWPiYE-n46HLnH0KqZOF1fJJU3MYrct3AELtAQ-oRw")
    body = encrypt(
        b"When I grow up, I want to be a watermelon",
        "BCVxsr7N_eNgVRqvHtD0zTZsEc6-VV-JvLexhqUzORcxaOzi6-AYWXvTBHm4bjyPjs7Vd8pZGH6S"
        "RpkNtoIAiw4",
        "BTBZMqHH6r4Tts7J_aSIgg",
        ec.derive_private_key(int.from_bytes(secret), CURVE),
        decode("DGv6ra1nlYgDCS1FRnbzlw"),
    )
    assert encode(body) == (
        "DGv6ra1nlYgDCS1FRnbzlwAAEABBBP4z9KsN6nGRTbVYI_c7VJSPQTBtkgcy27mlmlMoZIIgDll6"
        "e3vCYLocInmYWAmS6TlzAC8wEqKK6PBru3jl7A_yl95bQpu6cVPTpK4Mqgkf1CXztLVBSt2Ks3oZ"
        "wbuwXPXLWyouBWLVWGNWQexSgSxsj_Qulcy4a-fN"
    )


@pytest.mark.parametrize(
    "endpoint",
    [
        "http://fcm.googleapis.com/fcm/send/1",
        "https://localhost/1",
        "https://169.254.169.254/latest",
        "https://fcm.googleapis.com.evil.uz/1",
        "https://evil.uz/fcm.googleapis.com",
        "https://fcm.googleapis.com:8000/1",
        "https://fcm.googleapis.com:port/1",
        "https://fcm.googleapis.com@evil.uz/1",
        "https://me@fcm.googleapis.com/1",
    ],
)
async def test_the_server_calls_only_push_services(office, world, endpoint):
    body = Browser("1").registration(endpoint=endpoint)
    assert (await office.client.put("/push-devices", json=body)).status_code == 422


async def test_broken_keys_are_refused(office, world):
    for wrong in ({"p256dh": "AAAA"}, {"auth": "AAAA"}, {"p256dh": "ʻ"}):
        body = Browser("1").registration(**wrong)
        answer = await office.client.put("/push-devices", json=body)
        assert answer.status_code == 422, wrong


async def test_without_a_key_there_is_nothing_to_turn_on(office):
    assert (await office.client.get("/push-devices")).json() == {"key": None}
    answer = await office.client.put("/push-devices", json=Browser("1").registration())
    assert answer.json()["code"] == "push_off"


async def test_forgotten_lesson(office, own, session, world, log_in, travel):
    teacher = await log_in(own, RoleCode.TEACHER)
    phone, laptop, old = Browser("phone"), Browser("laptop"), Browser("old")
    for browser in (phone, laptop, old):
        answer = await teacher.put("/push-devices", json=browser.registration())
        assert answer.status_code == 204, answer.text
    world.push_answers[old.endpoint] = 410

    lesson = await office.lesson(TODAY)
    lesson_row = (await office.client.get(f"/lessons/{lesson}")).json()
    ends_at = clock.datetime.fromisoformat(lesson_row["ends_at"])
    travel(TODAY, clock.local_time(ends_at + timedelta(minutes=20)))
    await send_all()
    assert not world.pushed  # there is time to mark it

    travel(TODAY, clock.local_time(ends_at + timedelta(minutes=31)))
    await send_all()
    await send_all()
    assert {str(r.url) for r in world.pushed} == {phone.endpoint, laptop.endpoint}
    assert not world.telegram
    request = next(r for r in world.pushed if str(r.url) == phone.endpoint)
    content = phone.read(request.content)
    assert content["url"] == f"/lessons/{lesson}"
    assert content["title"] == own.name
    assert "davomati belgilanmagan" in content["text"]

    # Signed for this push service only, with the key that the browser knows.
    token, key = request.headers["Authorization"].split(", k=")
    assert key == (await office.client.get("/push-devices")).json()["key"]
    claims = webpush.jwt.decode(
        token.removeprefix("vapid t="),
        webpush._load(settings.PUSH_PRIVATE_KEY).public_key(),
        algorithms=["ES256"],
        audience="https://fcm.googleapis.com",
        options={"verify_exp": False},
    )
    assert claims["sub"] == settings.PUBLIC_URL

    [message] = await messages(session, Message.kind == MessageKind.UNMARKED)
    assert (message.status, message.channel) == (
        MessageStatus.SENT,
        MessageChannel.PUSH,
    )
    left = (await session.exec(select(PushDevice.endpoint))).all()
    assert sorted(left) == sorted([phone.endpoint, laptop.endpoint])


async def test_marked_lesson_is_not_asked_for(office, session, world, travel):
    lesson = await office.lesson(TODAY)
    await office.mark(lesson)
    travel(TODAY, time(20))
    await send_all()
    assert not await messages(session, Message.kind == MessageKind.UNMARKED)


async def test_new_application_goes_to_those_who_call(
    office, own, session, world, log_in
):
    async with AsyncSessionLocal() as inside:
        await enter_centre(inside, Scope(uuid.UUID(own.centre_id)))
        await receive(inside, name="Nodira", phone_number="+998935550000")
    await send_all()
    found = await messages(session, Message.kind == MessageKind.NEW_LEAD)
    told = {message.phone_number for message in found}
    for role, knows in (
        (RoleCode.MANAGER, True),
        (RoleCode.CEO, False),  # there are others who call
        (RoleCode.TEACHER, False),
    ):
        assert (await phone_of(session, own.staff[role]) in told) is knows, role
    assert "Nodira, +998935550000. Qayerdan: sayt." in found[0].text

    await send_all()
    again = await messages(session, Message.kind == MessageKind.NEW_LEAD)
    assert len(again) == len(found)


async def test_typed_lead_is_no_news(office, own, session, world):
    body = {
        "name": "N",
        "phone_number": "+998935550000",
        "source": "instagram",
        "branch_id": own.ids["branch_id"],
    }
    assert (await office.client.post("/leads", json=body)).status_code == 201
    await send_all()
    assert not await messages(session, Message.kind == MessageKind.NEW_LEAD)


async def test_report_prefers_telegram(office, own, session, world, travel):
    """It is long, and a notification shows only its beginning."""
    browser = Browser("1")
    await office.client.put("/push-devices", json=browser.registration())
    phone = await phone_of(session, own.staff[RoleCode.CEO])
    await office.mark(await office.lesson(TODAY))
    travel(TODAY, time(20, 31))
    session.add(
        TelegramAccount(telegram_id=1, phone_number=phone, name="D", language="uz")
    )
    await session.commit()
    await send_all()
    [report] = await messages(session, Message.kind == MessageKind.DAILY_REPORT)
    assert report.channel is MessageChannel.TELEGRAM

    travel(TODAY + clock.DAY, time(20, 31))
    account = (await session.exec(select(TelegramAccount))).one()
    account.blocked_at = clock.now()
    await session.commit()
    await office.pay(250_000)
    await send_all()
    [_, report] = await messages(session, Message.kind == MessageKind.DAILY_REPORT)
    assert report.channel is MessageChannel.PUSH
    assert browser.read(world.pushed[-1].content)["url"] == "/overview"


async def test_parents_hear_nothing_in_a_browser(
    office, own, session, world, log_in, travel
):
    """A teacher may be a parent here too. Those pages are only in Telegram."""
    await office.client.put("/push-devices", json=Browser("1").registration())
    member = await session.get(Membership, uuid.UUID(own.staff[RoleCode.CEO]))
    user = await session.get(User, member.user_id)
    user.phone_number = "+998907778899"  # the mother of the student
    await session.commit()
    await office.mark(await office.lesson(TODAY), "absent")
    travel(TODAY, time(12, 11))
    await send_all()
    [message] = await messages(session, Message.kind == MessageKind.ABSENCE)
    assert message.status is MessageStatus.UNREACHABLE
    assert not world.pushed


async def test_trouble_of_the_service_is_tried_again(
    office, own, session, world, log_in, travel
):
    teacher = await log_in(own, RoleCode.TEACHER)
    browser = Browser("1")
    await teacher.put("/push-devices", json=browser.registration())
    world.push_answers[browser.endpoint] = 503
    await office.lesson(TODAY)
    travel(TODAY, time(19))
    await send_all()
    [message] = await messages(session, Message.kind == MessageKind.UNMARKED)
    assert message.status is MessageStatus.PENDING

    del world.push_answers[browser.endpoint]
    travel(TODAY, time(19, 5))
    await send_all()
    [message] = await messages(session, Message.kind == MessageKind.UNMARKED)
    assert message.channel is MessageChannel.PUSH


async def test_a_browser_belongs_to_the_last_who_logged_in(
    office, own, session, world, log_in
):
    teacher = await log_in(own, RoleCode.TEACHER)
    body = Browser("1").registration()
    await office.client.put("/push-devices", json=body)
    await teacher.put("/push-devices", json=body)
    device = (await session.exec(select(PushDevice))).one()
    member = await session.get(Membership, uuid.UUID(own.staff[RoleCode.TEACHER]))
    assert device.user_id == member.user_id

    # Somebody else cannot turn it off.
    address = {"endpoint": body["endpoint"]}
    await office.client.request("DELETE", "/push-devices", json=address)
    assert (await session.exec(select(PushDevice))).all()
    await teacher.request("DELETE", "/push-devices", json=address)
    assert not (await session.exec(select(PushDevice))).all()


async def test_only_so_many_browsers(office, session, world):
    for number in range(12):
        body = Browser(str(number)).registration()
        assert (await office.client.put("/push-devices", json=body)).status_code == 204
    kept = (await session.exec(select(PushDevice.endpoint))).all()
    assert len(kept) == 10
    assert GOOGLE + "11" in kept and GOOGLE + "0" not in kept
