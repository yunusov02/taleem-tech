"""Section 3.4 of the roadmap: endpoints that returned 500/422 or wrong data."""

from decimal import Decimal

import pytest
from sqlalchemy import text

from apps.types import UserTypes

API = "/api/v1"


async def balance(session, student_id) -> Decimal:
    result = await session.execute(
        text("SELECT balance FROM student WHERE id = :id"), {"id": student_id}
    )
    return result.scalar_one()


# --- payments -------------------------------------------------------------


async def test_cancelled_payment_is_taken_back_from_the_balance(ceo, own, session):
    url = f"{API}/payments/{own.payment.id}"
    assert (await ceo.delete(url)).status_code == 405

    response = await ceo.post(f"{url}/cancel")
    assert response.status_code == 200
    assert response.json()["status"] == "canceled"
    assert await balance(session, own.student.id) == 0

    assert (await ceo.post(f"{url}/cancel")).status_code == 400
    assert await balance(session, own.student.id) == 0


async def test_payment_status_and_author_are_not_client_controlled(ceo, own, session):
    body = dict(
        amount="5000", type="cash", status="canceled",
        student_id=own.ids["student_id"], branch_id=own.ids["branch_id"],
        author_id=own.ids["user_id"],
    )
    created = (await ceo.post(f"{API}/payments/", json=body)).json()
    assert created["status"] == "approved"
    assert created["author"]["id"] == str(own.users[UserTypes.CEO].id)

    edited = await ceo.put(
        f"{API}/payments/{created['id']}",
        json={"amount": "7000", "type": "terminal", "status": "canceled"},
    )
    assert edited.json()["status"] == "approved"
    assert await balance(session, own.student.id) == 107_000


# --- students and groups --------------------------------------------------


async def test_student_without_info_is_readable(ceo, own):
    response = await ceo.get(f"{API}/students/{own.bare_student.id}")
    assert response.status_code == 200
    assert response.json()["info"] is None


async def test_student_groups_and_attendances(ceo, own):
    url = f"{API}/students/{own.student.id}"
    groups = (await ceo.get(f"{url}/groups")).json()
    assert [g["id"] for g in groups] == [own.ids["group_id"]]
    (attendance,) = (await ceo.get(f"{url}/attendances")).json()
    assert attendance["here"] == "here"
    assert Decimal(attendance["amount"]) == 50_000


async def test_group_students(ceo, own):
    (row,) = (await ceo.get(f"{API}/groups/{own.group.id}/students")).json()
    assert row["student"]["id"] == own.ids["student_id"]


async def test_empty_group_is_not_an_error(ceo, own):
    await ceo.delete(f"{API}/studentgroup/{own.student_group.id}")
    response = await ceo.get(f"{API}/groups/{own.group.id}/students")
    assert (response.status_code, response.json()) == (200, [])


async def test_group_attendance(ceo, own):
    (lesson,) = (await ceo.get(f"{API}/groups/{own.group.id}/attendance")).json()
    assert lesson["id"] == own.ids["lesson_id"]
    assert lesson["lesson_date"] == "2026-12-01"
    assert lesson["students"] == [
        {"student_id": own.ids["student_id"], "here": "here", "paid": False}
    ]


async def test_student_group_lifecycle(ceo, own):
    body = {"student_id": str(own.bare_student.id), "group_id": own.ids["group_id"]}
    created = await ceo.post(f"{API}/studentgroup/", json=body)
    assert created.status_code == 201
    url = f"{API}/studentgroup/{created.json()['id']}"
    assert (await ceo.post(f"{API}/studentgroup/", json=body)).status_code == 400

    assert (await ceo.get(url)).json()["active"] is True
    assert (await ceo.put(url, json={"active": False})).json()["active"] is False
    assert (await ceo.delete(url)).status_code == 204
    assert (await ceo.get(url)).status_code == 404


async def test_group_time_update(ceo, own):
    response = await ceo.put(
        f"{API}/groups/times/{own.group_time.id}",
        json={"start_time": "14:30", "end_time": "16:00", "week_days": "friday"},
    )
    assert response.status_code == 200
    assert response.json()["start_time"] == "14:30:00"


# --- courses and lessons --------------------------------------------------


async def test_course_children_update_and_delete(ceo, own):
    child = await ceo.post(
        f"{API}/courses/",
        json=dict(
            name="Grammar", centre_id=own.ids["centre_id"],
            parent_id=own.ids["course_id"],
        ),
    )
    children = (await ceo.get(f"{API}/courses/childs/{own.course.id}")).json()
    assert [c["name"] for c in children] == ["Grammar"]

    url = f"{API}/courses/{child.json()['id']}"
    renamed = await ceo.put(url, json={"name": "Speaking"})
    assert renamed.json()["name"] == "Speaking"
    assert renamed.json()["parent_id"] == own.ids["course_id"]
    assert (await ceo.delete(url)).status_code == 204


async def test_lesson_detail_has_its_date(ceo, own):
    lesson = (await ceo.get(f"{API}/lessons/{own.lesson.id}")).json()
    assert lesson["lesson_date"] == "2026-12-01"
    assert len(lesson["lesson_students"]) == 1


async def test_random_attendance_endpoint_is_gone(ceo, session):
    response = await ceo.get(f"{API}/lessons/generate_day")
    assert response.status_code == 422  # now read as a malformed lesson id
    from apps.lessons import service

    assert not hasattr(
        service.LessonStudentService, "create_lesson_students_for_lesson"
    )


# --- finance and HR -------------------------------------------------------


@pytest.mark.parametrize(
    "path,key",
    [
        ("invoices", "invoice_id"),
        ("salaries", "salary_id"),
        ("expenses", "expense_id"),
        ("employees", "branch_employee_id"),
        ("workdays", "work_day_id"),
        ("attendances", "attendance_id"),
        ("leads", "lead_id"),
    ],
)
async def test_delete_succeeds_once_then_not_found(ceo, own, path, key):
    """Finance deletes used to answer 404 exactly when they had worked."""
    url = f"{API}/{path}/{own.ids[key]}"
    assert (await ceo.get(url)).json()["id"] == own.ids[key]
    assert (await ceo.delete(url)).status_code == 204
    assert (await ceo.get(url)).status_code == 404
    assert (await ceo.delete(url)).status_code == 404


async def test_invoice_update_returns_the_invoice(ceo, own):
    ceo_id = str(own.users[UserTypes.CEO].id)
    response = await ceo.put(
        f"{API}/invoices/{own.invoice.id}",
        json=dict(manager_id=ceo_id, amount=5, type="outcome", description="pens"),
    )
    assert response.status_code == 200
    assert response.json()["amount"] == 5


async def test_employee_attendance_times_are_saved(ceo, own):
    body = dict(
        branchemployee_id=own.ids["branch_employee_id"], here="late", day="friday",
        start_time="09:20", end_time="18:00",
    )
    created = (await ceo.post(f"{API}/attendances/", json=body)).json()
    assert created["start_time"] == "09:20:00"
    updated = await ceo.put(
        f"{API}/attendances/{created['id']}", json={"here": "here", "day": "friday"}
    )
    assert updated.json()["here"] == "here"
    assert updated.json()["start_time"] == "09:20:00"


# --- shared behaviour -----------------------------------------------------


async def test_put_keeps_fields_that_were_not_sent(ceo, own):
    response = await ceo.put(f"{API}/rooms/{own.room.id}", json={"name": "Blue"})
    assert response.json()["name"] == "Blue"
    assert response.json()["capacity"] == 12


async def test_duplicate_username_is_a_conflict(ceo, own):
    body = dict(
        first_name="New", last_name="User", username="own-teacher",
        password="secret-password", phone_number="+998901112233", title="teacher",
        centre_id=own.ids["centre_id"],
    )
    assert (await ceo.post(f"{API}/users/", json=body)).status_code == 409
    body["username"] = "own-admin"
    response = await ceo.put(f"{API}/users/{own.ids['user_id']}", json=body)
    assert response.status_code == 409


async def test_deleted_student_is_not_found(ceo, own):
    url = f"{API}/students/{own.bare_student.id}"
    assert (await ceo.delete(url)).status_code == 204
    assert (await ceo.get(url)).status_code == 404


async def test_saving_attendance_still_works(own, session):
    """Pages and the API share this service, so it is covered directly."""
    from apps.lessons.schemas import AttendanceCreateSchema
    from apps.lessons.service import AttendanceService

    for here in ("absent", "late"):
        await AttendanceService.make_attendance(
            AttendanceCreateSchema(
                lesson_id=own.lesson.id, teacher_id=own.ids["user_id"], bonus=False,
                students=[{"student_id": own.student.id, "here": here}],
            ),
            session,
        )
        result = await session.execute(
            text("SELECT here, amount FROM lessonstudents WHERE lesson_id = :id"),
            {"id": own.lesson.id},
        )
        assert result.one() == (here, Decimal("50000.00"))
