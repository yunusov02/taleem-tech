"""Papers, leave, visits to lessons and what has come of the work of a month."""

from datetime import date, time, timedelta
from decimal import Decimal

import pytest

from apps.messaging.models import Message
from apps.types import MessageKind, RoleCode
from apps.worker import send_all
from tests.conftest import TODAY
from tests.test_messages import messages, world  # noqa: F401
from tests.test_money import Office

SCORES = {
    "preparation": 5,
    "explanation": 4,
    "engagement": 3,
    "atmosphere": 5,
    "timing": 4,
    "result": 4,
}


@pytest.fixture
async def office(ceo, own) -> Office:
    return Office(ceo, own)


@pytest.fixture
async def teacher(own, log_in):
    return await log_in(own, RoleCode.TEACHER)


@pytest.fixture
async def hr(own, log_in):
    return await log_in(own, RoleCode.HR)


def days_off(first: date, last: date, **extra) -> dict:
    return {"kind": "vacation", "starts_on": str(first), "ends_on": str(last), **extra}


# --- papers ---------------------------------------------------------------


async def test_papers_of_staff(own, hr, teacher):
    body = {"staff_id": own.ids["staff_id"], "name": "Diplom", "number": "B 123"}
    answer = await hr.post("/staff-documents", json=body)
    assert answer.status_code == 201, answer.text
    assert answer.json()["member"]["id"] == own.ids["staff_id"]
    path = f"/staff-documents/{answer.json()['id']}"
    changed = await hr.patch(path, json={"expires_on": "2027-01-10"})
    assert (changed.json()["name"], changed.json()["expires_on"]) == (
        "Diplom",
        "2027-01-10",
    )
    soon = (await hr.get("/staff-documents?ends_before=2027-02-01")).json()["items"]
    assert [row["name"] for row in soon] == ["Diplom"]

    # A teacher sees their own papers, and nobody else's.
    assert (await teacher.get("/staff-documents")).status_code == 403
    own_papers = (await teacher.get("/my-work")).json()["documents"]
    assert [row["name"] for row in own_papers] == ["Diplom", "Medical book"]
    await hr.delete(path)
    assert len((await teacher.get("/my-work")).json()["documents"]) == 1


async def test_a_paper_that_ends_is_remembered_once(
    own,
    hr,
    session,
    world,  # noqa: F811
):
    body = {"staff_id": own.ids["staff_id"], "name": "Tibbiy daftarcha"}
    for days in (14, 15):
        last = str(TODAY + timedelta(days=days))
        await hr.post("/staff-documents", json={**body, "expires_on": last})
    await send_all()
    await send_all()
    told = await messages(session, Message.kind == MessageKind.DOCUMENT_ENDS)
    assert len(told) == 3  # the person, HR and the manager
    assert "30-dekabr" in told[0].text and "Teacher Own" in told[0].text

    # A new paper with the same name has a new day, so it is told about again.
    row = (await hr.get("/staff-documents")).json()["items"][0]
    tomorrow = str(TODAY + timedelta(days=1))
    await hr.patch(f"/staff-documents/{row['id']}", json={"expires_on": tomorrow})
    await send_all()
    told = await messages(session, Message.kind == MessageKind.DOCUMENT_ENDS)
    assert len(told) == 6


# --- leave ----------------------------------------------------------------


async def test_leave_is_asked_for_and_answered(
    own,
    hr,
    teacher,
    session,
    world,  # noqa: F811
    travel,
):
    asked = await teacher.post(
        "/my-work/leaves",
        json=days_off(date(2026, 12, 21), date(2026, 12, 25), reason="To'y"),
    )
    assert asked.status_code == 201, asked.text
    leave = asked.json()
    assert (leave["status"], leave["lessons"]) == ("asked", 0)
    await send_all()
    asked = await messages(session, Message.kind == MessageKind.LEAVE_ASKED)
    assert len(asked) == 2  # HR and the manager
    assert "21-dekabr – 25-dekabr. To'y" in asked[0].text

    # They cannot answer it themselves.
    path = f"/staff-leaves/{leave['id']}"
    yes = {"is_approved": True, "answer": "Yaxshi dam oling"}
    assert (await teacher.post(f"{path}/answer", json=yes)).status_code == 403
    answered = (await hr.post(f"{path}/answer", json=yes)).json()
    assert (answered["status"], answered["answer"]) == ("approved", "Yaxshi dam oling")
    assert (await teacher.get("/my-work")).json()["leaves"][0]["status"] == "approved"

    await send_all()
    assert not await messages(session, Message.kind == MessageKind.LEAVE_ANSWERED)
    travel(TODAY, time(12, 11))
    await send_all()
    await send_all()
    [answer] = await messages(session, Message.kind == MessageKind.LEAVE_ANSWERED)
    assert "tasdiqlandi" in answer.text and "Yaxshi dam oling" in answer.text

    # What has been answered is not taken back silently.
    taken = await teacher.delete(f"/my-work/leaves/{leave['id']}")
    assert taken.json()["code"] == "leave_answered"


async def test_days_off_do_not_overlap(own, hr, teacher):
    first = days_off(date(2026, 12, 21), date(2026, 12, 25))
    second = days_off(date(2026, 12, 25), date(2026, 12, 26), kind="sick")
    asked = (await teacher.post("/my-work/leaves", json=first)).json()
    again = await teacher.post("/my-work/leaves", json=second)
    assert again.json()["code"] == "leave_taken"
    assert (await teacher.delete(f"/my-work/leaves/{asked['id']}")).status_code == 204
    again = (await teacher.post("/my-work/leaves", json=second)).json()
    no = {"is_approved": False}
    await hr.post(f"/staff-leaves/{again['id']}/answer", json=no)
    body = {**second, "staff_id": own.ids["staff_id"]}
    written = (await hr.post("/staff-leaves", json=body)).json()
    assert written["status"] == "approved"  # the office itself has written it


async def test_wrong_days_off(own, hr, teacher):
    for first, last in (
        (date(2026, 12, 25), date(2026, 12, 21)),
        (date(2026, 12, 25), date(2028, 1, 1)),
    ):
        answer = await teacher.post("/my-work/leaves", json=days_off(first, last))
        assert answer.status_code == 422
    over = days_off(date(2026, 12, 1), date(2026, 12, 3))
    answer = await teacher.post("/my-work/leaves", json=over)
    assert answer.json()["code"] == "in_the_past"


async def test_nobody_answers_themselves_but_the_director(own, hr, ceo):
    body = days_off(date(2026, 12, 21), date(2026, 12, 25))
    for client, code in ((hr, 403), (ceo, 200)):
        leave = (await client.post("/my-work/leaves", json=body)).json()
        path = f"/staff-leaves/{leave['id']}/answer"
        answer = await client.post(path, json={"is_approved": True})
        assert answer.status_code == code, answer.text


async def test_somebody_gives_the_lessons_instead(office, own, ceo):
    group, colleague = own.ids["group_id"], own.staff[RoleCode.MANAGER]
    monday, wednesday = date(2026, 12, 21), date(2026, 12, 23)
    lessons = [await office.lesson(day) for day in (monday, wednesday)]
    # On Wednesday the colleague has a lesson of their own at that time.
    body = {
        "name": "Group B",
        "branch_id": own.ids["branch_id"],
        "course_id": own.ids["course_id"],
        "teacher_id": colleague,
    }
    other = (await ceo.post("/groups", json=body)).json()["id"]
    body = {
        "group_id": other,
        "starts_at": f"{wednesday}T10:00+05:00",
        "ends_at": f"{wednesday}T11:00+05:00",
    }
    assert (await ceo.post("/lessons", json=body)).status_code == 201

    body = days_off(monday, date(2026, 12, 25), staff_id=own.ids["staff_id"])
    leave = (await ceo.post("/staff-leaves", json=body)).json()
    planned = leave["lessons"]
    assert planned >= 2
    path = f"/staff-leaves/{leave['id']}/substitute"
    own_self = await ceo.post(path, json={"staff_id": own.ids["staff_id"]})
    assert own_self.json()["code"] == "own_substitute"
    result = (await ceo.post(path, json={"staff_id": colleague})).json()
    assert result == {"taken": planned - 1, "left": 1}
    who = [
        (await ceo.get(f"/lessons/{lesson}")).json()["substitute_teacher"]
        for lesson in lessons
    ]
    assert who[0]["id"] == colleague and who[1] is None
    assert group


# --- visits to lessons ----------------------------------------------------


async def test_visit_to_a_lesson(own, hr, ceo, teacher):
    lesson = own.ids["lesson_id"]
    body = {"lesson_id": lesson, "scores": SCORES, "advice": "Ko'proq gapirtiring"}
    made = await ceo.post("/observations", json=body)
    assert made.status_code == 201, made.text
    assert made.json()["average"] == "4.17"
    assert made.json()["member"]["id"] == own.ids["staff_id"]
    again = await ceo.post("/observations", json=body)
    assert again.json()["code"] == "already_exists"

    path = f"/observations/{made.json()['id']}"
    better = {"scores": {**SCORES, "engagement": 5}}
    assert (await hr.patch(path, json=better)).json()["code"] == "not_your_observation"
    assert (await ceo.patch(path, json=better)).json()["average"] == "4.50"
    seen = (await teacher.get("/my-work")).json()["observations"]
    assert [row["average"] for row in seen] == ["4.50", "4.00"]
    assert seen[0]["advice"] == "Ko'proq gapirtiring"
    assert (await hr.delete(path)).status_code == 403
    assert (await ceo.delete(path)).status_code == 204


@pytest.mark.parametrize(
    "scores", [{**SCORES, "result": 6}, {"result": 5}, {**SCORES, "luck": 5}]
)
async def test_all_parts_are_judged_from_1_to_5(own, ceo, scores):
    body = {"lesson_id": own.ids["lesson_id"], "scores": scores}
    assert (await ceo.post("/observations", json=body)).status_code == 422


async def test_lesson_that_has_not_begun_cannot_be_judged(office, ceo):
    lesson = await office.lesson(TODAY + timedelta(days=5))
    answer = await ceo.post(
        "/observations", json={"lesson_id": lesson, "scores": SCORES}
    )
    assert answer.json()["code"] == "nothing_to_observe"


# --- what has come of the work --------------------------------------------


async def values_of(client, staff_id: str, month="2026-12-01") -> dict[str, Decimal]:
    people = (await client.get(f"/kpi?month={month}")).json()["people"]
    alone = (await client.get(f"/kpi?month={month}&staff_id={staff_id}")).json()
    assert alone["people"] == [row for row in people if row["staff"]["id"] == staff_id]
    found = [row for row in people if row["staff"]["id"] == staff_id]
    values = found[0]["values"] if found else {}
    return {metric: Decimal(value) for metric, value in values.items()}


async def test_numbers_of_a_teacher(office, own, ceo, teacher, travel):
    staff_id = own.ids["staff_id"]
    # Two lessons are marked on their day, one is marked late.
    for day, status in ((7, "present"), (9, "absent")):
        travel(date(2026, 12, day), time(12))
        await office.mark(await office.lesson(date(2026, 12, day)), status)
    late = await office.lesson(date(2026, 12, 11))
    travel(date(2026, 12, 12), time(9))
    await office.mark(late, "late")
    travel(TODAY, time(8))
    await ceo.put(f"/lessons/{late}/homework", json={"text": "12-mashq"})

    lessons = (
        await ceo.get(
            f"/lessons?group_id={own.ids['group_id']}"
            "&day_from=2026-12-01&day_to=2026-12-15&limit=100"
        )
    ).json()["items"]
    over = len([row for row in lessons if row["status"] != "cancelled"])
    values = await values_of(ceo, staff_id)
    assert values["lessons"] == 3
    assert values["prompt"] == round(Decimal(200) / over)
    assert values["attendance"] == 67
    assert values["homework"] == 33
    assert values["exams"] == 80
    assert values["observation"] == 4
    assert values["kept"] == 100
    assert "leads_won" not in values

    # The same numbers on their own page, and goals that have been reached.
    goals = {"attendance": "60", "lessons": "10", "leads_won": "20"}
    assert (await ceo.put("/kpi/goals", json={"goals": goals})).status_code == 204
    mine = (await teacher.get("/my-work?month=2026-12-01")).json()["kpi"]
    [row] = mine["people"]
    assert {key: Decimal(value) for key, value in row["values"].items()} == values
    assert (row["met"], row["goals"]) == (1, 2)
    assert {key: Decimal(value) for key, value in mine["goals"].items()} == {
        key: Decimal(value) for key, value in goals.items()
    }


async def test_a_student_who_left_is_lost_by_the_teacher_of_that_day(office, own, ceo):
    staff_id, path = own.ids["staff_id"], f"/enrollments/{own.ids['enrollment_id']}"
    assert (await values_of(ceo, staff_id))["kept"] == 100
    await office.call("POST", f"{path}/leave", {"reason": "personal_reasons"})
    assert (await values_of(ceo, staff_id))["kept"] == 0
    # In November they were still here.
    assert (await values_of(ceo, staff_id, "2026-11-01"))["kept"] == 100


async def test_numbers_of_those_who_call(own, ceo, travel):
    marketing = own.staff[RoleCode.MARKETING]
    lead = {
        "source": "telegram",
        "branch_id": own.ids["branch_id"],
        "assigned_to_id": marketing,
    }
    ids = [
        (
            await ceo.post(
                "/leads",
                json={**lead, "phone_number": phone},
            )
        ).json()["id"]
        for phone in ("+998906660001", "+998906660002")
    ]
    body = {
        "kind": "call",
        "due_at": "2026-12-16T15:00+05:00",
        "assigned_to_id": marketing,
    }
    task = await ceo.post(f"/leads/{ids[0]}/tasks", json=body)
    assert task.status_code == 201, task.text
    values = await values_of(ceo, marketing)
    assert values["leads_won"] == 0
    assert "tasks_done" not in values  # today is not over yet
    done = await ceo.patch(f"/lead-tasks/{task.json()['id']}", json={"is_done": True})
    assert done.status_code == 200, done.text
    travel(TODAY + timedelta(days=1))
    # One of two: the task of the factory was not done.
    assert (await values_of(ceo, marketing))["tasks_done"] == 50


@pytest.mark.parametrize(
    "goals", [{"attendance": "101"}, {"observation": "6"}, {"luck": "5"}, {"kept": "0"}]
)
async def test_impossible_goals(ceo, goals):
    assert (await ceo.put("/kpi/goals", json={"goals": goals})).status_code == 422


async def test_who_may_see_numbers_of_others(own, log_in, teacher, hr):
    assert (await teacher.get("/kpi")).status_code == 403
    assert (await hr.get("/kpi")).status_code == 200
    # Managers see the people, but do not set the goals.
    admin = await log_in(own, RoleCode.ADMIN)
    assert (await admin.put("/kpi/goals", json={"goals": {}})).status_code == 403
