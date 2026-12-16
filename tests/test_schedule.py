"""Lessons that appear by themselves, holidays, moving and free places."""

import uuid
from datetime import date, timedelta
from decimal import Decimal

import pytest
from sqlmodel import select

from apps.centre.models import Centre
from apps.lessons.models import Lesson
from apps.worker import plan_all
from tests.test_money import FEBRUARY, Office, lesson_days

TODAY = date(2026, 12, 16)  # a Wednesday
WEEKDAYS = ("monday", "wednesday", "friday")


@pytest.fixture
async def office(ceo, own) -> Office:
    return Office(ceo, own)


async def lessons(office, status="planned", **query) -> list[dict]:
    query = {"group_id": office.group, "limit": 100, **query}
    if status:
        query["status"] = status
    response = await office.client.get("/lessons", params=query)
    return response.json()["items"]


def days(rows: list[dict]) -> list[str]:
    return [row["starts_at"][:10] for row in rows]


# --- planning -------------------------------------------------------------


async def test_new_group_has_its_lessons_at_once(office):
    await office.new_group(WEEKDAYS)
    rows = await lessons(office)
    expected = [TODAY + timedelta(days=n) for n in range(36)]
    expected = [str(day) for day in expected if day.weekday() in (0, 2, 4)]
    expected.remove("2027-01-01")  # a holiday in the factory
    assert days(rows) == expected
    assert {row["starts_at"][11:16] for row in rows} == {"10:00"}  # UTC


async def test_planning_again_adds_nothing(office, session):
    await office.new_group(WEEKDAYS)
    before = [row["id"] for row in await lessons(office)]
    await plan_all()
    await plan_all()
    assert [row["id"] for row in await lessons(office)] == before


async def test_every_night_one_more_day(office, own, travel):
    """Also for the group of the factory, which was never planned before."""
    await plan_all()
    first = days(await lessons(office))
    travel(TODAY + timedelta(days=2))
    await plan_all()
    second = days(await lessons(office))
    assert len(second) == len(first) + 1
    assert set(first) < set(second)


async def test_missed_nights_are_caught_up(office, travel):
    await plan_all()
    travel(TODAY + timedelta(days=60))
    await plan_all()
    rows = days(await lessons(office, day_from="2027-01-25"))
    assert rows[0] == "2027-02-08"  # a week back, not the whole gap


async def test_one_broken_centre_does_not_stop_the_others(
    own, foreign, session, monkeypatch
):
    from apps.lessons import planner

    original = planner.plan_group

    async def broken(s, group):
        if str(group.centre_id) == own.centre_id:
            raise RuntimeError
        await original(s, group)

    monkeypatch.setattr(planner, "plan_group", broken)
    await plan_all()
    planned = select(Lesson.centre_id).where(Lesson.status == "planned")
    planned = planned.where(Lesson.starts_at > date(2026, 12, 20))
    centres = {str(x) for x in (await session.exec(planned)).all()}
    assert centres == {foreign.centre_id}


async def test_inactive_centre_and_closed_group_get_nothing(office, own, session):
    centre = await session.get(Centre, uuid.UUID(own.centre_id))
    centre.is_active = False
    await session.commit()
    await plan_all()
    rows = (await session.exec(select(Lesson).where(Lesson.status == "planned"))).all()
    assert len(rows) == 1  # the one from the factory


async def test_changed_schedule_moves_the_coming_lessons(office, own):
    await plan_all()
    time = f"/group-times/{own.ids['group_time_id']}"  # monday 09:00
    change = {"weekday": "tuesday", "start_time": "14:00", "end_time": "15:00"}
    await office.call("PATCH", time, change)
    rows = await lessons(office, day_from=str(TODAY))
    assert "2026-12-21" not in days(rows)
    [tuesday] = [row for row in rows if row["starts_at"].startswith("2026-12-22")]
    assert tuesday["starts_at"].startswith("2026-12-22T09:00")  # 14:00 in Tashkent


async def test_changed_room_and_end(office, own):
    await plan_all()
    room = {"name": "R2", "branch_id": own.ids["branch_id"]}
    room = (await office.call("POST", "/rooms", room))["id"]
    by_hand = next(r for r in await lessons(office) if "12-28" in r["starts_at"])
    await office.call("PATCH", f"/lessons/{by_hand['id']}", {"room_id": None})
    change = {"room_id": room, "end_time": "11:00"}
    await office.call("PATCH", f"/group-times/{own.ids['group_time_id']}", change)
    rows = {r["starts_at"][:10]: r for r in await lessons(office)}
    assert rows["2026-12-21"]["room"]["id"] == room
    assert rows["2026-12-21"]["ends_at"].startswith("2026-12-21T06:00")
    assert rows["2026-12-28"]["room"] is None  # somebody had decided so
    assert rows["2026-12-18"]["room"]["id"] == own.ids["room_id"]


async def test_wrong_schedule_of_a_new_group_leaves_no_trace(office):
    """Nothing has been held yet, so the mistake must not change the price."""
    await office.new_group(("monday",))
    group = await office.call("GET", f"/groups/{office.group}")
    time = group["times"][0]["id"]
    await office.call("PATCH", f"/group-times/{time}", {"weekday": "sunday"})
    group = await office.call("GET", f"/groups/{office.group}")
    assert [(t["weekday"], t["valid_from"]) for t in group["times"]] == [
        ("sunday", None)
    ]


async def test_group_that_ends_or_closes_has_no_more_lessons(office, own):
    await plan_all()
    group = f"/groups/{office.group}"
    await office.call("PATCH", group, {"ends_on": "2026-12-20"})
    assert days(await lessons(office, day_from=str(TODAY))) == [
        "2026-12-16",
        "2026-12-18",
    ]
    await office.call("PATCH", group, {"ends_on": None})
    assert len(await lessons(office)) > 10


async def test_course_stops_after_the_agreed_lessons(office):
    await office.new_group(WEEKDAYS, price_type="course", lessons_total=5)
    rows = await lessons(office)
    assert len(rows) == 5
    cancel = {"reason": "The teacher is ill"}
    await office.call("POST", f"/lessons/{rows[0]['id']}/cancel", cancel)
    await plan_all()
    assert len(await lessons(office)) == 5  # one more at the end instead


async def test_planned_lesson_is_cancelled_not_deleted(office, own):
    path = f"/lessons/{own.ids['lesson_id']}"
    error = await office.call("DELETE", path, expected=409)
    assert error["code"] == "lesson_in_schedule"


# --- holidays -------------------------------------------------------------


async def test_holiday_frees_the_day_and_the_month_costs_the_same(office, travel):
    travel(date(2027, 2, 1))
    await plan_all()
    month = lesson_days(FEBRUARY)
    for day in month[:3]:
        travel(day)
        await office.mark(await office.lesson(day))
    assert await office.balance() == -150_000  # three of twelve

    holiday = {"name": "Dam olish", "starts_on": "2027-02-08", "ends_on": "2027-02-11"}
    holiday = await office.call("POST", "/holidays", holiday)
    cancelled = await lessons(office, "cancelled")
    assert days(cancelled) == ["2027-02-08", "2027-02-10"]
    assert cancelled[0]["cancel_reason"] == "Dam olish"
    assert await office.balance() == -180_000  # three of ten

    await office.call("DELETE", f"/holidays/{holiday['id']}")
    assert await lessons(office, "cancelled") == []
    assert await office.balance() == -150_000


async def test_holiday_before_the_lessons_are_planned(office, travel):
    """The price of a lesson must not depend on what was entered first."""
    travel(date(2027, 2, 1))
    holiday = {"name": "Dam olish", "starts_on": "2027-02-08", "ends_on": "2027-02-11"}
    await office.call("POST", "/holidays", holiday)
    await office.mark(await office.lesson(date(2027, 2, 1)))
    assert await office.balance() == -60_000


async def test_two_holidays_on_one_day(office):
    await plan_all()
    ids = []
    for name in ("Birinchi", "Ikkinchi"):
        body = {"name": name, "starts_on": "2026-12-21", "ends_on": "2026-12-21"}
        ids.append((await office.call("POST", "/holidays", body))["id"])
    await office.call("DELETE", f"/holidays/{ids[0]}")
    [lesson] = await lessons(office, "cancelled")
    assert lesson["cancel_reason"] == "Ikkinchi"
    await office.call("DELETE", f"/holidays/{ids[1]}")
    assert await lessons(office, "cancelled") == []


async def test_lesson_held_on_a_holiday_is_paid(office, own):
    await office.mark(own.ids["lesson_id"])  # 2 December
    body = {"name": "Kech", "starts_on": "2026-12-02", "ends_on": "2026-12-02"}
    await office.call("POST", "/holidays", body)
    assert await office.balance() == Decimal("-46154")


@pytest.mark.parametrize("last", ["2026-12-01", "2027-12-31"])
async def test_strange_holidays(office, last):
    body = {"name": "Dam", "starts_on": "2026-12-30", "ends_on": last}
    await office.call("POST", "/holidays", body, expected=422)


# --- nobody is in two places ----------------------------------------------


def at(day: str, start: str, end: str | None = None) -> dict:
    body = {"starts_at": f"{day}T{start}+05:00"}
    return body | ({"ends_at": f"{day}T{end}+05:00"} if end else {})


async def test_teacher_has_one_group_at_a_time(office, own):
    """`own` teaches on Monday, Wednesday and Friday 09:00-10:30."""
    teacher = {"teacher_id": own.ids["staff_id"]}
    time = {"weekday": "monday", "start_time": "10:00", "end_time": "11:00"}
    group = {
        "name": "Group C",
        "branch_id": own.ids["branch_id"],
        "course_id": own.ids["course_id"],
        "times": [time],
    }
    error = await office.call("POST", "/groups", {**group, **teacher}, expected=409)
    assert error["code"] == "time_taken"
    assert error["details"] == {
        "what": "teacher",
        "when": "monday",
        "start": "09:00",
        "end": "10:30",
        "group": "Group A",
    }
    # Without a teacher it can be created, but then not given to this teacher.
    created = (await office.call("POST", "/groups", group))["id"]
    path = f"/groups/{created}/teacher"
    await office.call("PUT", path, teacher, expected=409)
    await office.call("PUT", path, {"teacher_id": own.staff["admin"]})
    # A closed group does not keep the time.
    await office.call("POST", f"/groups/{created}/close", {"status": "cancelled"})
    await office.call("PUT", path, teacher)
    error = await office.call(
        "PATCH", f"/groups/{created}", {"status": "active"}, expected=409
    )
    assert error["details"]["what"] == "teacher"


async def test_move_a_lesson(office, own):
    await plan_all()
    lesson = next(r for r in await lessons(office) if "12-18" in r["starts_at"])
    move = f"/lessons/{lesson['id']}/move"
    moved = await office.call("POST", move, at("2026-12-19", "15:00"))
    assert moved["ends_at"].startswith("2026-12-19T11:30")  # as long as before
    await plan_all()
    planned = days(await lessons(office))
    assert "2026-12-18" not in planned and planned.count("2026-12-19") == 1

    error = await office.call("POST", move, at("2026-12-21", "09:30"), expected=409)
    assert error["details"]["what"] == "group"
    night = at("2026-12-19", "23:30")
    await office.call("POST", move, night, expected=400)
    await office.call("POST", move, at("2026-12-18", "09:00"))  # back


async def test_moved_lesson_is_paid_in_its_own_month(office, travel):
    """The last lesson of February is held in March."""
    travel(date(2027, 2, 1))
    await plan_all()
    travel(date(2027, 3, 1))
    for day in lesson_days(FEBRUARY)[:-1]:
        await office.mark(await office.lesson(day))
    last = await office.lesson(date(2027, 2, 26))
    await office.call("POST", f"/lessons/{last}/move", at("2027-03-01", "18:00"))
    await office.mark(last)
    assert await office.balance() == -600_000
    ledger = (await office.ledger())["items"]
    assert {row["period"] for row in ledger} == {"2027-02-01"}


async def test_held_and_cancelled_lessons_are_not_moved(office, own):
    path = f"/lessons/{own.ids['lesson_id']}"
    await office.call("POST", f"{path}/restore", expected=409)
    await office.mark(own.ids["lesson_id"])
    to = at("2026-12-19", "15:00")
    error = await office.call("POST", f"{path}/move", to, expected=409)
    assert error["code"] == "lesson_marked"
    await office.call("POST", f"{path}/cancel", {"reason": "Mistake"})
    assert await office.balance() == 0
    error = await office.call("POST", f"{path}/move", to, expected=409)
    assert error["code"] == "lesson_cancelled"
    restored = await office.call("POST", f"{path}/restore")
    assert restored["status"] == "held"  # the marks are still there
    assert await office.balance() == Decimal("-46154")


async def test_room_and_teacher_of_a_single_lesson(office, own):
    await plan_all()
    await office.new_group(("monday",))  # 15:00-16:30, no room, no teacher
    [lesson, *_] = await lessons(office)  # 21 December
    path = f"/lessons/{lesson['id']}"
    for change, what in (
        ({"room_id": own.ids["room_id"]}, "room"),
        ({"substitute_teacher_id": own.ids["staff_id"]}, "teacher"),
    ):
        await office.call("PATCH", path, change)  # at 15:00 both are free
        busy = at("2026-12-21", "10:00")
        error = await office.call("POST", f"{path}/move", busy, expected=409)
        assert error["details"]["what"] == what
        await office.call("PATCH", path, dict.fromkeys(change))
    await office.call("POST", f"{path}/move", busy)  # nothing to collide with now


async def test_day_that_is_not_in_the_calendar_yet(office, own):
    """In half a year there are no lessons, but the schedule is known."""
    await office.new_group(("sunday",))
    body = {"group_id": office.group, "room_id": own.ids["room_id"]}
    monday = at("2027-06-07", "10:00", "11:00")
    error = await office.call("POST", "/lessons", {**body, **monday}, expected=409)
    assert error["details"]["what"] == "room"
    await office.call(
        "POST", "/lessons", {**body, **at("2027-06-07", "11:00", "12:00")}
    )


async def test_new_time_respects_moved_lessons(office, own):
    await plan_all()
    lesson = next(r for r in await lessons(office) if "12-18" in r["starts_at"])
    move = f"/lessons/{lesson['id']}/move"
    await office.call("POST", move, at("2026-12-20", "15:00"))  # a Sunday
    await office.new_group(("tuesday",))
    time = {"weekday": "sunday", "start_time": "15:30", "end_time": "17:00"}
    path = f"/groups/{office.group}/times"
    time["room_id"] = own.ids["room_id"]
    error = await office.call("POST", path, time, expected=409)
    assert error["details"]["when"] == "2026-12-20"


async def test_room_is_taken_once_at_the_same_time(office, ceo, own):
    from tests.test_money import statuses

    time = {"weekday": "sunday", "start_time": "09:00", "end_time": "10:00"}
    body = {
        "branch_id": own.ids["branch_id"],
        "course_id": own.ids["course_id"],
        "times": [{**time, "room_id": own.ids["room_id"]}],
    }
    calls = [ceo.post("/groups", json={**body, "name": f"G{n}"}) for n in range(4)]
    assert await statuses(calls) == [201, 409, 409, 409]


async def test_free_places(office, own):
    room = {"name": "Room 2", "branch_id": own.ids["branch_id"]}
    await office.call("POST", "/rooms", room)
    path = f"/timetable/free?branch_id={own.ids['branch_id']}&minutes=90"

    def short(rows):
        return [
            (r["room"]["name"], r["start_time"][:5], r["end_time"][:5]) for r in rows
        ]

    weekly = short(await office.call("GET", f"{path}&weekday=monday"))
    assert weekly == [("Room 1", "10:30", "21:00"), ("Room 2", "08:00", "21:00")]
    teacher = f"{path}&weekday=monday&teacher_id={own.ids['staff_id']}"
    assert short(await office.call("GET", teacher))[1] == ("Room 2", "10:30", "21:00")
    hour = path.replace("minutes=90", "minutes=60")
    both = short(await office.call("GET", f"{hour}&day=2027-06-07"))
    assert both[:2] == [("Room 1", "08:00", "09:00"), ("Room 1", "10:30", "21:00")]
    await office.call("GET", path, expected=400)
    await office.call("GET", f"{path}&weekday=monday&day=2027-06-07", expected=400)


async def test_calendar(office, own, foreign):
    await plan_all()
    path = "/timetable/calendar?day_from=2026-12-14&day_to=2026-12-20"
    week = await office.call("GET", path)
    assert days(week) == ["2026-12-16", "2026-12-18"]
    teacher = f"{path}&teacher_id={own.ids['staff_id']}"
    assert await office.call("GET", teacher) == week
    substitute = {"substitute_teacher_id": own.staff["admin"]}
    await office.call("PATCH", f"/lessons/{week[0]['id']}", substitute)
    assert days(await office.call("GET", teacher)) == ["2026-12-18"]
    await office.call("GET", path.replace("2026-12-20", "2026-12-01"), expected=400)
    branch = f"/timetable/free?branch_id={foreign.ids['branch_id']}&minutes=60"
    await office.call("GET", f"{branch}&weekday=monday", expected=404)
