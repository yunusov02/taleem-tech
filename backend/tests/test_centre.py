"""Students, staff, groups, leads, settings, and the rules between them."""

import re
import uuid
from datetime import date, datetime, timezone

import httpx
import pytest
from sqlalchemy import text
from sqlmodel import SQLModel, func, select

from apps.auth.models import Membership, Role
from apps.centre.models import Centre
from apps.enrollment.models import Enrollment
from apps.student.models import Guardian, Student
from apps.types import RoleCode
from main import app


async def ok(call):
    response = await call
    assert response.status_code in (200, 201, 204), response.text
    return response.json() if response.content else None


async def status(call) -> int:
    return (await call).status_code


# --- students -------------------------------------------------------------


def new_student(own, **extra) -> dict:
    student = dict(first_name="Aziza", last_name="Karimova")
    return {**student, "branch_id": own.ids["branch_id"], **extra}


async def test_student_with_guardian(ceo, own, session):
    """The guardian in the factory has the same phone number: one more child."""
    guardian = {"full_name": "V. Valiyev", "phone_number": "90 777 88 99"}
    guardian |= {"relation": "father", "is_primary": True}
    body = new_student(own, guardians=[guardian], phone_number="901234567")
    student = await ok(ceo.post("/students", json=body))
    assert student["phone_number"] == "+998901234567"
    assert student["guardians"][0]["id"] == own.ids["guardian_id"]
    assert (await session.exec(select(func.count(Guardian.id)))).one() == 1

    path = f"/students/{student['id']}/guardians"
    assert await status(ceo.post(path, json=guardian)) == 409
    mother = {
        "full_name": "Mother",
        "phone_number": "+998901110000",
        "is_primary": True,
    }
    rows = await ok(ceo.post(path, json=mother))
    assert [(g["full_name"], g["is_primary"]) for g in rows] == [
        ("Mother", True),
        ("Valijon", False),
    ]
    father = f"{path}/{own.ids['guardian_id']}"
    fixed = {"full_name": "Valijon aka", "is_primary": True}
    rows = await ok(ceo.patch(father, json=fixed))
    assert [(g["full_name"], g["is_primary"]) for g in rows] == [
        ("Valijon aka", True),
        ("Mother", False),
    ]
    taken = {"phone_number": mother["phone_number"]}
    assert await status(ceo.patch(father, json=taken)) == 409
    await ok(ceo.delete(father))
    assert await status(ceo.delete(f"{path}/{own.ids['guardian_id']}")) == 404


async def test_search_finds_names_phones_and_codes(ceo, own):
    student = await ok(ceo.get(f"/students/{own.ids['student_id']}"))
    for q in ("ali val", "VALIYEV ALI", "1112233", student["code"]):
        page = await ok(ceo.get("/students", params={"q": q}))
        assert own.ids["student_id"] in [s["id"] for s in page["items"]], q
    for q in ("%", "_", "nobody"):
        assert (await ok(ceo.get("/students", params={"q": q})))["total"] == 0


async def test_pages(ceo, own):
    for number in range(5):
        await ok(ceo.post("/students", json=new_student(own, last_name=f"N{number}")))
    seen = []
    for skip in range(0, 8, 3):
        page = await ok(ceo.get("/students", params={"skip": skip, "limit": 3}))
        assert page["total"] == 7
        seen += [s["id"] for s in page["items"]]
    assert len(seen) == len(set(seen)) == 7


async def test_student_is_deleted_only_when_nothing_is_open(ceo, own, session):
    in_group = f"/students/{own.ids['student_id']}"
    with_balance = f"/students/{own.free_student}"
    assert await status(ceo.delete(in_group)) == 409
    assert await status(ceo.delete(with_balance)) == 409

    await ok(ceo.post(f"/enrollments/{own.ids['enrollment_id']}/leave", json={}))
    await ok(ceo.delete(in_group))
    assert await status(ceo.get(in_group)) == 404
    statement = select(Student).where(Student.id == uuid.UUID(own.ids["student_id"]))
    assert (await session.exec(statement)).first() is None
    kept = await session.exec(statement.execution_options(include_deleted=True))
    assert kept.one().deleted_at is not None


async def test_custom_fields(ceo, own):
    """A centre adds its own fields to the card of a student."""
    size = dict(entity="student", key="size", label="Futbolka", type="select")
    assert await status(ceo.post("/custom-fields", json=size)) == 422
    field = await ok(ceo.post("/custom-fields", json={**size, "options": ["S", "M"]}))
    assert (
        await status(ceo.post("/custom-fields", json={**size, "options": ["S"]})) == 409
    )

    def create(**values):
        return ceo.post("/students", json=new_student(own, custom_values=values))

    student = await ok(create(school="12-maktab", size="M"))
    assert student["custom_values"] == {"school": "12-maktab", "size": "M"}
    assert await status(create(size="XXL")) == 400
    assert await status(create(school=12)) == 400
    assert await status(create(unknown="x")) == 400

    await ok(ceo.patch(f"/custom-fields/{field['id']}", json={"is_required": True}))
    assert await status(create(school="12")) == 400
    await ok(ceo.delete(f"/custom-fields/{field['id']}"))
    await ok(create(school="12"))


# --- groups ---------------------------------------------------------------


def new_group(own, **extra) -> dict:
    group = dict(name="B", branch_id=own.ids["branch_id"])
    return {**group, "name": "Group B", "course_id": own.ids["course_id"], **extra}


def slot(weekday="monday", start="09:30", end="11:00", room=None) -> dict:
    return dict(weekday=weekday, start_time=start, end_time=end, room_id=room)


async def test_group_takes_the_price_of_the_course(ceo, own):
    group = await ok(ceo.post("/groups", json=new_group(own)))
    assert (float(group["price"]), group["price_type"]) == (600_000, "monthly")
    await ok(ceo.patch(f"/courses/{own.ids['course_id']}", json={"price": "1"}))
    group = await ok(ceo.get(f"/groups/{group['id']}"))
    assert float(group["price"]) == 600_000  # the agreement with the group stays


async def test_room_is_not_used_twice(ceo, own):
    room = own.ids["room_id"]

    def create(time):
        return ceo.post("/groups", json=new_group(own, times=[time]))

    assert await status(create(slot(room=room))) == 409
    assert await status(create(slot())) == 201  # no room, no conflict
    assert await status(create(slot(start="10:30", room=room))) == 201  # right after
    assert await status(create(slot("sunday", "11:00", "09:00"))) == 422


async def test_group_is_not_in_two_places(ceo, own):
    path = f"/groups/{own.ids['group_id']}/times"
    assert await status(ceo.post(path, json=slot())) == 409
    assert await status(ceo.post(path, json=slot("sunday"))) == 201


async def test_changed_time_keeps_the_history(ceo, own, travel):
    path = f"/group-times/{own.ids['group_time_id']}"
    await ok(ceo.patch(path, json={"start_time": "14:00", "end_time": "15:30"}))
    timetable = await ok(ceo.get("/timetable"))
    mondays = [row for row in timetable if row["weekday"] == "monday"]
    assert [row["start_time"] for row in mondays] == ["14:00:00"]


async def test_teacher_history(ceo, own, travel):
    admin = own.staff[RoleCode.ADMIN]
    group = f"/groups/{own.ids['group_id']}"
    planned = dict(group_id=own.ids["group_id"], starts_at="2026-12-18T09:00+05:00")
    planned = await ok(
        ceo.post("/lessons", json={**planned, "ends_at": "2026-12-18T10:30+05:00"})
    )
    await ok(ceo.put(f"{group}/teacher", json={"teacher_id": admin}))
    assert (await ok(ceo.get(group)))["teacher"]["id"] == admin
    lessons = [own.ids["lesson_id"], planned["id"]]
    teachers = [(await ok(ceo.get(f"/lessons/{x}")))["teacher"]["id"] for x in lessons]
    assert teachers == [own.staff[RoleCode.TEACHER], admin]
    assert len(await ok(ceo.get(f"{group}/teachers"))) == 2


async def test_enrollment_rules(ceo, own):
    body = {"student_id": own.ids["student_id"], "group_id": own.ids["group_id"]}
    assert await status(ceo.post("/enrollments", json=body)) == 409
    path = f"/enrollments/{own.ids['enrollment_id']}"
    await ok(ceo.post(f"{path}/freeze", json={"starts_on": "2026-12-01"}))
    lesson = f"/lessons/{own.ids['lesson_id']}"
    assert (await ok(ceo.get(lesson)))["roster"] == []
    await ok(ceo.post(f"{path}/leave", json={"left_on": "2026-12-10"}))
    assert await status(ceo.post(f"{path}/unfreeze")) == 409
    assert (
        await status(ceo.post("/enrollments", json={**body, "joined_on": "2026-12-09"}))
        == 409
    )
    await ok(ceo.post("/enrollments", json=body))  # came back later
    assert await status(ceo.delete(f"/groups/{own.ids['group_id']}")) == 409
    closed = {"status": "completed"}  # closing is an action of its own
    assert await status(ceo.patch(f"/groups/{own.ids['group_id']}", json=closed)) == 422


async def test_special_price_needs_a_permission(own, log_in):
    admin = await log_in(own, RoleCode.ADMIN)
    body = {"student_id": own.free_student, "group_id": own.ids["group_id"]}
    assert await status(admin.post("/enrollments", json={**body, "price": "1"})) == 403
    enrollment = await ok(admin.post("/enrollments", json=body))
    path = f"/enrollments/{enrollment['id']}"
    assert await status(admin.patch(path, json={"price": "1"})) == 403
    assert await status(admin.post(f"{path}/freeze", json={})) == 200


async def test_journal(ceo, own):
    marks = [{"student_id": own.ids["student_id"], "status": "late", "note": "bus"}]
    lesson = f"/lessons/{own.ids['lesson_id']}/attendance"
    await ok(ceo.put(lesson, json={"marks": marks}))
    path = f"/groups/{own.ids['group_id']}/journal"
    journal = await ok(ceo.get(path, params={"month": "2026-12-01"}))
    assert [s["id"] for s in journal["students"]] == [own.ids["student_id"]]
    assert journal["lessons"][0]["attendance"][0]["status"] == "late"
    page = await ok(ceo.get(f"/students/{own.ids['student_id']}/attendance"))
    assert [(r["status"], r["note"]) for r in page["items"]] == [("late", "bus")]


# --- staff ----------------------------------------------------------------


def new_staff(own, **extra) -> dict:
    person = dict(first_name="New", last_name="Person", phone_number="+998905554433")
    person |= {"password": "secret-password", "role_ids": [own.roles[RoleCode.TEACHER]]}
    return {**person, **extra}


async def test_hired_dismissed_and_hired_again(ceo, own, anonymous):
    person = await ok(ceo.post("/staff", json=new_staff(own, username="newbie")))
    assert person["branch_ids"] is None and "password" not in str(person)
    assert await status(ceo.post("/staff", json=new_staff(own))) == 409

    form = {"username": "newbie", "password": "secret-password"}
    assert await status(anonymous.post("/auth/token", data=form)) == 200
    await ok(ceo.delete(f"/staff/{person['id']}"))
    assert await status(anonymous.post("/auth/token", data=form)) == 403

    body = {"phone_number": "+998905554433", "role_ids": [own.roles[RoleCode.HR]]}
    again = await ok(ceo.post("/staff/existing", json=body))
    assert again["id"] != person["id"] and again["user_id"] == person["user_id"]
    assert await status(anonymous.post("/auth/token", data=form)) == 200
    unknown = {**body, "phone_number": "+998905550000"}
    assert await status(ceo.post("/staff/existing", json=unknown)) == 404


async def test_teacher_of_a_group_is_not_deleted(ceo, own):
    teacher = f"/staff/{own.ids['staff_id']}"
    assert await status(ceo.delete(teacher)) == 409
    other = {"teacher_id": own.staff[RoleCode.ADMIN]}
    await ok(ceo.put(f"/groups/{own.ids['group_id']}/teacher", json=other))
    await ok(ceo.delete(teacher))
    lesson = await ok(ceo.get(f"/lessons/{own.ids['lesson_id']}"))
    assert lesson["teacher"]["name"]  # history still shows who held it


async def test_work_hours_and_attendance(ceo, own):
    path = f"/staff/{own.ids['staff_id']}"
    day = dict(weekday="friday", start_time="09:00", end_time="18:00")
    twice = {"days": [day, day]}
    assert await status(ceo.put(f"{path}/work-hours", json=twice)) == 422
    for days in ([day, {**day, "weekday": "monday"}], [day]):
        rows = await ok(ceo.put(f"{path}/work-hours", json={"days": days}))
        assert len(rows) == len(days)

    body = {"status": "late", "check_in": "09:20", "check_out": "18:00"}
    row = await ok(ceo.put(f"{path}/attendance/2026-12-15", json=body))
    assert row["staff_id"] == own.ids["staff_id"]
    check_in = datetime.fromisoformat(row["check_in"]).astimezone(timezone.utc)
    assert check_in == datetime(2026, 12, 15, 4, 20, tzinfo=timezone.utc)
    page = await ok(ceo.get("/staff-attendance"))
    assert (page["total"], page["items"][0]["status"]) == (1, "late")
    await ok(ceo.delete(f"{path}/attendance/2026-12-15"))


async def test_branch_manager_stays_inside_the_branch(ceo, own, log_in):
    body = {"branch_ids": [own.ids["branch_id"]]}
    await ok(ceo.patch(f"/staff/{own.staff[RoleCode.HR]}", json=body))
    hr = await log_in(own, RoleCode.HR)
    assert await status(hr.post("/staff", json=new_staff(own))) == 403
    other = new_staff(own, branch_ids=[own.other_branch])
    assert await status(hr.post("/staff", json=other)) == 404
    await ok(hr.post("/staff", json=new_staff(own, **body)))


# --- leads ----------------------------------------------------------------


async def test_lead_moves_through_the_funnel(ceo, own):
    body = {"phone_number": "901112244", "branch_id": own.ids["branch_id"]}
    lead = await ok(ceo.post("/leads", json={**body, "source": "telegram"}))
    assert lead["stage"]["id"] == own.stages[0]
    path = f"/leads/{lead['id']}"
    await ok(ceo.post(f"{path}/stage", json={"stage_id": own.stages[2]}))

    funnel = await ok(ceo.get("/leads/funnel"))
    assert [row["reached"] for row in funnel] == [2, 1, 1, 0, 0, 0]
    assert [row["now"] for row in funnel] == [1, 0, 1, 0, 0, 0]

    lost = {"stage_id": own.stages[5]}
    assert await status(ceo.post(f"{path}/stage", json=lost)) == 400
    lead = await ok(ceo.post(f"{path}/stage", json={**lost, "lost_reason": "price"}))
    assert lead["lost_reason"] == "price"
    funnel = await ok(ceo.get("/leads/funnel"))
    assert [row["reached"] for row in funnel] == [2, 1, 1, 0, 0, 1]
    assert len(await ok(ceo.get(f"{path}/history"))) == 3

    lead = await ok(ceo.post(f"{path}/stage", json={"stage_id": own.stages[1]}))
    assert lead["lost_reason"] is None


# --- audit log ------------------------------------------------------------


async def test_audit_log(ceo, own):
    async def log(entity):
        return (await ok(ceo.get("/audit-log", params={"entity": entity})))["items"]

    room = f"/rooms/{own.ids['room_id']}"
    await ok(ceo.patch(room, json={"name": "Room 2"}))
    [change, *_] = await log("room")
    assert (change["old"], change["new"]) == ({"name": "Room 1"}, {"name": "Room 2"})
    assert change["membership_id"] == own.staff[RoleCode.CEO]
    assert (change["action"], change["roles"]) == ("update", "Direktor")
    assert (change["name"], change["staff_name"]) == ("Room 2", "Ceo Own")

    await ok(ceo.delete(f"/leads/{own.ids['lead_id']}"))
    assert (await log("lead"))[0]["action"] == "delete"

    await ok(ceo.patch("/centre/settings", json={"payment_due_day": 10}))
    change = (await log("centre_settings"))[0]
    assert (change["old"], change["new"]) == (
        {"payment_due_day": 5},
        {"payment_due_day": 10},
    )

    teacher = f"/staff/{own.ids['staff_id']}"
    await ok(ceo.patch(teacher, json={"role_ids": [own.roles[RoleCode.ADMIN]]}))
    change = (await log("membership"))[0]
    assert change["old"] == {"roles": ["O'qituvchi"]}
    assert change["new"] == {"roles": ["Administrator"]}

    await ok(ceo.post("/staff", json=new_staff(own)))
    created = (await log("users"))[0]
    assert created["new"]["password_hash"] == "***"

    mark = {"marks": [{"student_id": own.ids["student_id"], "status": "present"}]}
    lesson = f"/lessons/{own.ids['lesson_id']}/attendance"
    await ok(ceo.put(lesson, json=mark))
    mark["marks"][0]["status"] = "excused"
    await ok(ceo.put(lesson, json=mark))
    assert (await log("lesson_attendance"))[0]["old"]["status"] == "present"

    body = {"student_id": own.free_student, "group_id": own.ids["group_id"]}
    await ok(ceo.post("/enrollments", json=body))
    created = (await log("enrollment"))[0]
    assert created["name"] == "Vali Aliyev, Group A"
    assert created["names"][created["new"]["group_id"]] == "Group A"
    today = await ok(ceo.get("/audit-log", params={"day_from": "2026-12-16"}))
    assert today["total"] > 0
    later = {"day_from": "2026-12-17", "day_to": "2026-12-31"}
    assert (await ok(ceo.get("/audit-log", params=later)))["total"] == 0


async def test_failed_request_leaves_no_trace(ceo, own):
    before = await ok(ceo.get("/audit-log"))
    body = dict(entity="student", key="school", label="Again", type="text")
    assert await status(ceo.post("/custom-fields", json=body)) == 409
    assert await ok(ceo.get("/audit-log")) == before


# --- bad input ------------------------------------------------------------


def _bodies(schema: dict, definitions: dict):
    """For every field: null, and a string that is far too long."""
    for name in schema.get("properties", {}):
        yield {name: None}
        yield {name: "x" * 100_000}


async def test_strange_input_never_breaks_the_server(ceo, own):
    from tests import routes

    api = app.openapi()
    schemas = api["components"]["schemas"]
    broken = []
    for path, methods in api["paths"].items():
        for method, operation in methods.items():
            content = operation.get("requestBody", {}).get("content", {})
            if method != "patch" or "application/json" not in content:
                continue
            reference = content["application/json"]["schema"]["$ref"].split("/")[-1]
            url = routes.fill(path.removeprefix(routes.API_PREFIX), own.ids)
            for body in _bodies(schemas[reference], schemas):
                response = await ceo.patch(url, json=body)
                if response.status_code >= 500:
                    broken.append((url, str(body)[:60]))
    assert not broken


# --- platform owner -------------------------------------------------------


@pytest.fixture
async def admin(clean):
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(
        transport=transport, base_url="https://localhost", follow_redirects=True
    ) as client:
        yield client


async def test_admin_page_needs_the_password(admin):
    assert "/admin/login" in str((await admin.get("/admin/centre/list")).url)
    wrong = {"username": "platform-admin", "password": "wrong"}
    assert (await admin.post("/admin/login", data=wrong)).status_code == 400


async def test_admin_creates_a_centre_with_its_director(admin, session, anonymous):
    form = {"username": "platform-admin", "password": "platform-admin-password"}
    assert (await admin.post("/admin/login", data=form)).status_code == 200
    page = await admin.get("/admin/centre/create")
    assert "owner_phone_number" in page.text

    centre = {
        "name": "Yangi markaz",
        "phone": "",
        "description": "",
        "owner_first_name": "Bosh",
        "owner_last_name": "Direktor",
        "owner_phone_number": "123",
        "owner_username": "",
        "owner_password": "long-enough",
    }
    failed = await admin.post("/admin/centre/create", data=centre)
    assert "Not a valid phone number" in failed.text
    assert (await session.exec(select(func.count(Centre.id)))).one() == 0

    centre["owner_phone_number"] = "90 123 45 67"
    created = await admin.post("/admin/centre/create", data=centre)
    assert created.status_code == 200, created.text
    assert (await session.exec(select(func.count(Role.id)))).one() == len(RoleCode)

    login = {"username": "901234567", "password": "long-enough"}
    token = (await anonymous.post("/auth/token", data=login)).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    assert (await anonymous.get("/staff", headers=headers)).json()["total"] == 1

    [centre_id] = (await session.exec(select(Centre.id))).all()
    edit = await admin.get(f"/admin/centre/edit/{centre_id}")
    assert edit.status_code == 200 and "owner_password" not in edit.text
    data = {"name": "Yangi nom", "phone": "", "description": ""}  # is_active unchecked
    assert (
        await admin.post(f"/admin/centre/edit/{centre_id}", data=data)
    ).status_code == 200
    assert (await anonymous.get("/auth/me", headers=headers)).status_code == 401


async def test_admin_resets_a_password(admin, own, anonymous, session):
    form = {"username": "platform-admin", "password": "platform-admin-password"}
    await admin.post("/admin/login", data=form)
    statement = select(Membership.user_id).where(
        Membership.id == uuid.UUID(own.staff[RoleCode.TEACHER])
    )
    url = f"/admin/user/edit/{(await session.exec(statement)).one()}"
    page = await admin.get(url)
    assert page.status_code == 200 and "$2b$" not in page.text

    fields = {"first_name": "T", "last_name": "T", "username": "own-teacher"}
    phone = re.search(r'name="phone_number"[^>]*value="([^"]+)"', page.text)[1]
    fields |= {"phone_number": phone, "is_active": "y", "save": "Save"}
    for new, works in (("", "password"), ("another-one", "another-one")):
        saved = await admin.post(url, data={**fields, "password_hash": new})
        assert saved.status_code == 200, saved.text
        login = {"username": "own-teacher", "password": works}
        assert await status(anonymous.post("/auth/token", data=login)) == 200


# --- the schema -----------------------------------------------------------


def test_every_foreign_key_has_an_index():
    missing = []
    for table in SQLModel.metadata.tables.values():
        leading = {index.columns[0].name for index in table.indexes}
        leading |= {c.columns[0].name for c in table.constraints if len(c.columns)}
        for key in table.foreign_keys:
            column = key.parent.name
            indexed = any(i.columns[0].name == column for i in table.indexes)
            unique = any(
                list(c.columns)[0].name == column
                for c in table.constraints
                if c.__visit_name__ in ("unique_constraint", "primary_key_constraint")
                and len(c.columns)
            )
            if not (indexed or unique):
                missing.append(f"{table.name}.{column}")
    assert not missing


async def test_money_and_time_have_exact_types(session):
    """M6: NUMERIC(14,2) for money, timestamptz for moments. Scores are not money."""
    rows = await session.execute(
        text(
            "SELECT table_name, column_name, data_type, numeric_precision, numeric_scale "
            "FROM information_schema.columns WHERE table_schema = 'public' AND data_type "
            "IN ('numeric', 'timestamp without time zone', 'real')"
        )
    )
    scores = {
        ("exam", "max_score"): (6, 2),
        ("exam_result", "score"): (6, 2),
        ("kpi_goal", "value"): (6, 2),
        ("observation", "average"): (3, 2),
    }
    wrong = [
        r
        for r in rows
        if r[2] != "numeric" or (r[3], r[4]) != scores.get((r[0], r[1]), (14, 2))
    ]
    assert not wrong


async def test_enrollment_history_is_kept(ceo, own, session):
    path = f"/enrollments/{own.ids['enrollment_id']}"
    await ok(ceo.post(f"{path}/leave", json={"completed": True}))
    row = (await session.exec(select(Enrollment))).one()
    assert (row.status.value, row.left_on) == ("completed", date(2026, 12, 16))


async def test_colleagues_are_only_names(ceo, own, log_in):
    """An administrator chooses a teacher without seeing the staff list."""
    admin = await log_in(own, RoleCode.ADMIN)
    assert (await admin.get("/staff")).status_code == 403
    rows = (await admin.get("/colleagues")).json()
    assert all(row.keys() == {"id", "name", "is_teacher"} for row in rows)
    teacher = own.staff[RoleCode.TEACHER]
    assert {r["id"] for r in rows if r["is_teacher"]} == {teacher, own.ids["staff_id"]}
    path = f"/staff/{own.staff[RoleCode.HR]}"
    await ceo.patch(path, json={"is_active": False})
    assert len((await admin.get("/colleagues")).json()) == len(rows) - 1
