"""The telephone of a centre: who calls, what becomes of a call, and calling from here."""

import uuid
from datetime import time, timedelta
from itertools import count, permutations
from urllib.parse import parse_qs, urlencode

import httpx
import pytest
from sqlmodel import select

from apps.calls import onlinepbx
from apps.calls.models import PhoneCall
from apps.marketing.models import Lead
from apps.messaging.models import Message
from apps.types import LeadSource, MessageKind, RoleCode
from tests.conftest import TODAY
from tests.test_messages import messages, world  # noqa: F401  (a fixture)
from tests.test_money import Office
from tests.test_push import phone_of, send_all

OURS = "998712000000"
MOTHER = "+998907778899"  # tests/factories.py
STRANGER = "+998935550011"
HOOK = "/phone-hook/hook-own"


class Pbx:
    """OnlinePBX as its documentation describes it."""

    def __init__(self):
        self.requests: list[tuple[str, dict, str | None]] = []
        self.keys = count(1)
        self.valid_key = ""
        self.refuses = self.is_down = False
        self.link = "https://api2.onlinepbx.ru/calls-records/download/x/rec.mp3"
        self.recording = b"ID3 a conversation"

    def answer(self, request: httpx.Request) -> httpx.Response:
        if self.is_down:
            raise httpx.ConnectTimeout("no answer")
        if request.method == "GET":
            assert str(request.url) == self.link
            return httpx.Response(200, content=self.recording)
        path = request.url.path
        data = {
            key: value[0] for key, value in parse_qs(request.read().decode()).items()
        }
        key = request.headers.get("x-pbx-authentication")
        self.requests.append((path, data, key))
        if path.endswith("/auth.json"):
            if self.refuses or data["auth_key"] != "api-key":
                return httpx.Response(200, json={"status": "0", "comment": "bad key"})
            self.valid_key = f"id:{next(self.keys)}"
            key_id, _, key = self.valid_key.partition(":")
            answer = {"status": "1", "data": {"key_id": key_id, "key": key}}
            return httpx.Response(200, json=answer)
        if key != self.valid_key:
            return httpx.Response(200, json={"status": "0", "isNotAuth": True})
        if self.refuses:
            return httpx.Response(200, json={"status": "0", "comment": "no"})
        data = self.link if "mongo_history" in path else {"uuid": "new"}
        return httpx.Response(200, json={"status": "1", "data": data})

    def asked(self, path: str) -> list[dict]:
        return [data for asked, data, _ in self.requests if asked.endswith(path)]


class Phones(Office):
    """Also plays the telephone service that tells about calls."""

    def __init__(self, client, own, anonymous):
        super().__init__(client, own)
        self.anonymous = anonymous

    async def tell(self, event: str, call="c1", hook=HOOK, **fields) -> None:
        form = {
            "domain": "own.onpbx.ru",
            "event": event,
            "direction": "inbound",
            "uuid": call,
            "gateway": OURS,
            "date": "1765868400",
            **fields,
        }
        response = await self.anonymous.post(
            hook,
            content=urlencode(form),
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        assert response.status_code == 200, response.text

    async def ring(self, number: str, call="c1", extensions=("101",)) -> None:
        number = number.removeprefix("+")
        await self.tell("call_start", call, caller=number, callee=OURS)
        for extension in extensions:
            await self.tell("call_user_start", call, caller=number, callee=extension)

    async def talk(self, number: str, call="c1", extension="101", seconds=60) -> None:
        theirs = number.removeprefix("+")
        await self.ring(number, call, (extension,))
        await self.tell("call_answered", call, caller=theirs, callee=extension)
        await self.hang_up(number, call, extension, seconds)

    async def hang_up(self, number, call="c1", extension="101", seconds=60) -> None:
        more = {"download_url": "https://onlinepbx.ru/x/rec.mp3"} if seconds else {}
        await self.tell(
            "call_end",
            call,
            caller=number.removeprefix("+"),
            callee=extension,
            call_duration=str(seconds + 12),
            dialog_duration=str(seconds),
            hangup_cause="NORMAL_CLEARING",
            **more,
        )

    async def miss(self, number: str, call="c1") -> None:
        await self.ring(number, call)
        await self.tell("call_missed", call, caller=number.removeprefix("+"))

    async def calls(self, query="") -> list[dict]:
        page = await self.call("GET", f"/calls?limit=100{query}")
        assert page["total"] == len(page["items"])
        # The one of tests/factories.py is there from the beginning.
        return [row for row in page["items"] if row["id"] != self.world.ids["call_id"]]

    async def give(self, *staff: tuple[str, str]) -> dict:
        body = [{"membership_id": who, "extension": number} for who, number in staff]
        return await self.call("PUT", "/phone-line/extensions", body)


@pytest.fixture
def pbx(monkeypatch) -> Pbx:
    service = Pbx()
    transport = httpx.MockTransport(service.answer)
    monkeypatch.setattr(
        onlinepbx, "_client", lambda: httpx.AsyncClient(transport=transport)
    )
    return service


@pytest.fixture
async def office(ceo, own, anonymous) -> Phones:
    phones = Phones(ceo, own, anonymous)
    ceo_id, admin_id = own.staff[RoleCode.CEO], own.staff[RoleCode.ADMIN]
    await phones.give((ceo_id, "101"), (admin_id, "102"))
    return phones


@pytest.fixture
async def connected(office, pbx) -> Phones:
    body = {"domain": "own.onpbx.ru", "secret": "api-key"}
    await office.call("PUT", "/phone-line", body)
    pbx.requests.clear()
    return office


async def leads_of(session, number: str) -> list[Lead]:
    session.expire_all()
    statement = select(Lead).where(Lead.phone_number == number)
    return list((await session.exec(statement)).all())


# --- what they write ------------------------------------------------------


def test_numbers_as_the_service_writes_them():
    for written, read in (
        ("998901234567", "+998901234567"),
        ("+998901234567", "+998901234567"),
        ("901234567", "+998901234567"),
        ("79221111123", "+79221111123"),
        ("1170", "1170"),
        ("anonymous", None),
        ("", None),
    ):
        assert onlinepbx.read_number(written) == read, written


def test_what_is_not_a_call_with_somebody_outside():
    call = {"event": "call_start", "direction": "inbound", "uuid": "1"}
    assert onlinepbx.read(call) is not None
    for changes in (
        {"direction": "local"},
        {"event": "new_event"},
        {"uuid": ""},
        {"uuid": "x" * 65},
    ):
        assert onlinepbx.read({**call, **changes}) is None, changes
    assert onlinepbx.read({}) is None


# --- one call -------------------------------------------------------------


async def test_parent_calls_and_somebody_answers(office, session):
    await office.ring(MOTHER)
    [live] = await office.call("GET", "/calls/live")
    assert (live["state"], live["person"]["name"]) == ("ringing", "Valijon")
    assert live["person"]["kind"] == "guardian"
    [child] = live["students"]
    assert child == {
        "id": office.student,
        "name": "Ali Valiyev",
        "groups": ["Group A"],
        "balance": child["balance"],
    }
    assert child["balance"] is not None

    await office.tell("call_answered", caller=MOTHER[1:], callee="101")
    [live] = await office.call("GET", "/calls/live")
    assert (live["state"], live["member"]["id"]) == (
        "talking",
        office.world.staff[RoleCode.CEO],
    )
    await office.hang_up(MOTHER, seconds=95)
    [call] = await office.calls()
    assert (call["state"], call["talk_seconds"]) == ("done", 95)
    assert call["is_recorded"] and not call["needs_call_back"]
    # We know this person: no second card.
    assert [lead.source for lead in await leads_of(session, MOTHER)] == []

    # The card stays until something is written down.
    [live] = await office.call("GET", "/calls/live")
    await office.call("PATCH", f"/calls/{live['id']}", {"note": "Ertaga keladi"})
    assert await office.call("GET", "/calls/live") == []


async def test_stranger_becomes_a_lead_once(office, session):
    for call in ("c1", "c2"):
        await office.talk(STRANGER, call)
    [lead] = await leads_of(session, STRANGER)
    assert (lead.source, lead.name) == (LeadSource.PHONE_CALL, None)
    first, second = await office.calls()
    assert first["person"] == second["person"]
    assert first["person"] == {
        "kind": "lead",
        "name": None,
        "lead_id": str(lead.id),
        "students": [],
    }
    assert len(await office.calls(f"&lead_id={lead.id}")) == 2


async def test_who_does_not_become_a_lead(office, own, session):
    """Those whom we call, a hidden number, a service, a colleague, a candidate."""
    await office.tell(
        "call_start", "out", direction="outbound", caller="101", callee="935550022"
    )
    await office.talk("anonymous", "hidden")
    await office.talk("1170", "short")
    colleague = await phone_of(session, own.staff[RoleCode.TEACHER])
    await office.talk(colleague, "colleague")
    session.expire_all()
    found = (await session.exec(select(Lead.source))).all()
    assert LeadSource.PHONE_CALL not in found
    calls = {call["phone_number"]: call for call in await office.calls()}
    assert set(calls) == {"+998935550022", None, "1170", colleague}
    assert calls[colleague]["person"]["kind"] == "staff"


async def test_centre_may_not_want_leads(connected, session):
    body = {"domain": "own.onpbx.ru", "makes_leads": False}
    await connected.call("PUT", "/phone-line", body)
    await connected.talk(STRANGER)
    assert await leads_of(session, STRANGER) == []
    [call] = await connected.calls()
    assert call["person"] is None


async def test_events_in_any_order_and_repeated(office):
    """The network mixes them up, and they repeat what we have not answered."""
    number = MOTHER[1:]
    events = [
        ("call_start", {"callee": OURS}),
        ("call_answered", {"callee": "101"}),
        ("call_end", {"callee": "101", "dialog_duration": "30", "call_duration": "40"}),
    ]
    for index, order in enumerate(permutations(events)):
        for event, fields in (*order, *order):
            await office.tell(event, f"c{index}", caller=number, **fields)
    calls = await office.calls()
    assert len(calls) == 6
    for call in calls:
        assert (call["state"], call["talk_seconds"]) == ("done", 30)
        assert call["member"]["id"] == office.world.staff[RoleCode.CEO]
        assert not call["needs_call_back"]


async def test_call_given_to_a_colleague(office, own):
    await office.ring(MOTHER)
    await office.tell("call_answered", caller=MOTHER[1:], callee="101")
    await office.tell(
        "call_transfer_answered", caller="101", callee_from="101", callee_to="102"
    )
    await office.hang_up(MOTHER)
    [call] = await office.calls()
    assert call["phone_number"] == MOTHER
    assert call["member"]["id"] == own.staff[RoleCode.ADMIN]


# --- nobody has answered --------------------------------------------------


async def test_missed_call_waits_until_somebody_talks(office):
    missed = "&needs_call_back=true"
    await office.call(
        "PATCH", f"/calls/{office.world.ids['call_id']}", {"needs_call_back": False}
    )
    await office.miss(MOTHER, "c1")
    await office.miss(MOTHER, "c2")
    [waiting] = await office.calls(missed)
    assert waiting["state"] == "missed"
    page = await office.call("GET", "/dashboard")
    assert page["calls"] == {"to_call_back": 1}

    async def call_back(call: str, seconds: int) -> None:
        fields = {"direction": "outbound", "caller": "101", "callee": MOTHER[1:]}
        await office.tell("call_start", call, **fields)
        talked = {"dialog_duration": str(seconds), "call_duration": str(seconds + 9)}
        await office.tell("call_end", call, **fields, **talked)

    await call_back("out-1", 0)  # now they do not answer
    assert len(await office.calls(missed)) == 1
    await call_back("out-2", 40)
    assert await office.calls(missed) == []
    # A repeated old event does not bring it back.
    await office.tell("call_missed", "c2", caller=MOTHER[1:])
    assert await office.calls(missed) == []


async def test_missed_call_without_a_number_waits_for_nobody(office):
    await office.miss("anonymous")
    [call] = await office.calls()
    assert (call["state"], call["phone_number"]) == ("missed", None)
    assert not call["needs_call_back"]


async def test_office_hears_of_a_missed_call(office, own, session, world):  # noqa: F811
    await office.miss(STRANGER)
    await send_all()
    found = await messages(session, Message.kind == MessageKind.MISSED_CALL)
    news = [message for message in found if STRANGER in message.text]
    told = {message.phone_number for message in news}
    for role, knows in (
        (RoleCode.ADMIN, True),
        (RoleCode.MARKETING, True),
        (RoleCode.CEO, False),  # there are others
        (RoleCode.TEACHER, False),
    ):
        assert (await phone_of(session, own.staff[role]) in told) is knows, role
    assert "notanish raqam, +998935550011, soat 12:00" in news[0].text
    # And not a second time as a new application.
    assert not await messages(session, Message.kind == MessageKind.NEW_LEAD)
    await send_all()
    assert len(await messages(session, Message.kind == MessageKind.MISSED_CALL)) == len(
        found
    )


async def test_note_and_nothing_else_can_be_changed(office):
    await office.talk(MOTHER)
    [call] = await office.calls()
    path = f"/calls/{call['id']}"
    changed = await office.call("PATCH", path, {"note": " Ertaga keladi "})
    assert changed["note"] == "Ertaga keladi"
    await office.call("PATCH", path, {"phone_number": "+998901112233"}, expected=422)


# --- whose telephone rings ------------------------------------------------


async def test_only_the_telephone_that_rings(office, own, log_in):
    admin = await log_in(own, RoleCode.ADMIN)
    teacher = await log_in(own, RoleCode.TEACHER)
    await office.ring(MOTHER, extensions=("102",))
    assert len((await admin.get("/calls/live")).json()) == 1
    assert await office.call("GET", "/calls/live") == []
    assert (await teacher.get("/calls/live")).status_code == 403
    # A queue without names of telephones rings everywhere.
    await office.ring(STRANGER, "c2", extensions=())
    assert len((await admin.get("/calls/live")).json()) == 2
    assert len(await office.call("GET", "/calls/live")) == 1
    # Whoever picks it up has it alone.
    await office.tell("call_answered", "c2", caller=STRANGER[1:], callee="101")
    assert len((await admin.get("/calls/live")).json()) == 1


async def test_call_whose_end_was_lost(office, travel):
    await office.ring(MOTHER)
    travel(TODAY, time(12, 4))
    assert await office.call("GET", "/calls/live") == []


async def test_ended_call_stays_for_a_note(office, travel):
    await office.talk(MOTHER)
    [live] = await office.call("GET", "/calls/live")
    assert live["state"] == "done"
    travel(TODAY, time(12, 3))
    assert await office.call("GET", "/calls/live") == []


# --- who sees what --------------------------------------------------------


async def test_reader_sees_only_people_that_they_may(office, own, log_in):
    await office.talk(MOTHER, "c1")
    await office.talk(STRANGER, "c2")
    marketing = await log_in(own, RoleCode.MARKETING)
    rows = (await marketing.get("/calls")).json()["items"]
    people = {row["phone_number"]: row["person"] for row in rows}
    assert people[MOTHER] is None  # marketing does not see students
    assert people[STRANGER]["kind"] == "lead"
    listen = await marketing.get(f"/calls/{rows[0]['id']}/recording")
    assert listen.status_code == 403


async def test_calls_of_another_branch(office, own, log_in, session):
    """A stranger belongs to nobody yet, a student to their branch."""
    await office.talk(MOTHER, "c1")
    await office.talk("1170", "c2")
    admin_id = own.staff[RoleCode.ADMIN]
    body = {"branch_ids": [own.other_branch]}
    await office.call("PATCH", f"/staff/{admin_id}", body)
    admin = await log_in(own, RoleCode.ADMIN)
    numbers = [
        row["phone_number"] for row in (await admin.get("/calls")).json()["items"]
    ]
    assert numbers == ["1170"]


async def test_search(office):
    await office.talk(MOTHER, "c1")
    await office.talk("+998901112233", "c2")  # the student, and the lead of factories
    await office.talk(STRANGER, "c3")
    for words, expected in (
        ("90 777", {MOTHER}),
        ("valijon", {MOTHER}),
        ("ali val", {"+998901112233"}),
        ("5550011", {STRANGER}),
        ("100%", set()),
        ("nobody", set()),
    ):
        found = await office.calls(f"&q={words.replace('%', '%25')}")
        assert {call["phone_number"] for call in found} == expected, words
    # On the page of a student: also the calls of the parents.
    found = await office.calls(f"&student_id={office.student}")
    assert {call["phone_number"] for call in found} == {MOTHER, "+998901112233"}


async def test_days_and_direction(office, travel):
    await office.talk(MOTHER, "c1")
    travel(TODAY + timedelta(days=1))
    await office.tell(
        "call_start", "c2", direction="outbound", caller="101", callee=MOTHER[1:]
    )
    assert len(await office.calls(f"&day_to={TODAY}")) == 1
    assert len(await office.calls(f"&day_from={TODAY + timedelta(days=1)}")) == 1
    [out] = await office.calls("&direction=out")
    assert out["member"]["id"] == office.world.staff[RoleCode.CEO]


async def test_key_of_the_address(office, foreign, anonymous, session):
    """Wrong: nothing happens. Somebody else's: it happens in their centre."""
    response = await anonymous.post(
        "/phone-hook/hook-nobody", data={"event": "call_start"}
    )
    assert response.status_code == 404
    await office.tell(
        "call_start", "c1", hook="/phone-hook/hook-foreign", caller=MOTHER[1:]
    )
    assert await office.calls() == []
    statement = select(PhoneCall.centre_id).where(PhoneCall.external_id == "c1")
    assert (await session.exec(statement)).all() == [uuid.UUID(foreign.centre_id)]


# --- the contract ---------------------------------------------------------


async def test_connecting(office, pbx):
    wrong = {"domain": "own.onpbx.ru", "secret": "wrong-key"}
    answer = await office.call("PUT", "/phone-line", wrong, expected=409)
    assert answer["code"] == "phone_line_refused"
    body = {"domain": " https://New.onpbx.ru/ ", "secret": "api-key"}
    line = await office.call("PUT", "/phone-line", body)
    assert line["domain"] == "new.onpbx.ru"
    assert line["hook_url"].endswith("/api/v1/phone-hook/hook-own")
    assert "secret" not in line and "api-key" not in str(line)
    # Another address with the old key is not tried in silence.
    body = {"domain": "other.onpbx.ru"}
    await office.call("PUT", "/phone-line", body, expected=409)
    pbx.is_down = True
    body = {"domain": "own.onpbx.ru", "secret": "api-key"}
    answer = await office.call("PUT", "/phone-line", body, expected=502)
    assert answer["code"] == "phone_line_silent"
    log = await office.call("GET", "/audit-log?limit=100")
    assert "api-key" not in str(log) and "hook-own" not in str(log)


async def test_domain_is_not_a_path(office, pbx):
    for domain in ("own.onpbx.ru/../x", "a b", "", "own.onpbx.ru?x=1", "own:80"):
        body = {"domain": domain, "secret": "api-key"}
        await office.call("PUT", "/phone-line", body, expected=422)
    assert pbx.requests == []


async def test_disconnecting(connected, anonymous, pbx):
    await connected.talk(MOTHER)
    await connected.call("DELETE", "/phone-line")
    assert await connected.call("GET", "/phone-line") is None
    assert (await anonymous.post(HOOK, data={})).status_code == 404
    me = await connected.call("GET", "/auth/me")
    assert (me["extension"], me["centre"]["has_phone_line"]) == (None, False)
    assert len(await connected.calls()) == 1  # the history stays
    body = {"domain": "own.onpbx.ru", "secret": "api-key"}
    line = await connected.call("PUT", "/phone-line", body)
    assert not line["hook_url"].endswith("hook-own") and line["extensions"] == []


async def test_extensions_change_places(office, own):
    ceo_id, admin_id = own.staff[RoleCode.CEO], own.staff[RoleCode.ADMIN]
    line = await office.give((ceo_id, "102"), (admin_id, "101"))
    given = {row["extension"]: row["member"]["id"] for row in line["extensions"]}
    assert given == {"101": admin_id, "102": ceo_id}
    assert (await office.call("GET", "/auth/me"))["extension"] == "102"
    twice = [{"membership_id": who, "extension": "101"} for who in (ceo_id, admin_id)]
    await office.call("PUT", "/phone-line/extensions", twice, expected=409)
    assert (await office.call("GET", "/auth/me"))["extension"] == "102"


# --- calling from here ----------------------------------------------------


async def test_dialling(connected, pbx):
    await connected.call("POST", "/calls", {"phone_number": "90 777 88 99"})
    await connected.call("POST", "/calls", {"phone_number": MOTHER})
    dialled = {"from": "101", "to": MOTHER[1:]}
    assert pbx.asked("/own.onpbx.ru/call/now.json") == [dialled, dialled]
    assert len(pbx.asked("/auth.json")) == 1  # one key for both
    # They forget the key after three days.
    pbx.valid_key = "another"
    await connected.call("POST", "/calls", {"phone_number": MOTHER})
    assert len(pbx.asked("/auth.json")) == 2


async def test_why_it_does_not_dial(connected, own, pbx):
    body = {"phone_number": MOTHER}

    async def why() -> str:
        answer = await connected.call("POST", "/calls", body, expected=(409, 502))
        return answer["code"]

    pbx.refuses = True
    assert await why() == "phone_line_refused"
    pbx.refuses, pbx.is_down = False, True
    assert await why() == "phone_line_silent"
    await connected.give()
    assert await why() == "no_extension"
    await connected.call("DELETE", "/phone-line")
    assert await why() == "phone_line_off"


async def test_recording(connected, pbx):
    await connected.talk(MOTHER)
    [call] = await connected.calls()
    path = f"/calls/{call['id']}/recording"
    response = await connected.client.get(path)
    assert response.content == pbx.recording
    assert response.headers["content-type"] == "audio/mpeg"
    assert response.headers["cache-control"] == "private, no-store"
    assert pbx.asked("/search.json") == [{"uuid": "c1", "download": "1"}]
    # Their answer does not send us anywhere else.
    pbx.link = "https://onlinepbx.ru.evil.example/rec.mp3"
    await connected.call("GET", path, expected=502)
    missed = connected.world.ids["call_id"]
    await connected.call("GET", f"/calls/{missed}/recording", expected=404)
