"""Nothing without a token, nothing from another centre, a permission on every route."""

import re
import uuid

import pytest
from sqlalchemy import Enum, text
from sqlalchemy.exc import DBAPIError
from sqlmodel import SQLModel, select

from apps.auth.tenancy import PermissionCheck, _everybody
from apps.branch.models import Branch
from apps.db.session import AsyncSessionLocal, Scope, enter_centre
from apps.family.access import get_family
from apps.student.models import Student
from apps.types import RoleCode
from tests import routes

WEEK = "2026-12-01"


async def failures(client, cases, expected):
    """All wrong answers at once, so that one run shows every broken route."""
    wrong = []
    for method, url in cases:
        response = await client.request(method, url)
        if response.status_code != expected:
            wrong.append((method, url, response.status_code, response.text[:200]))
    return wrong


async def test_every_route_requires_a_token(anonymous):
    closed = routes.PROTECTED + routes.FAMILY
    cases = [(m, routes.fill_with(p, uuid.uuid4())) for m, p in closed]
    assert not await failures(anonymous, cases, 401)


async def test_staff_and_families_have_different_tokens(ceo, own):
    """Also the director cannot pretend to be a parent."""
    cases = [(m, routes.fill(p, own.ids)) for m, p in routes.FAMILY]
    assert not await failures(ceo, cases, 401)


def test_every_route_says_who_may_use_it():
    """Either `can(...)` or `EVERYBODY`: forgetting both must not go unnoticed."""
    undecided = []
    for route in routes.ROUTES:
        calls = {d.call for d in route.dependant.dependencies}
        decided = _everybody in calls or any(
            isinstance(call, PermissionCheck) for call in calls
        )
        path = route.path.removeprefix(routes.API_PREFIX)
        is_public = {(method, path) for method in route.methods} <= routes.PUBLIC
        if not (decided or is_public or get_family in calls):
            undecided.append(route.path)
    assert not undecided


async def test_foreign_object_is_not_found(ceo, foreign):
    cases = [(m, routes.fill(p, foreign.ids)) for m, p in routes.WITH_ID]
    # Also without a body: the object is checked first.
    assert not await failures(ceo, cases, 404)


async def test_unknown_object_is_not_found(ceo):
    cases = [
        (m, routes.fill_with(p.replace("{day}", WEEK), uuid.uuid4()))
        for m, p in routes.WITH_ID
        if m in ("GET", "DELETE")
    ]
    assert not await failures(ceo, cases, 404)


async def test_malformed_id_is_rejected(ceo):
    cases = [(m, routes.fill_with(p, "abc")) for m, p in routes.WITH_ID]
    assert not await failures(ceo, cases, 422)


async def test_own_data_is_readable(ceo, own):
    cases = [(m, routes.fill(p, own.ids)) for m, p in routes.GET]
    assert not await failures(ceo, cases, 200)


async def test_lists_hide_foreign_rows(ceo, own, foreign):
    foreign_ids = {*foreign.ids.values(), *foreign.staff.values(), *foreign.stages}
    foreign_ids |= {*foreign.roles.values(), foreign.other_branch, foreign.centre_id}
    for path in routes.LISTS:
        response = await ceo.get(routes.fill(path, own.ids))
        assert response.status_code == 200, path
        found = [value for value in foreign_ids if value in response.text]
        assert not found, path


def bodies(own, other):
    """Valid requests in which exactly one reference belongs to another centre."""
    student = dict(first_name="New", last_name="Student")
    group = dict(
        name="New", branch_id=own.ids["branch_id"], course_id=own.ids["course_id"]
    )
    time = dict(weekday="sunday", start_time="11:00", end_time="12:00")
    lesson = dict(
        group_id=own.ids["group_id"],
        starts_at="2026-12-05T09:00+05:00",
        ends_at="2026-12-05T10:00+05:00",
    )
    payment = dict(student_id=own.ids["student_id"], amount="1000", method="cash")
    lead = dict(
        phone_number="+998901112233",
        source="telegram",
        branch_id=own.ids["branch_id"],
        allow_duplicate=True,
    )
    staff = dict(
        first_name="New",
        last_name="Person",
        phone_number="+998905554433",
        password="secret-password",
        role_ids=[own.roles[RoleCode.TEACHER]],
    )
    entry = dict(category="rent", amount="1", method="cash")
    branch, teacher = other.ids["branch_id"], other.ids["staff_id"]
    line = dict(kind="base", amount="5")
    advance = {"period": "2026-12-01", "amount": "5", "method": "cash"}
    group_path = f"/groups/{own.ids['group_id']}"
    staff_path = f"/staff/{own.ids['staff_id']}"
    return {
        "student.branch": ("POST", "/students", {**student, "branch_id": branch}),
        "room.branch": ("POST", "/rooms", {"name": "R2", "branch_id": branch}),
        "branch.manager": ("POST", "/branches", {"name": "B3", "manager_id": teacher}),
        "course.parent": (
            "POST",
            "/courses",
            {"name": "C", "parent_id": other.ids["course_id"]},
        ),
        "group.branch": ("POST", "/groups", {**group, "branch_id": branch}),
        "group.course": (
            "POST",
            "/groups",
            {**group, "course_id": other.ids["course_id"]},
        ),
        "group.teacher": ("POST", "/groups", {**group, "teacher_id": teacher}),
        "group.teacher.change": (
            "PUT",
            f"{group_path}/teacher",
            {"teacher_id": teacher},
        ),
        "time.room": (
            "POST",
            f"{group_path}/times",
            {**time, "room_id": other.ids["room_id"]},
        ),
        "enrollment.group": (
            "POST",
            "/enrollments",
            {"student_id": own.free_student, "group_id": other.ids["group_id"]},
        ),
        "enrollment.student": (
            "POST",
            "/enrollments",
            {"student_id": other.free_student, "group_id": own.ids["group_id"]},
        ),
        "lesson.group": (
            "POST",
            "/lessons",
            {**lesson, "group_id": other.ids["group_id"]},
        ),
        "lesson.teacher": ("POST", "/lessons", {**lesson, "teacher_id": teacher}),
        "lesson.room": (
            "POST",
            "/lessons",
            {**lesson, "room_id": other.ids["room_id"]},
        ),
        "payment.student": (
            "POST",
            "/payments",
            {**payment, "student_id": other.ids["student_id"]},
        ),
        "payment.branch": ("POST", "/payments", {**payment, "branch_id": branch}),
        "shift.branch": ("POST", "/cash-shifts", {"branch_id": branch}),
        "entry.branch": ("POST", "/cash-entries", {**entry, "branch_id": branch}),
        "entry.template": (
            "POST",
            "/cash-entries",
            {
                **entry,
                "branch_id": own.ids["branch_id"],
                "expense_template_id": other.ids["template_id"],
            },
        ),
        "template.branch": (
            "POST",
            "/expense-templates",
            {"name": "Rent", "amount": "1", "branch_id": branch},
        ),
        "payroll.staff": (
            "POST",
            "/payrolls",
            {"staff_id": teacher, "period": "2026-12-01", "lines": [line]},
        ),
        "cash.transfer_source": (
            "POST",
            "/cash-entries/transfer",
            {
                "source": {"branch_id": branch, "method": "terminal"},
                "target": {"branch_id": own.ids["branch_id"], "method": "transfer"},
                "amount": "5",
            },
        ),
        "cash.transfer_target": (
            "POST",
            "/cash-entries/transfer",
            {
                "source": {"branch_id": own.ids["branch_id"], "method": "terminal"},
                "target": {"branch_id": branch, "method": "transfer"},
                "amount": "5",
            },
        ),
        "budget.branch": (
            "PUT",
            "/finance/budget",
            {"month": "2026-12-01", "branch_id": branch, "lines": []},
        ),
        "payroll.count": (
            "POST",
            "/payrolls/count",
            {"staff_ids": [teacher], "period": "2026-12-01"},
        ),
        "payroll.advance": (
            "POST",
            "/payrolls/advances",
            {**advance, "staff_id": teacher, "branch_id": own.ids["branch_id"]},
        ),
        "payroll.advance_branch": (
            "POST",
            "/payrolls/advances",
            {**advance, "staff_id": own.ids["staff_id"], "branch_id": branch},
        ),
        "payroll.group": (
            "POST",
            "/payrolls",
            {
                "staff_id": own.ids["staff_id"],
                "period": "2026-12-01",
                "lines": [{**line, "group_id": other.ids["group_id"]}],
            },
        ),
        "salary_rule.group": (
            "POST",
            f"{staff_path}/salary-rules",
            {"kind": "fixed", "value": "5", "group_id": other.ids["group_id"]},
        ),
        "staff.role": (
            "POST",
            "/staff",
            {**staff, "role_ids": [other.roles[RoleCode.TEACHER]]},
        ),
        "staff.branch": ("POST", "/staff", {**staff, "branch_ids": [branch]}),
        "lead.branch": ("POST", "/leads", {**lead, "branch_id": branch}),
        "lead.course": (
            "POST",
            "/leads",
            {**lead, "course_id": other.ids["course_id"]},
        ),
        "lead.assigned": ("POST", "/leads", {**lead, "assigned_to_id": teacher}),
        "lead.stage": (
            "POST",
            f"/leads/{own.ids['lead_id']}/stage",
            {"stage_id": other.stages[1]},
        ),
    }


async def test_cannot_refer_to_foreign_objects(ceo, own, foreign):
    for case, (method, path, body) in bodies(own, foreign).items():
        response = await ceo.request(method, path, json=body)
        assert response.status_code == 404, (case, response.text)


async def test_same_requests_work_inside_the_own_centre(ceo, own):
    """The twin of the test above: proves that 404 came from the foreign id."""
    for number, (case, request) in enumerate(bodies(own, own).items()):
        method, path, body = request
        # With own ids some requests would create the same thing twice.
        if case.startswith("lesson"):
            body["starts_at"] = f"2026-11-{number:02}T09:00+05:00"
            body["ends_at"] = f"2026-11-{number:02}T10:00+05:00"
        if case.startswith("payroll"):
            body["period"] = f"20{number}-01-01"
        if case.startswith("staff"):
            body["phone_number"] = f"+9989055544{number}"
        if case == "enrollment.student":
            continue
        response = await ceo.request(method, path, json=body)
        assert response.status_code in (200, 201, 204), (case, response.text)


async def test_unknown_fields_are_rejected(ceo, own):
    body = {"name": "R2", "branch_id": own.ids["branch_id"], "centre_id": own.centre_id}
    assert (await ceo.post("/rooms", json=body)).status_code == 422


# --- the database itself --------------------------------------------------


async def test_every_table_is_protected(session):
    """A new table with `centre_id` needs a policy in its migration."""
    protected = set(
        await session.scalars(
            text(
                "SELECT c.relname FROM pg_class c JOIN pg_policy p ON p.polrelid = c.oid "
                "WHERE c.relrowsecurity"
            )
        )
    )
    expected = set(SQLModel.metadata.tables)
    assert expected - protected == set()


async def test_every_enum_value_is_allowed_by_the_database(session):
    """Alembic does not notice a value that was added to an enum only in Python."""
    rows = await session.execute(
        text(
            "SELECT conrelid::regclass::text, conname, pg_get_constraintdef(oid) "
            "FROM pg_constraint WHERE contype = 'c'"
        )
    )
    rules = {
        (table.strip('"'), name): set(re.findall(r"'([\w.]+)'", definition))
        for table, name, definition in rows
    }
    for table in SQLModel.metadata.tables.values():
        for column in table.columns:
            if isinstance(column.type, Enum):
                name = f"ck_{table.name}_{column.type.name}"
                assert rules[table.name, name] == set(column.type.enums), name


async def bound(world) -> AsyncSessionLocal:
    s = AsyncSessionLocal()
    await enter_centre(s, Scope(uuid.UUID(world.centre_id)))
    return s


async def test_forgotten_filter_does_not_leak(own, foreign):
    async with await bound(own) as s:
        for _ in range(2):  # also in the next transaction of the same session
            students = (await s.exec(select(Student))).all()
            assert {str(x.centre_id) for x in students} == {own.centre_id}
            await s.commit()


async def test_cannot_write_into_another_centre(own, foreign):
    async with await bound(own) as s:
        s.add(Branch(name="Trojan", centre_id=uuid.UUID(foreign.centre_id)))
        with pytest.raises(DBAPIError, match="row-level security"):
            await s.flush()


async def test_pooled_connection_forgets_the_centre(own, foreign):
    async with await bound(own) as s:
        await s.exec(select(Student))
    async with AsyncSessionLocal() as s:
        centres = {str(x.centre_id) for x in (await s.exec(select(Student))).all()}
    assert centres == {own.centre_id, foreign.centre_id}


@pytest.mark.parametrize(
    "table", ["ledger_entry", "cash_entry", "audit_log", "coin_entry"]
)
@pytest.mark.parametrize("change", ["UPDATE {} SET centre_id = NULL", "DELETE FROM {}"])
async def test_logs_are_append_only(ceo, own, session, table, change):
    await ceo.patch(f"/rooms/{own.ids['room_id']}", json={"name": "Audited"})
    await ceo.patch("/centre/settings", json={"coins_per_lesson": 5})
    gift = {"student_ids": [own.ids["student_id"]], "amount": 5, "reason": "Test"}
    assert (await ceo.post("/coins", json=gift)).status_code == 204
    with pytest.raises(DBAPIError, match="append-only"):
        await session.execute(text(change.format(table)))


async def test_payment_amount_cannot_be_changed(own):
    async with await bound(own) as s:
        with pytest.raises(DBAPIError, match="permission denied"):
            await s.execute(text("UPDATE payment SET amount = 1"))


# --- branches and own groups ----------------------------------------------


async def test_person_sees_only_their_branches(ceo, own, log_in):
    admin_id = own.staff[RoleCode.ADMIN]
    body = {"branch_ids": [own.other_branch]}
    assert (await ceo.patch(f"/staff/{admin_id}", json=body)).status_code == 200

    admin = await log_in(own, RoleCode.ADMIN)
    for path in (
        "/students",
        "/groups",
        "/lessons",
        "/payments",
        "/leads",
        "/enrollments",
    ):
        assert (await admin.get(path)).json()["total"] == 0, path
    for key in ("student_id", "group_id", "lesson_id", "enrollment_id", "lead_id"):
        path = f"/{key.removesuffix('_id')}s/{own.ids[key]}"
        assert (await admin.get(path)).status_code == 404, path
    assert [b["name"] for b in (await admin.get("/branches")).json()["items"]] == [
        "Second"
    ]

    student = dict(
        first_name="New", last_name="Student", branch_id=own.ids["branch_id"]
    )
    assert (await admin.post("/students", json=student)).status_code == 404
    student["branch_id"] = own.other_branch
    assert (await admin.post("/students", json=student)).status_code == 201


async def test_teacher_sees_only_their_groups(ceo, own, log_in):
    body = dict(
        name="Other", branch_id=own.ids["branch_id"], course_id=own.ids["course_id"]
    )
    other = (await ceo.post("/groups", json=body)).json()["id"]
    enrollment = {"student_id": own.free_student, "group_id": other}
    await ceo.post("/enrollments", json=enrollment)

    teacher = await log_in(own, RoleCode.TEACHER)
    groups = (await teacher.get("/groups")).json()["items"]
    assert [g["id"] for g in groups] == [own.ids["group_id"]]
    students = (await teacher.get("/students")).json()["items"]
    assert [s["id"] for s in students] == [own.ids["student_id"]]
    assert students[0]["balance"] is None  # money is not the teacher's business
    assert (await teacher.get(f"/groups/{other}")).status_code == 404
    assert (await teacher.get(f"/students/{own.free_student}")).status_code == 404

    await ceo.put(f"/groups/{other}/teacher", json={"teacher_id": own.ids["staff_id"]})
    assert (await teacher.get("/groups")).json()["total"] == 2


async def test_substitute_teacher_can_mark_the_lesson(ceo, own, log_in):
    body = dict(
        first_name="Sub",
        last_name="Teacher",
        phone_number="+998905554433",
        username="own-sub",
        password="password",
        role_ids=[own.roles[RoleCode.TEACHER]],
    )
    substitute = (await ceo.post("/staff", json=body)).json()["id"]
    lesson = f"/lessons/{own.ids['lesson_id']}"

    class Sub:
        value = "sub"

    client = await log_in(own, Sub)
    assert (await client.get(lesson)).status_code == 404
    await ceo.patch(lesson, json={"substitute_teacher_id": substitute})
    marks = [{"student_id": own.ids["student_id"], "status": "present"}]
    response = await client.put(f"{lesson}/attendance", json={"marks": marks})
    assert response.status_code == 200, response.text
