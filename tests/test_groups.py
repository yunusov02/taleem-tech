"""Moving between groups, waiting for a place, closing a group, the first page."""

from datetime import date, time, timedelta
from decimal import Decimal

import pytest

from apps.types import RoleCode
from apps.worker import plan_all
from tests.test_money import FEBRUARY, Office, lesson_days, statuses

WEEKDAYS = ("monday", "wednesday", "friday")


@pytest.fixture
async def office(ceo, own) -> Office:
    return Office(ceo, own)


async def second_group(office, **extra) -> str:
    """Another group of the same course, in the afternoon."""
    times = [
        {"weekday": day, "start_time": "15:00", "end_time": "16:30"} for day in WEEKDAYS
    ]
    group = {
        "name": "Group B",
        "branch_id": office.world.ids["branch_id"],
        "course_id": office.world.ids["course_id"],
        "times": times,
        **extra,
    }
    return (await office.call("POST", "/groups", group))["id"]


def place_of(office) -> str:
    return f"/enrollments/{office.world.ids['enrollment_id']}"


# --- from group to group --------------------------------------------------


async def test_half_a_month_in_each_group_costs_one_month(office, travel):
    travel(date(2027, 2, 1))
    new = await second_group(office)
    month = lesson_days(FEBRUARY)
    for day in month[:6]:
        travel(day)
        await office.mark(await office.lesson(day))
    travel(month[6])
    moved = await office.call("POST", f"{place_of(office)}/transfer", {"group_id": new})
    assert moved["joined_on"] == str(month[6])
    assert moved["transferred_from_id"] == office.world.ids["enrollment_id"]

    office.group = new
    for day in month[6:]:
        travel(day)
        await office.mark(await office.lesson(day))
    assert await office.balance() == -600_000
    old = await office.call("GET", place_of(office))
    assert old["status"] == "transferred"
    assert old["left_on"] == str(month[6] - timedelta(days=1))


async def test_price_and_discounts_come_along(office):
    place = place_of(office)
    await office.call("PATCH", place, {"price": "500000"})
    for discount in (
        {"kind": "percent", "value": "10", "reason": "Aka-uka"},
        {"kind": "amount", "value": "50000"},
    ):
        await office.call("POST", f"{place}/discounts", discount)
    new = await second_group(office)
    moved = await office.call("POST", f"{place}/transfer", {"group_id": new})
    assert moved["price"] == "500000.00"
    # The third one of the factory ended in June.
    assert sorted(d["value"] for d in moved["discounts"]) == ["10.00", "50000.00"]

    by_lesson = await second_group(
        office, name="Group C", times=[], price_type="lesson", price="60000"
    )
    place = f"/enrollments/{moved['id']}"
    moved = await office.call(
        "POST", f"{place}/transfer", {"group_id": by_lesson}, expected=201
    )
    assert moved["price"] is None  # 500 000 was agreed for a month
    assert [d["kind"] for d in moved["discounts"]] == ["percent"]


async def test_list_of_places_with_several_discounts(office, own):
    """They are loaded in one query: nobody may appear twice or fall off the page."""
    for value in ("5", "10", "15"):
        discount = {"kind": "percent", "value": value}
        await office.call("POST", f"{place_of(office)}/discounts", discount)
    body = {"student_id": own.free_student, "group_id": office.group}
    await office.call("POST", "/enrollments", body)
    page = await office.call("GET", f"/enrollments?group_id={office.group}&limit=2")
    assert page["total"] == 2
    # One more discount came with the factory.
    assert [len(row["discounts"]) for row in page["items"]] == [0, 4]


async def test_transfer_rules(office, own, travel):
    path = f"{place_of(office)}/transfer"
    new = await second_group(office)
    to = {"group_id": new}
    for body, code in (
        ({"group_id": office.group}, "already_in_group"),
        ({**to, "since": "2026-12-17"}, "in_the_future"),
        ({**to, "since": "2026-08-31"}, "wrong_dates"),
    ):
        error = await office.call("POST", path, body, expected=(400, 409))
        assert error["code"] == code
    await office.mark(own.ids["lesson_id"])  # 2 December
    early = {**to, "since": "2026-12-02"}
    error = await office.call("POST", path, early, expected=409)
    assert error["code"] == "marked_later"
    await office.call("POST", path, {**to, "since": "2026-12-03"})
    error = await office.call("POST", path, to, expected=409)
    assert error["code"] == "not_in_group"


async def test_no_place_in_the_new_group(office, own):
    """The student must not lose the old place."""
    new = await second_group(office, max_students=1)
    body = {"student_id": own.free_student, "group_id": new}
    await office.call("POST", "/enrollments", body)
    path = f"{place_of(office)}/transfer"
    error = await office.call("POST", path, {"group_id": new}, expected=409)
    assert error["code"] == "group_full"
    old = await office.call("GET", place_of(office))
    assert (old["status"], old["left_on"]) == ("active", None)


async def test_wrong_group_from_the_first_day(office, own):
    body = {"student_id": own.free_student, "group_id": office.group}
    wrong = await office.call("POST", "/enrollments", body)
    new = await second_group(office)
    path = f"/enrollments/{wrong['id']}"
    moved = await office.call("POST", f"{path}/transfer", {"group_id": new})
    assert moved["transferred_from_id"] is None
    await office.call("GET", path, expected=404)


async def test_opposite_transfers_do_not_block_each_other(ceo, office, own):
    new = await second_group(office)
    body = {"student_id": own.free_student, "group_id": new, "joined_on": "2026-12-01"}
    there = await office.call("POST", "/enrollments", body)
    paths = [
        (f"{place_of(office)}/transfer", new),
        (f"/enrollments/{there['id']}/transfer", office.group),
    ]
    calls = [ceo.post(path, json={"group_id": group}) for path, group in paths]
    assert await statuses(calls) == [201, 201]


async def test_double_click_moves_once(ceo, office):
    new = await second_group(office)
    path = f"{place_of(office)}/transfer"
    calls = [ceo.post(path, json={"group_id": new}) for _ in range(3)]
    assert await statuses(calls) == [201, 409, 409]


# --- waiting for a place --------------------------------------------------


async def waiting(office, **query) -> list[str]:
    response = await office.client.get("/waitlist", params=query)
    assert response.status_code == 200, response.text
    return [row["id"] for row in response.json()["items"]]


async def test_waitlist(office, own):
    """In the factory the free student waits for any group of the course."""
    group = {"student_id": own.free_student, "group_id": office.group}
    entry = await office.call("POST", "/waitlist", {**group, "note": "Ertalab"})
    assert entry["student"]["name"] == "Vali Aliyev"
    error = await office.call("POST", "/waitlist", group, expected=409)
    assert error["code"] == "already_waiting"
    inside = {**group, "student_id": office.student}
    error = await office.call("POST", "/waitlist", inside, expected=409)
    assert error["code"] == "already_in_group"
    both = {**group, "course_id": own.ids["course_id"]}
    await office.call("POST", "/waitlist", both, expected=422)

    card = await office.call("GET", f"/groups/{office.group}")
    assert (card["students_count"], card["waiting_count"]) == (1, 1)
    factory = own.ids["waitlist_entry_id"]
    assert await waiting(office, course_id=own.ids["course_id"]) == [
        factory,
        entry["id"],
    ]
    assert await waiting(office, group_id=office.group) == [entry["id"]]
    assert await waiting(office, q="vali al") == [factory, entry["id"]]

    await office.call("POST", "/enrollments", group)  # a place at last
    assert await waiting(office) == []
    assert await waiting(office, status="enrolled") == [factory, entry["id"]]


async def test_waiting_for_a_better_group_goes_on(office, own):
    new = await second_group(office)
    body = {"student_id": own.free_student, "group_id": new}
    entry = await office.call("POST", "/waitlist", body)
    await office.call("POST", "/enrollments", {**body, "group_id": office.group})
    assert await waiting(office) == [entry["id"]]
    off = {"status": "cancelled", "note": "Fikridan qaytdi"}
    await office.call("PATCH", f"/waitlist/{entry['id']}", off)
    assert await waiting(office) == []
    enrolled = {"status": "enrolled"}
    await office.call("PATCH", f"/waitlist/{entry['id']}", enrolled, expected=422)


async def test_waiting_twice_at_once(ceo, office, own):
    body = {"student_id": own.free_student, "group_id": office.group}
    calls = [ceo.post("/waitlist", json=body) for _ in range(4)]
    assert await statuses(calls) == [201, 409, 409, 409]


# --- closing a group ------------------------------------------------------


async def test_close_a_group(office, own):
    await plan_all()
    path = f"/groups/{office.group}"
    closed = await office.call("POST", f"{path}/close", {"status": "completed"})
    assert (closed["status"], closed["ends_on"]) == ("completed", "2026-12-16")
    assert closed["students_count"] == 0
    place = await office.call("GET", place_of(office))
    assert (place["status"], place["left_on"]) == ("completed", "2026-12-16")

    await plan_all()
    query = f"/lessons?group_id={office.group}&day_from=2026-12-16"
    [today] = (await office.call("GET", query))["items"]
    await office.call("PATCH", path, {"name": "Group A (2026)"})  # nothing is replanned
    await office.mark(today["id"])  # it was held, the teacher was only late with it
    assert await office.balance() == Decimal("-46153.85")

    # The room and the teacher are free for somebody else.
    time = {"weekday": "monday", "start_time": "09:00", "end_time": "10:30"}
    time["room_id"] = own.ids["room_id"]
    await second_group(office, times=[time], teacher_id=own.ids["staff_id"])
    again = {"status": "completed"}
    error = await office.call("POST", f"{path}/close", again, expected=409)
    assert error["code"] == "group_closed"
    error = await office.call("PATCH", path, {"status": "active"}, expected=409)
    assert error["code"] == "time_taken"


async def test_group_that_fell_apart(office, own):
    await office.mark(own.ids["lesson_id"])  # 2 December
    path = f"/groups/{office.group}/close"
    early = {"status": "cancelled", "last_day": "2026-12-01"}
    error = await office.call("POST", path, early, expected=409)
    assert error["code"] == "marked_later"
    late = {"status": "cancelled", "last_day": "2026-12-17"}
    await office.call("POST", path, late, expected=400)
    before = await office.balance()
    await office.call("POST", path, {"status": "cancelled", "last_day": "2026-12-10"})
    place = await office.call("GET", place_of(office))
    assert (place["status"], place["left_on"]) == ("left", "2026-12-10")
    assert place["left_reason"] == "group_closed"
    assert await office.balance() == before


async def test_open_again(office):
    path = f"/groups/{office.group}"
    await office.call("POST", f"{path}/close", {"status": "completed"})
    group = await office.call("PATCH", path, {"status": "active"})
    assert (group["status"], group["ends_on"]) == ("active", None)
    lessons = f"/lessons?group_id={office.group}&day_from=2026-12-17"
    assert (await office.call("GET", lessons))["total"] > 10


async def test_closing_while_attendance_is_saved(ceo, office, own):
    marks = [{"student_id": office.student, "status": "present"}]
    lesson = f"/lessons/{own.ids['lesson_id']}/attendance"
    calls = [
        ceo.put(lesson, json={"marks": marks}),
        ceo.post(f"/groups/{office.group}/close", json={"status": "completed"}),
    ]
    assert await statuses(calls) == [200, 200]
    assert await office.balance() == Decimal("-46153.85")


# --- curriculum -----------------------------------------------------------


async def test_topics(office, own, foreign, log_in):
    path = f"/courses/{own.ids['course_id']}/topics"
    [first] = await office.call("GET", path)
    body = [{"name": "Salomlashish"}, {"id": first["id"], "name": "Alifbo"}]
    topics = await office.call("PUT", path, {"topics": body})
    assert [(t["position"], t["name"]) for t in topics] == [
        (1, "Salomlashish"),
        (2, "Alifbo"),
    ]
    lesson = f"/lessons/{own.ids['lesson_id']}"
    await office.call("PATCH", lesson, {"topic_id": first["id"]})
    await office.call("PUT", path, {"topics": body[:1]})
    assert (await office.call("GET", lesson))["topic"]["name"] == "Alifbo"
    assert len(await office.call("GET", path)) == 1

    stranger = await log_in(foreign)
    theirs = f"/courses/{foreign.ids['course_id']}/topics"
    [their_topic] = (await stranger.get(theirs)).json()
    body = {"topics": [{"id": their_topic["id"], "name": "X"}]}
    await office.call("PUT", path, body, expected=404)


# --- the first page -------------------------------------------------------


async def test_dashboard(office, own, travel):
    travel(date(2026, 12, 16), time(11))  # the lesson of today is over
    await plan_all()
    await office.pay(250_000)
    page = await office.call("GET", "/dashboard")
    assert page["students"] == {
        "studying": 1,
        "without_group": 1,
        "joined_this_month": 0,
        "left_this_month": 0,
    }
    lessons = page["lessons"]
    # 2 December, then the days for which the night job catches up.
    unmarked = [row["starts_at"][:10] for row in lessons["oldest_unmarked"]]
    assert unmarked == ["2026-12-02", "2026-12-16"]
    assert (lessons["groups"], lessons["today"], lessons["unmarked"]) == (1, 1, 2)
    assert page["money"]["received_today"] == "350000.00"  # with 100 000 of the factory
    assert page["money"]["debtors"] == 0
    assert page["leads"] == {
        "new_this_month": 1,
        "open": 1,
        "tasks_due": 1,
        "my_tasks_due": 0,
    }

    for row in lessons["oldest_unmarked"]:
        await office.mark(row["id"])
    page = await office.call("GET", "/dashboard")
    assert (page["lessons"]["unmarked"], page["lessons"]["held_today"]) == (0, 1)
    assert (await office.call("GET", "/lessons?unmarked=true"))["total"] == 0


async def test_dashboard_shows_the_same_debt_as_the_list(office, own):
    await office.mark(own.ids["lesson_id"])
    page = await office.call("GET", "/dashboard")
    [debtor] = (await office.call("GET", "/students?debtors=true"))["items"]
    assert page["money"]["debtors"] == 1
    assert Decimal(page["money"]["debt"]) == -Decimal(debtor["balance"])


async def test_transfer_is_not_a_loss(office):
    new = await second_group(office)
    await office.call("POST", f"{place_of(office)}/transfer", {"group_id": new})
    numbers = (await office.call("GET", "/dashboard"))["students"]
    assert (numbers["studying"], numbers["joined_this_month"]) == (1, 0)
    assert numbers["left_this_month"] == 0


async def test_dashboard_of_a_branch(office, own, foreign):
    path = f"/dashboard?branch_id={own.other_branch}"
    page = await office.call("GET", path)
    assert page["students"]["studying"] == page["lessons"]["groups"] == 0
    assert page["leads"]["tasks_due"] == 0
    assert page["money"]["received_this_month"] == "0.00"
    path = f"/dashboard?branch_id={foreign.ids['branch_id']}"
    await office.call("GET", path, expected=404)


async def test_money_always_looks_the_same(office, own):
    """An empty account is "0.00", like one with money in it."""
    student = await office.call(
        "POST",
        "/students",
        {"first_name": "Yangi", "last_name": "Bola", "branch_id": own.ids["branch_id"]},
    )
    assert student["balance"] == "0.00"


async def test_everybody_sees_their_part_of_the_dashboard(own, log_in):
    teacher = (await (await log_in(own, RoleCode.TEACHER)).get("/dashboard")).json()
    assert teacher["money"] is None and teacher["leads"] is None
    assert teacher["students"]["without_group"] == 0  # only their own students
    assert teacher["lessons"]["unmarked"] == 1
    marketing = (await (await log_in(own, RoleCode.MARKETING)).get("/dashboard")).json()
    assert marketing["leads"]["my_tasks_due"] == 1
    assert marketing["students"] is None and marketing["lessons"] is None
    nobody = await log_in(own, RoleCode.TECH_STAFF)
    assert (await nobody.get("/dashboard")).json()["today"] == "2026-12-16"


# --- two people at the same time ------------------------------------------


async def test_opening_again_while_the_teacher_changes(ceo, office, own):
    """Everybody takes the locks in the same order: the schedule, then the group."""
    path = f"/groups/{office.group}"
    teachers = [own.staff["admin"], own.ids["staff_id"]]
    for number in range(6):
        await office.call("POST", f"{path}/close", {"status": "completed"})
        body = {"teacher_id": teachers[number % 2]}
        calls = [
            ceo.patch(path, json={"status": "active"}),
            ceo.put(f"{path}/teacher", json=body),
            ceo.patch(path, json={"status": "active"}),
        ]
        assert await statuses(calls) == [200, 200, 200]


async def test_holiday_while_attendance_is_saved(ceo, office, own, travel):
    travel(date(2027, 2, 1))
    await plan_all()
    travel(date(2027, 2, 27))
    marks = [{"student_id": office.student, "status": "present"}]
    for day in lesson_days(FEBRUARY):
        lesson = await office.lesson(day)
        holiday = {"name": "Dam", "starts_on": str(day), "ends_on": str(day)}
        calls = [
            ceo.put(f"/lessons/{lesson}/attendance", json={"marks": marks}),
            ceo.post("/holidays", json=holiday),
        ]
        # Either the lesson was held before the holiday, or it is already cancelled.
        assert await statuses(calls) in ([200, 201], [201, 409])
