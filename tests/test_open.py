"""Other programs of a centre: keys, the open API, webhooks."""

import asyncio
import hashlib
import hmac
import json
from contextlib import asynccontextmanager
from datetime import date, time, timedelta
from types import SimpleNamespace
from uuid import UUID

import httpx
import pytest
from fastapi.routing import APIRoute
from sqlmodel import select, update

from apps import clock, outside
from apps.audit.models import AuditLog
from apps.auth.models import Membership
from apps.db.session import AsyncSessionLocal, Scope, enter_centre
from apps.open import access, delivery
from apps.open.app import OPEN_PREFIX, open_api
from apps.open.delivery import deliver_due, forget_old
from apps.open.models import ApiKey, Webhook, WebhookDelivery
from apps.open.schemas import FOR_KEYS
from apps.student.models import Student
from apps.types import DeliveryState, RoleCode
from main import app
from tests.conftest import TODAY
from tests.test_money import Office

ALL = [permission.value for permission in FOR_KEYS]
URL = "https://program.example/news"


@pytest.fixture
async def open_with(ceo):
    """A program with a key: `program = await open_with("students.read")`."""
    programs = []

    async def make(*permissions, client=ceo) -> httpx.AsyncClient:
        body = {"name": "Sayt", "permissions": permissions or ALL}
        made = await client.post("/api-keys", json=body)
        assert made.status_code == 201, made.text
        program = with_key(made.json()["key"])
        programs.append(program)
        return program

    yield make
    for program in programs:
        await program.aclose()


def with_key(key: str) -> httpx.AsyncClient:
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url=f"http://localhost{OPEN_PREFIX}",
        headers={"Authorization": f"Bearer {key}"},
    )


# --- keys -----------------------------------------------------------------


async def test_a_key_is_shown_once(ceo, own, session):
    body = {"name": "Sayt", "permissions": ["leads.manage", "leads.manage"]}
    made = (await ceo.post("/api-keys", json=body)).json()
    assert made["key"].startswith("tizm_") and len(made["key"]) > 40
    row = await session.get(ApiKey, UUID(made["id"]))
    assert made["key"] not in str(row.model_dump())
    shown = (await ceo.get("/api-keys")).json()[-1]
    assert shown["starts_with"] == made["key"][:10]
    assert shown["permissions"] == ["leads.manage"]
    assert shown["created_by"]["name"] == "Ceo Own"
    assert row.key_hash not in str(shown)
    log = await session.exec(select(AuditLog).where(AuditLog.entity_id == row.id))
    assert log.one().new["key_hash"] == "***"


async def test_a_key_that_has_ended(ceo, open_with):
    program = await open_with()
    me = (await program.get("/me")).json()
    assert me["key"] == "Sayt" and set(me["permissions"]) == set(ALL)
    mine = (await ceo.get("/api-keys")).json()[-1]
    assert mine["used_at"] is not None
    assert (await ceo.delete(f"/api-keys/{mine['id']}")).status_code == 204
    answer = await program.get("/me")
    assert (answer.status_code, answer.json()["code"]) == (401, "key_unknown")
    assert answer.headers["www-authenticate"] == "Bearer"
    assert mine["id"] not in str((await ceo.get("/api-keys")).json())


async def test_who_may_make_keys(ceo, own, log_in, session):
    body = {"name": "Sayt", "permissions": ["students.read"]}
    for role in (RoleCode.ADMIN, RoleCode.TEACHER, RoleCode.MARKETING):
        other = await log_in(own, role)
        assert (await other.post("/api-keys", json=body)).status_code == 403
        assert (await other.get("/webhooks")).status_code == 403
    for wrong in (["finance.read"], ["settings.manage"], [], ["x"]):
        answer = await ceo.post("/api-keys", json={**body, "permissions": wrong})
        assert answer.status_code == 422, wrong


async def test_a_director_of_one_branch(ceo, own, session):
    """A key sees all branches, so it cannot come from somebody who sees one."""
    branch = UUID(own.ids["branch_id"])
    from apps.auth.models import MembershipBranch

    member = UUID(own.staff[RoleCode.CEO])
    await session.exec(
        update(Membership).where(Membership.id == member).values(all_branches=False)
    )
    session.add(
        MembershipBranch(
            membership_id=member, branch_id=branch, centre_id=UUID(own.centre_id)
        )
    )
    await session.commit()
    body = {"name": "Sayt", "permissions": ["students.read"]}
    answer = await ceo.post("/api-keys", json=body)
    assert answer.json()["code"] == "only_own_branches"
    answer = await ceo.post(
        "/webhooks", json={"url": URL, "events": ["student.created"]}
    )
    assert answer.json()["code"] == "only_own_branches"


async def test_not_too_many(ceo, open_with, monkeypatch):
    from apps.open import routes

    monkeypatch.setattr(routes, "MOST", 2)  # one is there already
    await open_with("students.read")
    body = {"name": "Yana", "permissions": ["students.read"]}
    answer = await ceo.post("/api-keys", json=body)
    assert answer.json()["code"] == "too_many_programs"


async def test_not_too_often(open_with, monkeypatch):
    monkeypatch.setattr(access, "PER_MINUTE", 3)
    program = await open_with()
    answers = [await program.get("/me") for _ in range(4)]
    assert [answer.status_code for answer in answers] == [200, 200, 200, 429]
    assert answers[-1].headers["retry-after"] == "60"


# --- the open API ---------------------------------------------------------

NEEDED = {
    "/branches": "groups.read",
    "/courses": "groups.read",
    "/groups": "groups.read",
    "/lessons": "groups.read",
    "/students": "students.read",
    "/students/{student_id}": "students.read",
    "/enrollments": "students.read",
    "/payments": "payments.read",
    "/leads": "leads.read",
}


async def test_every_endpoint_asks_for_a_key(own, ceo, open_with, log_in):
    routes = [route for route in open_api.routes if isinstance(route, APIRoute)]
    gets = {route.path for route in routes if route.methods == {"GET"}}
    assert gets == {*NEEDED, "/me"}
    nobody, person = with_key("tizm_wrong"), with_key("x")
    person.headers["Authorization"] = ceo.headers["Authorization"]
    async with nobody, person:
        for route in routes:
            path = route.path.format(**own.ids) if "{" in route.path else route.path
            for method in route.methods:
                for stranger in (nobody, person):
                    answer = await stranger.request(method, path, json={})
                    assert answer.status_code == 401, path
    for path, needed in NEEDED.items():
        path = path.format(**own.ids)
        allowed = await open_with(needed)
        assert (await allowed.get(path)).status_code == 200, path
        other = await open_with(*(each for each in ALL if each != needed))
        answer = await other.get(path)
        assert (answer.status_code, answer.json()["code"]) == (403, "key_not_allowed")
    # A key does not open Tizm itself.
    key = allowed.headers["Authorization"]
    assert (
        await ceo.get("/students", headers={"Authorization": key})
    ).status_code == 401


async def test_what_a_program_sees(ceo, own, foreign, open_with):
    office = Office(ceo, own)
    await office.teach([date(2026, 12, 14)])
    await office.pay(100_000)
    program = await open_with()
    page = (await program.get("/students?q=Ali%20Vali")).json()
    assert page["total"] == 1
    (student,) = page["items"]
    assert (student["first_name"], student["last_name"]) == ("Ali", "Valiyev")
    assert student["balance"] is not None and student["branch"]["name"]
    assert student["guardians"][0]["phone_number"].startswith("+998")
    assert (await program.get(f"/students/{own.ids['student_id']}")).json() == student
    strange = await program.get(f"/students/{foreign.ids['student_id']}")
    assert strange.status_code == 404

    (group,) = (await program.get("/groups")).json()["items"]
    assert (group["name"], group["students"]) == ("Group A", 1)
    assert group["teacher"] == "Teacher Own" and group["times"][0]["start_time"]
    query = "/lessons?day_from=2026-12-14&day_to=2026-12-14"
    (lesson,) = (await program.get(query)).json()["items"]
    (mark,) = lesson["attendance"]
    assert (mark["student"]["name"], mark["status"]) == ("Ali Valiyev", "present")
    payments = (await program.get("/payments?day_from=2026-12-16")).json()["items"]
    assert "100000.00" in [payment["amount"] for payment in payments]
    assert (await program.get("/payments?day_from=2026-12-17")).json()["total"] == 0

    # Without the permission the rest of the answer stays, the money does not.
    blind = await open_with("students.read", "groups.read")
    (student,) = (await blind.get("/students?q=Ali%20Vali")).json()["items"]
    assert student["balance"] is None
    stranger = await open_with("groups.read")
    (lesson,) = (await stranger.get(query)).json()["items"]
    assert lesson["attendance"] is None


async def test_only_what_has_changed(ceo, own, open_with, travel):
    program = await open_with()
    later = f"{TODAY + timedelta(days=1)}T00:00"
    query = {"updated_since": later}
    assert (await program.get("/students", params=query)).json()["total"] == 0
    travel(TODAY + timedelta(days=2))
    path = f"/students/{own.ids['student_id']}"
    await ceo.patch(path, json={"last_name": "Karimov"})
    (student,) = (await program.get("/students", params=query)).json()["items"]
    assert student["last_name"] == "Karimov"


async def test_a_lead_from_a_site(ceo, own, foreign, open_with, session):
    program = await open_with("leads.manage")
    body = {"name": "Olim", "phone_number": "90 555 44 33", "notes": "Kechki guruh"}
    answer = await program.post("/leads", json=body)
    assert answer.status_code == 201
    lead = answer.json()
    assert (lead["phone_number"], lead["source"]) == ("+998905554433", "website")
    assert lead["stage"]["kind"] == "open"
    again = (await program.post("/leads", json={**body, "notes": "Ertalab"})).json()
    assert again["id"] == lead["id"]
    assert again["notes"] == "Kechki guruh\nErtalab"
    # It is seen who has done it.
    log = select(AuditLog).where(AuditLog.entity_id == UUID(lead["id"]))
    rows = (await session.exec(log)).all()
    assert {(row.roles, row.membership_id) for row in rows} == {("API: Sayt", None)}

    for wrong in (
        {"branch_id": foreign.ids["branch_id"]},
        {"course_id": foreign.ids["course_id"]},
        {"campaign_code": "no-such-code"},
    ):
        answer = await program.post("/leads", json={**body, **wrong})
        assert answer.status_code == 404, wrong
    assert (await program.post("/leads", json={"name": "Olim"})).status_code == 422


async def test_the_open_api_describes_itself(anonymous):
    told = await anonymous.get(f"http://localhost{OPEN_PREFIX}/openapi.json")
    paths = told.json()["paths"]
    assert "/leads" in paths and "/students" in paths
    assert "HTTPBearer" in str(paths["/students"]["get"]["security"])


# --- webhooks -------------------------------------------------------------


class Listener:
    """Plays the other side."""

    def __init__(self, monkeypatch):
        self.heard, self.answers = [], []
        self.before = None
        monkeypatch.setattr(outside, "ask", self._ask)

    @asynccontextmanager
    async def _ask(self, method, address, *, timeout, headers, content):
        answer = self.answers.pop(0) if self.answers else 200
        if isinstance(answer, Exception):
            raise answer
        self.heard.append((address, headers, json.loads(content), content.decode()))
        yield SimpleNamespace(status_code=answer)

    @property
    def events(self) -> list[str]:
        return [told["event"] for _, _, told, _ in self.heard]


@pytest.fixture
def listener(monkeypatch) -> Listener:
    return Listener(monkeypatch)


@pytest.fixture
async def hook(ceo):
    """Listens to everything."""

    async def make(*events, client=ceo, url=URL) -> SimpleNamespace:
        body = {"url": url, "events": events or [*delivery_events()]}
        made = await client.post("/webhooks", json=body)
        assert made.status_code == 201, made.text
        return SimpleNamespace(**made.json())

    return make


def delivery_events() -> list[str]:
    from apps.types import WebhookEvent

    return [event.value for event in WebhookEvent if event.value != "ping"]


async def waiting(session) -> list[WebhookDelivery]:
    statement = select(WebhookDelivery).where(WebhookDelivery.state == "waiting")
    statement = statement.order_by(WebhookDelivery.created_at)
    statement = statement.execution_options(populate_existing=True)
    return list((await session.exec(statement)).all())


async def test_the_news_of_a_day(ceo, own, hook, listener, session):
    made = await hook()
    office = Office(ceo, own)
    branch = own.ids["branch_id"]
    body = {"first_name": "Nodira", "last_name": "Rahimova", "branch_id": branch}
    student = (await ceo.post("/students", json=body)).json()["id"]
    path = f"/students/{student}"
    await ceo.patch(path, json={"phone_number": "901234567"})
    body = {"student_id": student, "group_id": own.ids["group_id"]}
    place = (await ceo.post("/enrollments", json=body)).json()["id"]
    paid = (await office.pay(50_000, student=student))["id"]
    await office.teach([TODAY], student=student)
    await deliver_due()
    assert sorted(listener.events) == [
        "enrollment.created",
        "lesson.held",
        "payment.created",
        "student.created",  # with the number: one message instead of two
    ]
    told = {told["event"]: told for _, _, told, _ in listener.heard}
    assert told["student.created"]["data"]["phone_number"] == "+998901234567"
    assert told["payment.created"]["data"]["amount"] == "50000.00"
    assert told["enrollment.created"]["data"]["group"]["name"] == "Group A"
    assert told["lesson.held"]["data"]["attendance"][0]["status"] == "present"
    assert told["student.created"]["centre_id"] == own.centre_id

    address, headers, message, body = listener.heard[0]
    assert address == URL and headers["Tizm-Event"] == message["event"]
    at, mark = (part.split("=")[1] for part in headers["Tizm-Signature"].split(","))
    expected = hmac.new(made.secret.encode(), f"{at}.{body}".encode(), hashlib.sha256)
    assert mark == expected.hexdigest()

    listener.heard.clear()
    await ceo.patch(path, json={"last_name": "Karimova"})
    await ceo.post(f"/payments/{paid}/cancel", json={"reason": "Adashdim"})
    leave = {"left_on": str(TODAY), "reason": "lack_of_time"}
    left = await ceo.post(f"/enrollments/{place}/leave", json=leave)
    assert left.status_code < 300, left.text
    await deliver_due()
    assert set(listener.events) >= {"student.updated", "payment.cancelled"}
    assert "enrollment.ended" in listener.events
    assert await waiting(session) == []
    await deliver_due()  # nobody hears the same twice
    assert len(listener.events) == len(set(listener.events))


async def test_only_what_was_asked_for(ceo, own, foreign, log_in, hook, listener):
    await hook("lead.created", "lead.updated")
    await hook(client=await log_in(foreign), url="https://other.example/")
    body = {
        "name": "Olim",
        "phone_number": "905554433",
        "branch_id": own.ids["branch_id"],
        "source": "website",
    }
    made = await ceo.post("/leads", json=body)
    assert made.status_code == 201, made.text
    await Office(ceo, own).pay(50_000)
    await deliver_due()
    assert listener.events == ["lead.created"]
    assert listener.heard[0][0] == URL  # of our centre only
    await ceo.patch(f"/leads/{made.json()['id']}", json={"notes": "Kechqurun"})
    await deliver_due()
    assert listener.events[1:] == ["lead.updated"]


async def test_no_names_where_nobody_asked(ceo, own, hook, listener):
    """A hook for lessons alone hears of no students, a hook for students of no money."""
    await hook("lesson.held")
    await Office(ceo, own).teach([TODAY])
    await deliver_due()
    assert listener.heard[0][2]["data"]["attendance"] is None
    await hook("student.updated", url="https://second.example/")
    path = f"/students/{own.ids['student_id']}"
    await ceo.patch(path, json={"last_name": "Karimov"})
    await deliver_due()
    assert listener.heard[1][2]["data"]["balance"] is None


async def test_what_is_taken_back_is_no_news(own, hook, session):
    await hook()
    async with AsyncSessionLocal() as s:
        await enter_centre(s, Scope(UUID(own.centre_id)))
        row = Student(
            first_name="Bir", last_name="Zum", branch_id=UUID(own.ids["branch_id"])
        )
        s.add(row)
        await s.flush()
        assert len((await s.exec(select(WebhookDelivery))).all()) == 2
        await s.rollback()
    assert await waiting(session) == []


async def test_a_change_while_the_message_is_written(own, ceo, hook, session):
    """The message that is on its way does not know of it, so there is another one."""
    await hook("student.updated")
    path = f"/students/{own.ids['student_id']}"
    await ceo.patch(path, json={"last_name": "Karimov"})
    (first,) = await waiting(session)
    async with AsyncSessionLocal() as s:
        row = await s.get(WebhookDelivery, first.id, with_for_update=True)
        change = asyncio.create_task(ceo.patch(path, json={"last_name": "Olimov"}))
        await asyncio.sleep(0.3)
        assert not change.done()
        row.tries = 1
        await s.commit()
        assert (await change).status_code in (200, 204)
    await session.rollback()
    assert len(await waiting(session)) == 2


async def test_it_comes_back(ceo, own, hook, listener, session, travel):
    await hook("payment.created")
    await Office(ceo, own).pay(50_000)
    listener.answers = [500]
    await deliver_due()
    (row,) = await waiting(session)
    assert (row.tries, row.answer) == (1, "500")
    first = listener.heard[0][3]
    await deliver_due()  # too early
    assert len(listener.heard) == 1
    (hook_row,) = (await ceo.get("/webhooks")).json()[-1:]
    assert hook_row["failing_since"] and hook_row["waiting"] == 1

    travel(TODAY, time(12, 2))
    listener.answers = [TimeoutError()]
    await deliver_due()
    await session.rollback()
    (row,) = await waiting(session)
    assert (row.tries, row.answer) == (2, "timeout")
    travel(TODAY, time(12, 10))
    await deliver_due()
    assert listener.heard[1][3] == first  # the same words
    (hook_row,) = (await ceo.get("/webhooks")).json()[-1:]
    assert hook_row["failing_since"] is None and hook_row["waiting"] == 0


async def test_it_gives_up(ceo, own, hook, listener, session, travel):
    made = await hook("payment.created")
    await Office(ceo, own).pay(50_000)
    now = clock.at(TODAY, time(12))
    for pause in [timedelta(0), *delivery.AGAIN[:-1]]:
        now += pause + timedelta(seconds=30)
        travel(now.date(), now.timetz().replace(tzinfo=None))
        listener.answers = [503]
        await deliver_due()
    assert len(listener.heard) == len(delivery.AGAIN)
    path = f"/webhooks/{made.id}/deliveries"
    (row,) = (await ceo.get(path)).json()["items"]
    assert (row["state"], row["answer"]) == ("failed", "503")

    # By hand it goes out once more.
    again = f"/webhooks/deliveries/{row['id']}/again"
    assert (await ceo.post(again)).status_code == 204
    await deliver_due()
    assert (await ceo.get(path)).json()["items"][0]["state"] == "delivered"


async def test_it_is_switched_off(ceo, own, hook, listener, session, travel):
    made = await hook("payment.created")
    office = Office(ceo, own)
    await office.pay(50_000)
    listener.answers = [410]
    await deliver_due()
    row = (await ceo.get("/webhooks")).json()[-1]
    assert not row["is_active"]
    await office.pay(60_000)  # nobody listens
    await deliver_due()
    assert len(listener.heard) == 1

    path = f"/webhooks/{made.id}"
    assert (await ceo.patch(path, json={"is_active": True})).status_code == 204
    row = (await ceo.get("/webhooks")).json()[-1]
    assert row["is_active"] and row["failing_since"] is None

    listener.answers = [500]
    travel(TODAY + timedelta(days=1))
    await deliver_due()
    assert (await ceo.get("/webhooks")).json()[-1]["is_active"]
    listener.answers = [500]
    travel(TODAY + timedelta(days=5))
    await deliver_due()
    assert not (await ceo.get("/webhooks")).json()[-1]["is_active"]


async def test_a_silent_address_does_not_hold_the_rest(ceo, own, hook, listener):
    await hook("payment.created")
    office = Office(ceo, own)
    for _ in range(5):
        await office.pay(10_000)
    listener.answers = [httpx.ConnectError("no")] * 5
    await deliver_due()
    assert len(listener.answers) == 5 - delivery.IN_A_ROW


async def test_what_is_gone(ceo, own, hook, listener, session):
    await hook("student.created")
    body = {
        "first_name": "Bir",
        "last_name": "Zum",
        "branch_id": own.ids["branch_id"],
    }
    student = (await ceo.post("/students", json=body)).json()["id"]
    assert (await ceo.delete(f"/students/{student}")).status_code == 204
    await deliver_due()
    assert listener.heard == [] and await waiting(session) == []


async def test_a_test(ceo, hook, listener):
    made = await hook("payment.created")
    path = f"/webhooks/{made.id}/test"
    told = (await ceo.post(path)).json()
    assert (told["event"], told["state"], told["answer"]) == (
        "ping",
        "delivered",
        "200",
    )
    assert listener.heard[0][2]["data"] is None
    listener.answers = [outside.NotPublic("no")]
    told = (await ceo.post(path)).json()
    assert (told["state"], told["answer"]) == ("failed", "not_public")
    # A test says nothing about the rest.
    assert (await ceo.get("/webhooks")).json()[-1]["failing_since"] is None


async def test_the_secret(ceo, hook, session):
    made = await hook("payment.created")
    assert made.secret.startswith("whsec_")
    assert made.secret not in str((await ceo.get("/webhooks")).json())
    changed = (await ceo.post(f"/webhooks/{made.id}/secret")).json()
    assert changed["secret"] != made.secret
    log = select(AuditLog).where(AuditLog.entity_id == UUID(made.id))
    told = str([(r.old, r.new) for r in (await session.exec(log)).all()])
    assert made.secret not in told and changed["secret"] not in told


async def test_wrong_addresses_and_events(ceo, hook):
    made = await hook("lead.created")
    path = f"/webhooks/{made.id}"
    for url in (
        "http://program.example/",
        "https://me:secret@program.example/",
        "https://program.example:8443/",
        "ftp://program.example/",
        "program.example",
        "https://program.example/" + "x" * 500,
    ):
        body = {"url": url, "events": ["lead.created"]}
        assert (await ceo.post("/webhooks", json=body)).status_code == 422, url
        assert (await ceo.patch(path, json={"url": url})).status_code == 422, url
    for events in ([], ["ping"], ["x"]):
        body = {"url": URL, "events": events}
        assert (await ceo.post("/webhooks", json=body)).status_code == 422
        assert (await ceo.patch(path, json={"events": events})).status_code == 422
    body = {"url": "https://new.example/", "events": ["lesson.held"]}
    assert (await ceo.patch(path, json=body)).status_code == 204
    row = (await ceo.get("/webhooks")).json()[-1]
    assert (row["url"], row["events"]) == (body["url"], body["events"])
    assert (await ceo.delete(path)).status_code == 204
    assert made.id not in str((await ceo.get("/webhooks")).json())


async def test_it_never_goes_inside(ceo, hook):
    """For real: the name is looked up, and it leads home."""
    made = await hook("lead.created", url="https://localhost/")
    told = (await ceo.post(f"/webhooks/{made.id}/test")).json()
    assert (told["state"], told["answer"]) == ("failed", "not_public")


async def test_the_journal_is_short(own, hook, session, travel):
    made = await hook("lead.created")
    row = WebhookDelivery(
        centre_id=UUID(own.centre_id),
        webhook_id=UUID(made.id),
        event="ping",
        state=DeliveryState.DELIVERED,
    )
    session.add(row)
    await session.commit()
    travel(TODAY + timedelta(days=31))
    await forget_old(session)
    assert (await session.exec(select(WebhookDelivery))).all() == []
    assert len((await session.exec(select(Webhook))).all()) == 2
