"""S1, S2: nothing without a token, nothing from another centre."""

import pytest
from sqlalchemy import text

from apps.types import UserTypes
from tests import routes

API = "/api/v1"


@pytest.mark.parametrize("method,path", routes.PROTECTED)
async def test_requires_token(anonymous, method, path):
    url = routes.fill_with(path, routes.random_id())
    response = await anonymous.request(method, url)
    assert response.status_code == 401


def test_paths_are_well_formed():
    """Guards against a missing slash: "/students{student_id}/groups"."""
    for _, path in routes.ALL:
        assert "{" not in path.replace("/{", ""), path


@pytest.mark.parametrize("method,path", routes.WITH_ID)
async def test_foreign_object_is_not_found(ceo, foreign, method, path):
    response = await ceo.request(method, routes.fill(path, foreign.ids))
    assert response.status_code == 404


@pytest.mark.parametrize("method,path", routes.WITH_ID)
async def test_unknown_object_is_not_found(ceo, method, path):
    response = await ceo.request(method, routes.fill_with(path, routes.random_id()))
    assert response.status_code == 404


@pytest.mark.parametrize("method,path", routes.WITH_ID)
async def test_malformed_id_is_rejected(ceo, method, path):
    response = await ceo.request(method, routes.fill_with(path, "abc"))
    assert response.status_code == 422


@pytest.mark.parametrize("method,path", routes.GET)
async def test_own_data_is_readable(ceo, own, method, path):
    response = await ceo.request(method, routes.fill(path, own.ids))
    assert response.status_code == 200, response.text


@pytest.mark.parametrize(
    "path", [p for _, p in routes.GET if "{" not in p and not p.endswith("/me")]
)
async def test_lists_hide_foreign_rows(ceo, own, foreign, path):
    response = await ceo.get(path, params={"limit": 100})
    assert response.status_code == 200
    assert response.json(), "the own row should be listed"
    foreign_ids = set(foreign.ids.values()) | {
        str(u.id) for u in foreign.users.values()
    }
    assert not {row["id"] for row in response.json()} & foreign_ids


async def test_ceo_cannot_delete_foreign_centre(ceo, foreign, session):
    await ceo.delete(f"{API}/centres/{foreign.centre.id}")
    deleted = await session.execute(
        text("SELECT deleted_at FROM centre WHERE id = :id"), {"id": foreign.centre.id}
    )
    assert deleted.scalar_one() is None


def bodies(own, other):
    """Valid requests in which exactly one reference belongs to another centre."""
    ceo_id = str(own.users[UserTypes.CEO].id)
    student = dict(
        first_name="New", last_name="Student", phone_number="+998901112233",
        status="active",
    )
    group = dict(
        name="New group", course_id=own.ids["course_id"], room_id=own.ids["room_id"],
        teacher_id=own.ids["user_id"], branch_id=own.ids["branch_id"],
        started_date=None, end_date=None, amount=1, payment_type="monthly",
        author_id=ceo_id,
    )
    payment = dict(
        amount="1000", type="cash", status="approved", author_id=ceo_id,
        student_id=own.ids["student_id"], branch_id=own.ids["branch_id"],
    )
    branch_ref = {"branch_id": other.ids["branch_id"]}
    return {
        "student.branch": ("/students/", {**student, **branch_ref}),
        "room.branch": ("/rooms/", {"name": "Room 2", **branch_ref}),
        "group.branch": ("/groups/", {**group, **branch_ref}),
        "group.course": ("/groups/", {**group, "course_id": other.ids["course_id"]}),
        "group.room": ("/groups/", {**group, "room_id": other.ids["room_id"]}),
        "group.teacher": ("/groups/", {**group, "teacher_id": other.ids["user_id"]}),
        "group_time.group": ("/groups/times", dict(
            group_id=other.ids["group_id"], start_time="11:00", end_time="12:00",
            week_days="friday")),
        "student_group.group": ("/studentgroup/", dict(
            student_id=own.ids["student_id"], group_id=other.ids["group_id"],
            author_id=ceo_id)),
        "student_group.student": ("/studentgroup/", dict(
            student_id=other.ids["student_id"], group_id=own.ids["group_id"],
            author_id=ceo_id)),
        "payment.student": ("/payments/", {
            **payment, "student_id": other.ids["student_id"]}),
        "payment.branch": ("/payments/", {**payment, **branch_ref}),
        "lesson.group": ("/lessons/", dict(
            group_id=other.ids["group_id"], teacher_id=own.ids["user_id"],
            author_id=ceo_id, bonus=False)),
        "lead.branch": ("/leads/", dict(
            source="telegram", phone_number="+998901112233", author_id=ceo_id,
            course_id=own.ids["course_id"], **branch_ref)),
        "expense.branch": ("/expenses/", dict(
            name="Rent", amount=1, frequency="monthly", category="rent", **branch_ref)),
        "invoice.branch": ("/invoices/", dict(
            manager_id=ceo_id, author_id=ceo_id, amount=1, type="income",
            description="x", **branch_ref)),
        "salary.employee": ("/salaries/", dict(
            employee_id=other.ids["user_id"], manager_id=ceo_id, amount=1,
            branch_id=own.ids["branch_id"])),
        "employee.branch": ("/employees/", dict(
            employee_id=own.ids["user_id"], salary_type="fixed", **branch_ref)),
        "work_day.employee": ("/workdays/", dict(
            branchemployee_id=other.ids["branch_employee_id"], day="friday",
            start_time="09:00", end_time="18:00")),
        "attendance.employee": ("/attendances/", dict(
            branchemployee_id=other.ids["branch_employee_id"], here="here",
            day="friday")),
        "course.parent": ("/courses/", dict(
            name="Grammar", centre_id=own.ids["centre_id"],
            parent_id=other.ids["course_id"])),
        "course.centre": ("/courses/", dict(
            name="Grammar", centre_id=other.ids["centre_id"])),
        "user.centre": ("/users/", dict(
            first_name="New", last_name="User", username="new-user",
            password="secret-password", phone_number="+998901112233",
            title="teacher", centre_id=other.ids["centre_id"])),
        "student_info.student": ("/students/info/", {
            "student_id": other.ids["student_id"]}),
    }


CASES = [
    "student.branch", "room.branch", "group.branch", "group.course", "group.room",
    "group.teacher", "group_time.group", "student_group.group",
    "student_group.student", "payment.student", "payment.branch", "lesson.group",
    "lead.branch", "expense.branch", "invoice.branch", "salary.employee",
    "employee.branch", "work_day.employee", "attendance.employee", "course.parent",
    "course.centre", "user.centre", "student_info.student",
]


@pytest.mark.parametrize("case", CASES)
async def test_cannot_reference_foreign_object(ceo, own, foreign, case):
    path, body = bodies(own, foreign)[case]
    response = await ceo.post(API + path, json=body)
    assert response.status_code == 404, response.text


@pytest.mark.parametrize("case", CASES)
async def test_same_request_works_inside_own_centre(ceo, own, case):
    """The twin of the test above: proves the 404 comes from the foreign id."""
    path, body = bodies(own, own)[case]
    if case.startswith("student_group"):
        body["student_id"] = str(own.bare_student.id)
    if case == "student_info.student":
        body["student_id"] = str(own.bare_student.id)
    response = await ceo.post(API + path, json=body)
    assert response.status_code == 201, response.text


async def test_branch_manager_must_be_from_own_centre(ceo, own, foreign):
    form = {"name": "Second", "centre_id": own.ids["centre_id"]}
    url = f"{API}/branchs/"
    bad = await ceo.post(url, data={**form, "manager_id": foreign.ids["user_id"]})
    assert bad.status_code == 404
    good = await ceo.post(url, data={**form, "manager_id": own.ids["user_id"]})
    assert good.status_code == 201


async def test_user_cannot_be_moved_to_another_centre(ceo, own, foreign):
    response = await ceo.put(
        f"{API}/users/{own.ids['user_id']}",
        json=dict(
            first_name="Ali", last_name="Valiyev", username="own-teacher",
            phone_number="+998901112233", title="teacher",
            centre_id=foreign.ids["centre_id"],
        ),
    )
    assert response.status_code == 404


async def test_centres_cannot_be_created_through_the_api(ceo):
    """Centres are created by the platform owner in /admin."""
    response = await ceo.post(f"{API}/centres/", data={"name": "Mine"})
    assert response.status_code == 405
