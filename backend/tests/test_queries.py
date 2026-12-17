"""How many SQL statements one request costs. The number must not grow with the rows.

Two statements belong to every request: who is asking, and binding the session to
the centre. A list adds two more: the total and the rows.
"""

from contextlib import contextmanager

import pytest
from sqlalchemy import event

from apps.db.session import engine
from tests import routes

# Roadmap, section 3.5.
LIST = 4
LONGER = {
    "/analytics/forecast": 14,  # two months: lessons, times, holidays; the past ones
    "/analytics/marketing": 10,  # adverts, sources, newcomers, how long people stay
    "/analytics/risks": 11,  # every fact about students, who was called, the check
    "/analytics/students": 7,  # months, cohorts, the money
    "/reports/month": 25,  # /finance/profit, /finance/groups, people, adverts
    "/auth/me": 5,  # the rules, the telephone, the other centres
    "/calls": 7,  # whose numbers: students, leads, staff
    "/phone-line": 5,  # the last call, who has a telephone
    "/audit-log": 5,  # and the names of everything it mentions
    "/payrolls": 5,  # lines
    "/dashboard/overview": 8,  # money, attendance, branches, numbers, who is missing
    "/expense-templates": 5,  # when each of them was paid
    "/finance/profit": 18,  # six months: lessons, the cash book, pay, the plan
    "/finance/groups": 18,  # the same for one month, and the lessons that were held
    "/kpi": 11,  # seven counts, the goals, the people
    "/my-work": 16,  # the same for one person, leave, papers, visits to lessons
    "/staff-leaves": 5,  # and the lessons that need a substitute
    "/my-pay": 14,  # the rules, the lessons, who came, the prices, what is paid
    "/student-map": 5,  # the branches, how many there are, the homes
    "/campaigns": 5,  # and the address of the public page
    "/staff": 6,  # roles and branches
    "/leads/funnel": 5,  # stages, where the leads are, how far they have got
    "/timetable/free": 5,  # the branch, what is busy, rooms
    "/imports/template": 5,  # branches, groups, custom fields
}
PAGES = {
    "/groups/{group_id}": 8,
    "/groups/{group_id}/journal": 6,
    "/lessons/{lesson_id}": 7,  # and who has come, says the entrance
    "/students/{student_id}": 7,  # parents, and who has brought whom
    "/payrolls/details/{staff_id}": 15,  # as /my-pay, and the person
}
# With the page that is shown afterwards. Two of them are for the webhook of this centre.
ATTENDANCE = 27


@contextmanager
def counted():
    statements = []

    def remember(connection, cursor, statement, *args):
        statements.append(statement)

    event.listen(engine.sync_engine, "before_cursor_execute", remember)
    yield statements
    event.remove(engine.sync_engine, "before_cursor_execute", remember)


async def cost(call) -> list[str]:
    with counted() as statements:
        response = await call
    assert response.status_code == 200, response.text
    return statements


async def fill(ceo, own, number: int) -> list[str]:
    """More students in the same group, more lessons, leads and people."""
    students = []
    for index in range(number):
        student = {
            "first_name": f"Student{index}",
            "last_name": "New",
            "branch_id": own.ids["branch_id"],
        }
        students.append((await ceo.post("/students", json=student)).json()["id"])
        place = {"student_id": students[-1], "group_id": own.ids["group_id"]}
        place["joined_on"] = "2026-09-01"
        assert (await ceo.post("/enrollments", json=place)).status_code == 201
        person = {
            "first_name": f"Person{index}",
            "last_name": "New",
            "phone_number": f"+99890555{index:04}",
            "password": "password",
            "role_ids": [own.roles["admin"]],
        }
        assert (await ceo.post("/staff", json=person)).status_code == 201
        lead = {
            "phone_number": f"+99890666{index:04}",
            "source": "telegram",
            "branch_id": own.ids["branch_id"],
        }
        assert (await ceo.post("/leads", json=lead)).status_code == 201
        group = {
            "name": f"Group {index}",
            "branch_id": own.ids["branch_id"],
            "course_id": own.ids["course_id"],
            "teacher_id": own.ids["staff_id"],
        }
        assert (await ceo.post("/groups", json=group)).status_code == 201
        lesson = {
            "group_id": own.ids["group_id"],
            "starts_at": f"2026-12-0{index + 3}T09:00+05:00",
            "ends_at": f"2026-12-0{index + 3}T10:30+05:00",
        }
        assert (await ceo.post("/lessons", json=lesson)).status_code == 201
    return students


async def test_reading_does_not_depend_on_the_number_of_rows(ceo, own):
    paths = [routes.fill(path, own.ids) for _, path in routes.GET]
    before = {path: len(await cost(ceo.get(path))) for path in paths}
    await fill(ceo, own, 5)
    after = {path: len(await cost(ceo.get(path))) for path in paths}
    grown = {p: (before[p], after[p]) for p in paths if after[p] > before[p]}
    assert not grown


@pytest.mark.parametrize("path", routes.LISTS)
async def test_lists_are_cheap(ceo, own, path):
    statements = await cost(ceo.get(routes.fill(path, own.ids)))
    assert len(statements) <= LONGER.get(path, LIST), "\n\n".join(statements)


@pytest.mark.parametrize("path, limit", PAGES.items())
async def test_pages_are_cheap(ceo, own, path, limit):
    statements = await cost(ceo.get(routes.fill(path, own.ids)))
    assert len(statements) <= limit, "\n\n".join(statements)


async def test_debts_in_parts_are_read_together(ceo, own):
    """The plans, their parts, the sums of the ledger and the rules of the centre."""
    debt = {"kind": "adjustment", "amount": "-900000", "description": "Eski qarz"}
    part = {"due_on": "2026-12-20", "amount": "100000"}

    async def agree(student: str) -> None:
        path = f"/students/{student}"
        assert (await ceo.post(f"{path}/ledger", json=debt)).status_code == 201
        answer = await ceo.put(f"{path}/instalments", json={"parts": [part]})
        assert answer.status_code == 200, answer.text

    await agree(own.ids["student_id"])
    one = await cost(ceo.get("/students?debtors=true"))
    for student in await fill(ceo, own, 5):
        await agree(student)
    many = await cost(ceo.get("/students?debtors=true"))
    assert len(many) == len(one) <= LIST + 4, "\n\n".join(many)


async def test_attendance_is_saved_in_bulk(ceo, own):
    """It used to be 89 statements for one student and 1423 for twenty."""
    students = [own.ids["student_id"], *await fill(ceo, own, 6)]
    path = f"/lessons/{own.ids['lesson_id']}/attendance"

    async def save(ids: list[str], status: str) -> list[str]:
        marks = [{"student_id": x, "status": status} for x in ids]
        return await cost(ceo.put(path, json={"marks": marks}))

    one = await save(students[:1], "present")
    many = await save(students, "present")
    again = await save(students, "excused")
    assert max(len(one), len(many), len(again)) <= ATTENDANCE, "\n\n".join(again)
    assert len(many) <= len(one) + 1
