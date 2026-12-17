"""Where students live: who may agree, who may see it, and nothing left afterwards."""

from datetime import date
from uuid import UUID

import pytest
from sqlmodel import select

from apps.audit.models import AuditLog
from apps.db.session import AsyncSessionLocal, Scope, enter_centre
from apps.homes.models import StudentHome
from apps.student.models import Student
from apps.types import RoleCode
from apps.worker import refresh_all
from tests.conftest import new_client
from tests.test_money import Office
from tests.test_telegram import (  # noqa: F401
    bot,
    contact,
    family,
    open_app,
    tell,
)

HERE = {"latitude": 41.3456, "longitude": 69.2789, "has_agreed": True}


@pytest.fixture
async def office(ceo, own) -> Office:
    return Office(ceo, own)


async def homes(session) -> list[StudentHome]:
    session.expire_all()
    return (await session.exec(select(StudentHome))).all()


async def settle_down(own, *places: tuple[float, float], branch: str = "") -> None:
    """New students who live there."""
    async with AsyncSessionLocal() as session:
        await enter_centre(session, Scope(UUID(own.centre_id)))
        for index, (latitude, longitude) in enumerate(places):
            student = Student(
                first_name="Yangi",
                last_name=f"O'quvchi {index}",
                branch_id=UUID(branch or own.ids["branch_id"]),
            )
            session.add(student)
            await session.flush()
            home = StudentHome(
                student_id=student.id,
                latitude=latitude,
                longitude=longitude,
                agreed_by=student.name,
                agreed_as="student",
            )
            session.add(home)
        await session.commit()


# --- at the desk ----------------------------------------------------------


async def test_a_parent_agrees_for_a_child(office, own):
    path = f"/students/{office.student}/home"
    await office.call(
        "PATCH", f"/students/{office.student}", {"birthday": "2012-05-01"}
    )
    assert (await office.call("GET", path))["needs_parent"]
    refused = await office.call("PUT", path, HERE, expected=409)
    assert refused["code"] == "parent_needed"

    body = {**HERE, "guardian_id": own.ids["guardian_id"]}
    for wrong in ({**body, "has_agreed": False}, {**body, "latitude": 95}):
        await office.call("PUT", path, wrong, expected=422)
    await office.call("PUT", path, {**body, "guardian_id": own.centre_id}, 404)
    home = (await office.call("PUT", path, body))["home"]
    assert (home["agreed_by"], home["agreed_as"]) == ("Valijon", "guardian")
    assert home["latitude"] == HERE["latitude"]
    assert home["created_by"]["name"] == "Ceo Own"


async def test_an_adult_agrees_alone(office, travel):
    path = f"/students/{office.student}/home"
    birthday = {"birthday": "2008-12-17"}
    await office.call("PATCH", f"/students/{office.student}", birthday)
    await office.call("PUT", path, HERE, expected=409)  # eighteen only tomorrow
    travel(date(2026, 12, 17))
    home = (await office.call("PUT", path, HERE))["home"]
    assert (home["agreed_by"], home["agreed_as"]) == ("Ali Valiyev", "student")


async def test_the_point_is_erased_everywhere(office, own, session):
    path = f"/students/{office.student}/home"
    await office.call("PUT", path, {**HERE, "guardian_id": own.ids["guardian_id"]})
    await office.call("DELETE", path)
    home = (await office.call("GET", path))["home"]
    assert (home["latitude"], home["longitude"]) == (None, None)
    assert home["agreed_by"] == "Valijon" and home["withdrawn_at"]
    assert (await office.call("GET", "/student-map"))["students"] == []

    log = (
        await session.exec(select(AuditLog).where(AuditLog.entity == "student_home"))
    ).all()
    assert len(log) == 3  # agreed, agreed to another point, changed their mind
    for row in log:
        assert "41.3" not in str(row.old) + str(row.new)
        assert "69.2" not in str(row.old) + str(row.new)

    await office.call("DELETE", path)  # nothing more to erase
    again = await office.call(
        "PUT", path, {**HERE, "guardian_id": own.ids["guardian_id"]}
    )
    assert again["home"]["withdrawn_at"] is None


async def test_former_students_are_forgotten(office, own, session):
    await settle_down(own, (41.3, 69.2))
    await refresh_all()
    assert all(home.latitude for home in await homes(session))
    await office.call("PATCH", f"/students/{office.student}", {"status": "left"})
    page = await office.call("GET", "/student-map")
    assert [row["name"] for row in page["students"]] == ["Yangi O'quvchi 0"]
    await refresh_all()
    left = {str(home.student_id): home for home in await homes(session)}
    assert left[office.student].latitude is None
    assert left[office.student].withdrawn_at is not None
    other = page["students"][0]["id"]
    await office.call("DELETE", f"/students/{other}")
    assert all(home.latitude is None for home in await homes(session))


# --- who sees what --------------------------------------------------------


async def test_the_map(office, own):
    second = {"latitude": 41.36, "longitude": 69.25}
    await office.call("PATCH", f"/branches/{own.other_branch}", second)
    await settle_down(own, (41.311, 69.25), (41.31, 69.40))
    page = await office.call("GET", "/student-map")
    assert (page["students_total"], page["located"]) == (4, 3)
    ali = next(row for row in page["students"] if row["name"] == "Ali Valiyev")
    # Four hundredths of a degree to the north of the branch, one from the other one.
    assert ali["distance_km"] == 4.4
    assert ali["closer"]["name"] == "Second"
    assert page["closer_elsewhere"] == 1
    assert [row["students"] for row in page["distances"]] == [1, 0, 1, 0, 1]
    assert page["distances"][-1]["up_to_km"] is None
    assert page["average_km"] == 5.7
    assert page["is_exact"] and page["areas"] == []

    group = await office.call("GET", f"/student-map?group_id={own.ids['group_id']}")
    assert (group["students_total"], group["located"]) == (1, 1)
    branch = await office.call("GET", f"/student-map?branch_id={own.other_branch}")
    assert (branch["students_total"], branch["average_km"]) == (0, None)
    assert len(branch["branches"]) == 2


async def test_without_the_permission_there_are_only_squares(own, log_in):
    await settle_down(own, (41.3001, 69.2001), (41.3002, 69.2002), (41.2999, 69.1999))
    admin = await log_in(own, RoleCode.ADMIN)
    page = (await admin.get("/student-map")).json()
    assert not page["is_exact"] and page["students"] == []
    (area,) = page["areas"]
    assert area["students"] == 3 and page["alone"] == 1
    assert round(area["latitude"], 4) == 41.3  # the middle of the square

    assert page["average_km"] is not None
    alone = f"/student-map?group_id={own.ids['group_id']}"
    one = (await admin.get(alone)).json()
    assert (one["located"], one["average_km"], one["distances"]) == (1, None, [])

    path = f"/students/{own.ids['student_id']}/home"
    body = {**HERE, "guardian_id": own.ids["guardian_id"]}
    home = (await admin.put(path, json=body)).json()["home"]
    assert home["agreed_by"] == "Valijon" and home["latitude"] is None

    teacher = await log_in(own, RoleCode.TEACHER)
    assert (await teacher.get("/student-map")).status_code == 403
    assert (await teacher.get(path)).status_code == 403
    assert (await teacher.put(path, json=body)).status_code == 403
    marketing = await log_in(own, RoleCode.MARKETING)
    assert (await marketing.get("/student-map")).status_code == 403


# --- from Telegram --------------------------------------------------------


async def test_a_mother_sends_it_and_takes_it_back(
    family,  # noqa: F811
    office,
    session,
):
    page = f"/family/students/{office.student}"
    path = f"{page}/home"
    assert (await family.get(page)).json()["asks_home"]  # there is one already
    assert (await family.delete(path)).json()["latitude"] is None
    assert not (await family.get(page)).json()["asks_home"]
    await office.settings(asks_home=True)
    assert (await family.get(page)).json()["asks_home"]

    sent = (await family.put(path, json=HERE)).json()
    assert (sent["latitude"], sent["agreed_by"]) == (HERE["latitude"], "Valijon")
    assert sent["branch"]["name"] == "Main"
    (home,) = await homes(session)
    assert home.created_by_id is None and home.agreed_as == "guardian"
    without = {**HERE, "has_agreed": False}
    assert (await family.put(path, json=without)).status_code == 422


async def test_a_child_cannot_agree(tell, open_app, office):  # noqa: F811
    await tell(message=contact("998901112233"))
    tokens = await open_app()
    path = f"/family/students/{office.student}/home"
    async with new_client(Authorization=f"Bearer {tokens['family']}") as child:
        assert not (await child.get(path)).json()["can_agree"]
        refused = await child.put(path, json=HERE)
        assert refused.json()["code"] == "parent_needed"
        assert (await child.delete(path)).json()["latitude"] is None  # but may refuse
        adult = {"birthday": "2000-01-01"}
        await office.call("PATCH", f"/students/{office.student}", adult)
        assert (await child.put(path, json=HERE)).status_code == 200


async def test_somebody_elses_home(family, own):  # noqa: F811
    path = f"/family/students/{own.free_student}/home"
    assert (await family.get(path)).status_code == 404
    assert (await family.put(path, json=HERE)).status_code == 404
