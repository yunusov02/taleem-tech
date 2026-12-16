"""CRM: tasks, trial lessons, one lead per phone number, from a lead to a student."""

import uuid
from datetime import date

import pytest
from sqlmodel import func, select

from apps.marketing.models import Lead
from apps.settings import settings
from apps.student.models import Student
from apps.types import RoleCode
from apps.worker import plan_all
from tests.test_money import Office, statuses

PHONE = "+998935550011"


@pytest.fixture
async def office(ceo, own) -> Office:
    return Office(ceo, own)


def new_lead(own, **extra) -> dict:
    body = {"name": "Dilnoza", "phone_number": PHONE, "source": "instagram"}
    return {**body, "branch_id": own.ids["branch_id"], **extra}


# --- one phone number, one open lead --------------------------------------


async def test_second_open_lead_is_refused(office, own):
    first = await office.call("POST", "/leads", new_lead(own))
    again = new_lead(own, phone_number="93 555 00 11")  # written differently
    error = await office.call("POST", "/leads", again, expected=409)
    assert error["code"] == "lead_exists"
    assert error["details"] == {"lead_id": first["id"]}
    await office.call("POST", "/leads", {**again, "allow_duplicate": True})


async def test_lost_lead_may_come_back(office, own):
    lead = await office.call("POST", "/leads", new_lead(own))
    lost = {"stage_id": own.stages[5], "lost_reason": "price"}
    await office.call("POST", f"/leads/{lead['id']}/stage", lost)
    await office.call("POST", "/leads", new_lead(own))


async def test_double_click_makes_one_lead(ceo, own):
    calls = [ceo.post("/leads", json=new_lead(own)) for _ in range(4)]
    assert await statuses(calls) == [201, 409, 409, 409]


async def test_lead_of_another_centre_does_not_matter(office, own, foreign, log_in):
    stranger = await log_in(foreign)
    body = new_lead(foreign)
    assert (await stranger.post("/leads", json=body)).status_code == 201
    await office.call("POST", "/leads", new_lead(own))


async def test_who_has_this_phone(office, own, log_in):
    async def find(client, phone):
        response = await client.get("/leads/same-phone", params={"phone_number": phone})
        assert response.status_code == 200, response.text
        found = response.json()
        return (
            [lead["name"] for lead in found["leads"]],
            [student["first_name"] for student in found["students"]],
        )

    assert await find(office.client, "901112233") == (["Lead"], ["Ali"])
    assert await find(office.client, "907778899") == ([], ["Ali"])  # the guardian
    assert await find(office.client, "900000000") == ([], [])
    marketing = await log_in(own, RoleCode.MARKETING)  # may not see students
    assert await find(marketing, "901112233") == (["Lead"], [])


# --- tasks ----------------------------------------------------------------


async def test_tasks(office, own):
    lead = own.ids["lead_id"]
    path = f"/leads/{lead}/tasks"
    body = {"kind": "call", "due_at": "2026-12-14T10:00+05:00", "note": "Narx"}
    task = await office.call("POST", path, body)
    assert task["assigned_to"]["id"] == own.staff[RoleCode.CEO]  # nobody has the lead
    assert task["lead"]["phone_number"] == "+998901112233"

    caretaker = {"assigned_to_id": own.staff[RoleCode.MARKETING]}
    await office.call("PATCH", f"/leads/{lead}", caretaker)
    later = {**body, "due_at": "2026-12-20T10:00+05:00"}
    second = await office.call("POST", path, later)
    assert second["assigned_to"]["id"] == own.staff[RoleCode.MARKETING]

    todo = "/lead-tasks?is_done=false&due_to=2026-12-16"
    ids = [row["id"] for row in (await office.call("GET", todo))["items"]]
    assert ids == [task["id"], own.ids["task_id"]]  # the overdue one comes first

    done = {"is_done": True, "result": "Keladi"}
    done = await office.call("PATCH", f"/lead-tasks/{task['id']}", done)
    assert done["done_at"] and done["result"] == "Keladi"
    again = {"is_done": True}
    again = await office.call("PATCH", f"/lead-tasks/{task['id']}", again)
    assert again["done_at"] == done["done_at"]  # the first time counts
    ids = [row["id"] for row in (await office.call("GET", todo))["items"]]
    assert ids == [own.ids["task_id"]]
    opened = {"is_done": False}
    opened = await office.call("PATCH", f"/lead-tasks/{task['id']}", opened)
    assert opened["done_at"] is None


async def test_tasks_of_a_deleted_lead_disappear(office, own):
    await office.call("DELETE", f"/leads/{own.ids['lead_id']}")
    assert (await office.call("GET", "/lead-tasks"))["total"] == 0


async def test_tasks_follow_the_branch_of_the_lead(ceo, own, log_in):
    body = {"branch_ids": [own.other_branch]}
    marketing = own.staff[RoleCode.MARKETING]
    assert (await ceo.patch(f"/staff/{marketing}", json=body)).status_code == 200
    client = await log_in(own, RoleCode.MARKETING)
    assert (await client.get("/lead-tasks")).json()["total"] == 0
    path = f"/lead-tasks/{own.ids['task_id']}"
    assert (await client.patch(path, json={"note": "x"})).status_code == 404


@pytest.mark.parametrize("change", [{"assigned_to_id": None}, {"due_at": None}])
async def test_task_always_has_a_time_and_a_person(office, own, change):
    path = f"/lead-tasks/{own.ids['task_id']}"
    await office.call("PATCH", path, change, expected=422)


# --- trial lessons --------------------------------------------------------


async def coming(office) -> list[dict]:
    await plan_all()
    query = f"/lessons?group_id={office.group}&day_from=2026-12-16&limit=100"
    return (await office.call("GET", query))["items"]


async def test_trial_lesson(office, own, log_in):
    today, friday, *_ = await coming(office)
    path = f"/leads/{own.ids['lead_id']}/trial"
    first = await office.call("PUT", path, {"lesson_id": today["id"]})
    trial = await office.call("PUT", path, {"lesson_id": friday["id"], "note": "B1"})
    assert trial["id"] == first["id"]  # chosen again, not two trials
    assert trial["due_at"] == friday["starts_at"]
    assert trial["lesson"]["group"]["id"] == office.group

    assert (await office.call("GET", f"/lessons/{today['id']}"))["guests"] == []
    teacher = await log_in(own, RoleCode.TEACHER)
    page = (await teacher.get(f"/lessons/{friday['id']}")).json()
    assert page["guests"] == [{"name": "Lead", "note": "B1"}]

    # After it is over, the next trial is a new one.
    task = f"/lead-tasks/{trial['id']}"
    await office.call("PATCH", task, {"is_done": True, "result": "Yoqdi"})
    second = await office.call("PUT", path, {"lesson_id": today["id"]})
    assert second["id"] != trial["id"]


async def test_trial_follows_its_lesson(office, own):
    _, friday, *_ = await coming(office)
    path = f"/leads/{own.ids['lead_id']}/trial"
    trial = await office.call("PUT", path, {"lesson_id": friday["id"]})
    task = f"/lead-tasks/{trial['id']}"
    other_time = {"due_at": "2026-12-19T10:00+05:00"}
    error = await office.call("PATCH", task, other_time, expected=409)
    assert error["code"] == "trial_follows_lesson"

    to = {"starts_at": "2026-12-19T15:00+05:00"}
    await office.call("POST", f"/lessons/{friday['id']}/move", to)
    [trial] = await trials(office)
    assert trial["due_at"].startswith("2026-12-19T10:00")  # UTC
    assert trial["lesson"]["is_off"] is False

    off = {"reason": "The teacher is ill"}
    await office.call("POST", f"/lessons/{friday['id']}/cancel", off)
    [trial] = await trials(office)
    assert trial["lesson"]["is_off"] is True
    await office.call("PUT", path, {"lesson_id": friday["id"]}, expected=409)


async def test_trial_shows_that_the_lesson_is_gone(office, own):
    """The schedule changed and nobody told the guest."""
    _, _, monday, *_ = await coming(office)
    path = f"/leads/{own.ids['lead_id']}/trial"
    await office.call("PUT", path, {"lesson_id": monday["id"]})
    await office.call("DELETE", f"/group-times/{own.ids['group_time_id']}")
    [trial] = await trials(office)
    assert trial["lesson"]["is_off"] is True


async def trials(office) -> list[dict]:
    rows = (await office.call("GET", "/lead-tasks"))["items"]
    return [row for row in rows if row["kind"] == "trial"]


async def test_no_trial_in_the_past(office, own):
    body = {"lesson_id": own.ids["lesson_id"]}  # 2 December
    path = f"/leads/{own.ids['lead_id']}/trial"
    assert (await office.call("PUT", path, body, expected=400))["code"] == "in_the_past"


# --- from a lead to a student ---------------------------------------------


def new_student(own) -> dict:
    student = {"first_name": "Dilnoza", "last_name": "Karimova"}
    return {**student, "phone_number": PHONE, "branch_id": own.ids["branch_id"]}


async def test_lead_becomes_a_student_in_a_group(office, own):
    lead = await office.call("POST", "/leads", new_lead(own))
    path = f"/leads/{lead['id']}/student"
    body = {"student": new_student(own), "group_id": own.ids["group_id"]}
    lead = await office.call("POST", path, body)
    assert lead["stage"]["kind"] == "won"
    query = f"/enrollments?student_id={lead['student_id']}"
    [place] = (await office.call("GET", query))["items"]
    assert place["group"]["id"] == own.ids["group_id"]
    history = await office.call("GET", f"/leads/{lead['id']}/history")
    assert [row["to_stage_id"] for row in history] == [own.stages[0], own.stages[4]]

    error = await office.call("POST", path, body, expected=409)
    assert error["code"] == "lead_is_student"


async def test_failed_conversion_leaves_nothing(office, own, session):
    """The group is full: there must be no student without a group either."""
    group = f"/groups/{own.ids['group_id']}"
    await office.call("PATCH", group, {"max_students": 1})
    path = f"/leads/{own.ids['lead_id']}/student"
    body = {"student": new_student(own), "group_id": own.ids["group_id"]}
    error = await office.call("POST", path, body, expected=409)
    assert error["code"] == "group_full"
    assert (await session.exec(select(func.count(Student.id)))).one() == 2
    lead = (await session.exec(select(Lead))).one()
    assert lead.student_id is None and str(lead.stage_id) == own.stages[0]


async def test_lead_of_somebody_who_already_studies(office, own, foreign):
    path = f"/leads/{own.ids['lead_id']}/student"
    stranger = {"student_id": foreign.ids["student_id"]}
    await office.call("POST", path, stranger, expected=404)
    await office.call("POST", path, {}, expected=422)
    body = {"student_id": own.ids["student_id"]}
    lead = await office.call("POST", path, body)
    assert lead["student_id"] == own.ids["student_id"]


async def test_marketing_cannot_create_students(own, log_in):
    marketing = await log_in(own, RoleCode.MARKETING)
    path = f"/leads/{own.ids['lead_id']}/student"
    response = await marketing.post(path, json={"student": new_student(own)})
    assert response.status_code == 403


async def test_two_people_convert_the_same_lead(ceo, own):
    path = f"/leads/{own.ids['lead_id']}/student"
    calls = [ceo.post(path, json={"student": new_student(own)}) for _ in range(3)]
    assert await statuses(calls) == [200, 409, 409]


# --- the board ------------------------------------------------------------


async def test_board(office, own, travel):
    for number in range(3):
        travel(date(2026, 12, 17 + number))
        body = new_lead(own, name=f"L{number}", phone_number=f"+99893555002{number}")
        lead = await office.call("POST", "/leads", body)
    to = {"stage_id": own.stages[2]}
    await office.call("POST", f"/leads/{lead['id']}/stage", to)

    board = await office.call("GET", "/leads/board?limit=2")
    assert [column["stage"]["id"] for column in board] == own.stages
    assert [column["total"] for column in board] == [3, 0, 1, 0, 0, 0]
    assert [lead["name"] for lead in board[0]["leads"]] == ["L1", "L0"]
    more = f"/leads?stage_id={own.stages[0]}&skip=2"
    assert [x["name"] for x in (await office.call("GET", more))["items"]] == ["Lead"]

    found = await office.call("GET", "/leads/board?q=L1&source=instagram")
    assert [column["total"] for column in found] == [1, 0, 0, 0, 0, 0]
    await office.call("DELETE", f"/leads/{lead['id']}")
    board = await office.call("GET", "/leads/board")
    assert board[2]["total"] == 0


# --- stages of the board --------------------------------------------------


async def test_centre_arranges_its_board(office, own):
    stages = await office.call("GET", "/lead-stages")
    short = [{"id": s["id"], "name": s["name"]} for s in stages]
    short[1]["name"] = "Qo'ng'iroq qilindi"
    body = [short[1], short[0], {"name": "Shartnoma"}, short[4], short[5]]
    new = await office.call("PUT", "/lead-stages", {"stages": body})
    assert [s["name"] for s in new] == [
        "Qo'ng'iroq qilindi",
        "Yangi",
        "Shartnoma",
        "O'quvchi bo'ldi",
        "Yo'qotildi",
    ]
    assert [s["kind"] for s in new[-2:]] == ["won", "lost"]  # as they were

    for wrong, code in (
        ([short[0], short[1], short[4]], "stages_incomplete"),  # nowhere to lose
        ([short[4], short[0], short[5]], "stages_incomplete"),  # starts with success
        ([short[1], short[4], short[5]], "stage_in_use"),  # the lead is there
    ):
        error = await office.call("PUT", "/lead-stages", {"stages": wrong}, (400, 409))
        assert error["code"] == code
    assert len(await office.call("GET", "/lead-stages")) == 5


# --- the landing page -----------------------------------------------------


async def test_application_becomes_a_lead(anonymous, office, own, monkeypatch):
    body = {"name": "Nodira", "phone_number": "935550011", "centre_name": "Bilim"}
    assert (await anonymous.post("/applications", json=body)).status_code == 503
    centre = uuid.UUID(own.centre_id)
    monkeypatch.setattr(settings, "APPLICATIONS_CENTRE_ID", centre)
    robot = {**body, "website": "http://spam"}
    for sent in (robot, body, body):
        assert (await anonymous.post("/applications", json=sent)).status_code == 204
    rows = (await office.call("GET", "/leads?source=website"))["items"]
    assert [(r["name"], r["notes"]) for r in rows] == [("Nodira", "Bilim")] * 2
    for _ in range(2):
        await anonymous.post("/applications", json=body)
    assert (await anonymous.post("/applications", json=body)).status_code == 429
