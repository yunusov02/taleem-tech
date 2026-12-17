"""The month of a centre on one screen, for its director."""

from datetime import date, time, timedelta
from decimal import Decimal

import pytest

from apps.types import RoleCode
from tests.conftest import TODAY
from tests.test_money import Office

DAY = timedelta(days=1)


class Director(Office):
    async def look(self, query="", **kwargs) -> dict:
        return await self.call("GET", f"/dashboard/overview{query}", **kwargs)

    async def received(self, query="") -> tuple[list[int], list[int]]:
        page = await self.look(query)
        both = page["received"], page["received_before"]
        return tuple([int(Decimal(amount)) for amount in days] for days in both)


@pytest.fixture
async def office(ceo, own) -> Director:
    return Director(ceo, own)


async def test_money_of_the_month_beside_the_last_one(office, travel):
    already = (await office.received())[0]
    for day, amount in (
        (date(2026, 11, 3), 70_000),
        (date(2026, 11, 20), 900_000),
        (date(2026, 12, 1), 40_000),
        (TODAY, 50_000),
    ):
        travel(day, time(23, 30))  # still the same day in Tashkent
        await office.pay(amount)
    refund = {"student_id": office.student, "amount": "10000", "method": "cash"}
    await office.call("POST", "/payments/refund", {**refund, "comment": "Ortiqcha"})

    this, before = await office.received()
    assert (len(this), len(before)) == (TODAY.day, 30)
    assert this[0] == 40_000
    assert this[-1] - already[-1] == 80_000
    assert (before[1], before[2], before[-1]) == (0, 70_000, 970_000)

    (branch, _) = (await office.look())["branches"]
    # Of the last month only what had come in by this day.
    expected = (this[-1], before[TODAY.day - 1])
    sums = branch["received"], branch["received_before"]
    assert tuple(int(Decimal(amount)) for amount in sums) == expected


async def test_branches_side_by_side(office, own, ceo, log_in):
    await office.teach([TODAY - 2 * DAY])
    await office.teach([TODAY], "absent")
    main, second = (await office.look())["branches"]
    assert (main["branch"]["name"], second["branch"]["name"]) == ("Main", "Second")
    assert main["attendance"] == {"came": 1, "marked": 2}
    assert (main["students"], second["students"]) == (1, 0)
    assert Decimal(main["debt"]) > 0 == Decimal(second["debt"])

    only = await office.look(f"?branch_id={own.other_branch}")
    assert [row["branch"]["name"] for row in only["branches"]] == ["Second"]
    assert only["attendance"] == {"came": 0, "marked": 0}
    await office.call(
        "GET", f"/dashboard/overview?branch_id={own.centre_id}", None, 404
    )

    body = {"branch_ids": [own.other_branch]}
    await office.call("PATCH", f"/staff/{own.staff[RoleCode.FINANCE]}", body)
    accountant = await log_in(own, RoleCode.FINANCE)
    page = (await accountant.get("/dashboard/overview")).json()
    assert [row["branch"]["name"] for row in page["branches"]] == ["Second"]


async def test_not_for_everybody(own, log_in):
    teacher = await log_in(own, RoleCode.TEACHER)
    assert (await teacher.get("/dashboard/overview")).status_code == 403


async def test_student_who_stopped_coming(office):
    days = [TODAY - 7 * DAY, TODAY - 5 * DAY, TODAY - 2 * DAY, TODAY]
    lessons = await office.teach(days[:1])
    lessons += await office.teach(days[1:3], "absent")
    assert (await office.look())["missing"] == []
    lessons += await office.teach(days[3:], "excused")
    (row,) = (await office.look())["missing"]
    assert row["student"]["id"] == office.student
    assert row["group"]["id"] == office.group
    await office.mark(lessons[-1], "late")
    assert (await office.look())["missing"] == []


async def test_group_that_is_half_empty(office, travel):
    path = f"/groups/{office.group}"
    await office.call("PATCH", path, {"max_students": 2})
    assert (await office.look())["weak_groups"] == []  # exactly half
    await office.call("PATCH", path, {"max_students": 12})
    (row,) = (await office.look())["weak_groups"]
    assert (row["group"]["name"], row["students"], row["places"]) == ("Group A", 1, 12)
    travel(date(2026, 9, 20))  # it has just begun
    assert (await office.look())["weak_groups"] == []


async def test_lead_that_nobody_calls(office, own, travel):
    travel(TODAY + 3 * DAY)
    before = (await office.look())["leads"]["forgotten"]
    body = {"name": "Anvar", "phone_number": "+998901230000", "source": "instagram"}
    body["branch_id"] = own.ids["branch_id"]
    lead = (await office.call("POST", "/leads", body))["id"]
    assert (await office.look())["leads"]["forgotten"] == before  # came just now
    travel(TODAY + 5 * DAY)
    assert (await office.look())["leads"]["forgotten"] == before + 1
    task = {"kind": "call", "due_at": f"{TODAY + 6 * DAY}T10:00:00+05:00"}
    await office.call("POST", f"/leads/{lead}/tasks", task)
    assert (await office.look())["leads"]["forgotten"] == before
