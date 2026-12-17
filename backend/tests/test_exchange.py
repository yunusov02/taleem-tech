"""Our own telephone exchange: what it is told, and who may connect to it."""

import json
import uuid

import httpx
import pytest
from sqlmodel import select

from apps.auth.models import Membership
from apps.calls import exchange
from apps.calls.models import PhoneLine
from apps.calls.service import retell
from apps.db.session import AsyncSessionLocal, Scope, enter_centre
from apps.settings import settings
from apps.types import RoleCode
from tests.test_calls import MOTHER, STRANGER, Phones

LINE = {
    "service": "own",
    "domain": "sip.operator.uz:5060",
    "login": "998712000001",
    "phone_number": "+998712000001",
    "secret": "from-the-operator",
}


class Asterisk:
    """As much of it as we use: things by name, and what the operator has said."""

    def __init__(self):
        self.things: dict[tuple[str, str], dict[str, str]] = {}
        self.state = "Registered"
        self.is_down = False

    def answer(self, request: httpx.Request) -> httpx.Response:
        if self.is_down:
            raise httpx.ConnectError("off")
        path = request.url.path
        if path == "/rawman":
            names = [name for kind, name in self.things if kind == "registration"]
            events = (
                "Event: OutboundRegistrationDetail\r\n"
                f"ObjectName: {name}\r\nStatus: {self.state}\r\n"
                for name in names
            )
            text = "Response: Success\r\n\r\n" + "\r\n".join(events)
            return httpx.Response(200, text=text)
        assert request.headers["authorization"].startswith("Basic ")
        if path == "/ari/endpoints/PJSIP":
            names = [name for kind, name in self.things if kind == "endpoint"]
            return httpx.Response(200, json=[{"resource": name} for name in names])
        kind, name = path.removeprefix(f"/{exchange.CONFIG}/").split("/")
        if request.method == "DELETE":
            found = self.things.pop((kind, name), None)
            return httpx.Response(404 if found is None else 204)
        rows = json.loads(request.content)["fields"]
        self.things[kind, name] = {row["attribute"]: row["value"] for row in rows}
        return httpx.Response(200, json=[])

    def names(self, kind: str = "endpoint") -> list[str]:
        """Without the part that belongs to the centre."""
        return sorted(name.partition("-")[2] for k, name in self.things if k == kind)


@pytest.fixture
def asterisk(monkeypatch) -> Asterisk:
    service = Asterisk()
    transport = httpx.MockTransport(service.answer)
    monkeypatch.setattr(
        exchange,
        "_client",
        lambda: httpx.AsyncClient(
            transport=transport, base_url="http://phone/", auth=("tizm", "x")
        ),
    )
    monkeypatch.setattr(settings, "PHONE_URL", "http://phone")
    monkeypatch.setattr(settings, "PHONE_PASSWORD", "x")
    monkeypatch.setattr(settings, "PHONE_ADDRESS", "phone.tizm.uz")
    monkeypatch.setattr(settings, "PHONE_INNER_OPERATORS", True)
    monkeypatch.setattr(exchange, "WAITS_FOR", 1)

    async def at_once(_: float) -> None: ...

    monkeypatch.setattr(exchange.asyncio, "sleep", at_once)
    return service


@pytest.fixture
async def office(ceo, own, anonymous, asterisk) -> Phones:
    phones = Phones(ceo, own, anonymous)
    await phones.call("PUT", "/phone-line", LINE)
    ceo_id, admin_id = own.staff[RoleCode.CEO], own.staff[RoleCode.ADMIN]
    await phones.give((ceo_id, "101"), (admin_id, "102"))
    return phones


async def hook_of(session, world) -> str:
    session.expire_all()
    statement = select(PhoneLine).where(PhoneLine.centre_id == world.centre_id)
    return f"/phone-hook/{(await session.exec(statement)).one().hook_key}"


# --- the number -----------------------------------------------------------


async def test_connecting_a_number(office, asterisk):
    line = await office.call("GET", "/phone-line")
    assert line["is_working"] and line["hook_url"] is None
    assert "own" in await office.call("GET", "/phone-line/services")
    assert (line["service"], line["login"]) == ("own", "998712000001")
    assert "secret" not in line and LINE["secret"] not in str(line)
    assert asterisk.names("registration") == ["line"]
    assert asterisk.names() == ["101-desk", "101-web", "102-desk", "102-web", "line"]
    [line] = [f for (kind, _), f in asterisk.things.items() if kind == "registration"]
    assert line["server_uri"] == "sip:sip.operator.uz:5060"
    assert line["client_uri"] == "sip:998712000001@sip.operator.uz:5060"


async def test_wrong_password_changes_nothing(office, asterisk):
    before = dict(asterisk.things)
    for asterisk.state in ("Rejected", "Unregistered"):
        body = {**LINE, "secret": "wrong"}
        answer = await office.call("PUT", "/phone-line", body, expected=409)
        assert answer["code"] == "phone_line_refused"
        assert asterisk.things == before
    asterisk.is_down = True
    answer = await office.call("PUT", "/phone-line", LINE, expected=502)
    assert answer["code"] == "phone_line_silent"
    # The settings open also while the exchange is off.
    assert (await office.call("GET", "/phone-line"))["is_working"] is None


async def test_password_is_kept_only_for_the_same_number(office, asterisk):
    same = {**LINE, "secret": None, "makes_leads": False}
    assert not (await office.call("PUT", "/phone-line", same))["makes_leads"]
    other = {**same, "login": "998712000009"}
    await office.call("PUT", "/phone-line", other, expected=409)


@pytest.mark.parametrize(
    "wrong",
    [
        {"login": None},
        {"phone_number": None},
        {"login": "1@evil.uz"},
        {"login": "1\nx"},
        {"domain": "a.uz;transport=tcp"},
        {"domain": "a.uz/x"},
    ],
)
async def test_what_is_not_a_number(office, wrong):
    await office.call("PUT", "/phone-line", {**LINE, **wrong}, expected=422)


async def test_operator_is_not_inside_our_network(office, asterisk, monkeypatch):
    monkeypatch.setattr(settings, "PHONE_INNER_OPERATORS", False)
    before = dict(asterisk.things)
    for inside in ("127.0.0.1", "192.168.1.1:5060", "localhost"):
        body = {**LINE, "domain": inside}
        await office.call("PUT", "/phone-line", body, expected=409)
    assert asterisk.things == before


async def test_server_without_an_exchange(ceo, own, anonymous):
    phones = Phones(ceo, own, anonymous)
    answer = await phones.call("PUT", "/phone-line", LINE, expected=409)
    assert answer["code"] == "phone_line_off"
    assert await phones.call("GET", "/phone-line/services") == ["onlinepbx"]


async def test_disconnecting(office, asterisk, session, own, anonymous):
    hook = await hook_of(session, own)
    await office.call("DELETE", "/phone-line")
    assert asterisk.things == {}
    assert (await anonymous.get(f"{hook}/who")).status_code == 404


# --- the staff ------------------------------------------------------------


async def test_only_those_with_a_number_are_connected(office, own, asterisk, log_in):
    seat = await office.call("GET", "/calls/seat")
    names = {name for kind, name in asterisk.things if kind == "endpoint"}
    assert {seat["web"]["login"], seat["desk"]["login"]} <= names
    for place in (seat["web"], seat["desk"]):
        assert asterisk.things["auth", place["login"]]["password"] == place["password"]
    assert seat["web"]["password"] != seat["desk"]["password"]
    other = Phones(await log_in(own, RoleCode.MANAGER), own, None)
    assert await other.call("GET", "/calls/seat") is None
    await other.call("GET", "/phone-line", expected=403)


async def test_number_given_to_somebody_else_has_another_password(
    office, own, asterisk
):
    old = await office.call("GET", "/calls/seat")
    await office.give((own.staff[RoleCode.ADMIN], "101"))
    assert asterisk.names() == ["101-desk", "101-web", "line"]
    assert await office.call("GET", "/calls/seat") is None
    new = asterisk.things["auth", old["web"]["login"]]["password"]
    assert new != old["web"]["password"]


async def test_who_has_left_cannot_call(office, own, asterisk, session):
    member = await session.get_one(Membership, uuid.UUID(own.staff[RoleCode.ADMIN]))
    member.is_active = False
    await session.commit()
    async with AsyncSessionLocal() as bound:
        await enter_centre(bound, Scope(own.centre_id))
        await retell(bound)
    assert asterisk.names() == ["101-desk", "101-web", "line"]


async def test_exchange_gets_its_memory_back(office, own, asterisk):
    before = dict(asterisk.things)
    asterisk.things.clear()
    async with AsyncSessionLocal() as bound:
        await enter_centre(bound, Scope(own.centre_id))
        await retell(bound)
    assert asterisk.things == before


# --- calls ----------------------------------------------------------------


async def test_each_number_rings_only_in_its_centre(
    office, own, foreign, asterisk, log_in, anonymous, session
):
    """One exchange, two centres: nobody hears what is not for them."""
    other = Phones(await log_in(foreign), foreign, anonymous)
    theirs = {**LINE, "login": "998712000002", "phone_number": "+998712000002"}
    await other.call("PUT", "/phone-line", theirs)
    await other.give((foreign.staff[RoleCode.CEO], "101"))
    rings = {}
    for world in (own, foreign):
        answer = await anonymous.get(f"{await hook_of(session, world)}/who")
        rings[world.name] = set(answer.text.split(","))
        assert rings[world.name] <= {n for k, n in asterisk.things if k == "endpoint"}
    assert len(rings["own"]) == 4 and len(rings["foreign"]) == 2
    assert not rings["own"] & rings["foreign"]

    await other.tell(
        "call_start", hook=await hook_of(session, foreign), caller=STRANGER[1:]
    )
    assert len(await other.call("GET", "/calls/live")) == 1
    assert await office.call("GET", "/calls/live") == []
    # What one centre does with its line does not touch the other.
    await other.call("DELETE", "/phone-line")
    assert len(asterisk.names()) == 5


async def test_call_from_the_first_ring_to_the_end(office, own, session):
    """In the words of infra/asterisk/etc/extensions.conf."""
    hook = await hook_of(session, own)
    said = {"hook": hook, "caller": MOTHER[1:]}
    await office.tell("call_start", "1.1", callee="", **said)
    [live] = await office.call("GET", "/calls/live")
    assert (live["state"], live["person"]["kind"]) == ("ringing", "guardian")
    await office.tell("call_answered", "1.1", callee="101", **said)
    ends = {"callee": "", "dialog_duration": "42", "call_duration": "50"}
    await office.tell("call_end", "1.1", **ends, **said)
    [call] = await office.calls()
    assert (call["state"], call["talk_seconds"]) == ("done", 42)
    assert call["member"]["id"] == own.staff[RoleCode.CEO]
    assert not call["is_recorded"]

    await office.tell("call_start", "1.2", callee="", **said)
    await office.tell("call_end", "1.2", callee="", dialog_duration="0", **said)
    missed = (await office.calls())[0]
    assert missed["state"] == "missed" and missed["needs_call_back"]


async def test_calling_is_for_the_browser(office):
    body = {"phone_number": MOTHER}
    answer = await office.call("POST", "/calls", body, expected=409)
    assert answer["code"] == "calls_from_browser"
