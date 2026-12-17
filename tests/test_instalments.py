"""A debt that is paid in parts: what is asked for when, and who is left alone."""

from datetime import date, time
from decimal import Decimal

import pytest
from sqlmodel import select

from apps.instalments.models import InstalmentPart, InstalmentPlan
from apps.instalments.state import Sums, pay_day, work_out
from apps.messaging.models import Message
from apps.types import MessageKind, RoleCode
from apps.worker import refresh_all, send_all
from tests.conftest import TODAY
from tests.test_messages import mother, world  # noqa: F401
from tests.test_money import Office

PARTS = [("2026-12-20", 200_000), ("2027-01-20", 200_000), ("2027-02-20", 200_000)]


class Desk(Office):
    async def owe(self, amount: int, student=None) -> None:
        body = {
            "kind": "adjustment",
            "amount": str(-amount),
            "description": "Eski qarz",
        }
        await self.call("POST", f"/students/{student or self.student}/ledger", body)

    async def agree(self, parts=PARTS, student=None, expected=200, **extra):
        body = {"parts": [{"due_on": day, "amount": str(n)} for day, n in parts]}
        path = f"/students/{student or self.student}/instalments"
        return await self.call("PUT", path, {**body, **extra}, expected=expected)

    async def plan(self, student=None) -> dict | None:
        path = f"/students/{student or self.student}/instalments"
        return await self.call("GET", path)

    async def paid(self) -> list[int]:
        return [int(Decimal(part["paid"])) for part in (await self.plan())["parts"]]


@pytest.fixture
async def desk(ceo, own) -> Desk:
    return Desk(ceo, own)


# --- the arithmetic -------------------------------------------------------


def test_the_day_to_pay_for_lessons():
    assert pay_day(date(2026, 12, 5), 5) == date(2026, 12, 5)
    assert pay_day(date(2026, 12, 6), 5) == date(2027, 1, 5)


def worked_out(**sums):
    plan = InstalmentPlan(amount=Decimal(600))
    plan.parts = [
        InstalmentPart(due_on=date(2026, 12, day), amount=Decimal(300))
        for day in (20, 30)
    ]
    sums = {key: Decimal(value) for key, value in sums.items()}
    return work_out(plan, Sums(**sums), 5)


def test_what_the_plan_does_not_name_is_not_postponed():
    state = worked_out(owed=1000, fresh=150)
    assert state.asked(TODAY) == 250  # 150 are lessons of this month
    assert state.asked(date(2026, 12, 20)) == 550
    assert state.asked(date(2027, 1, 5)) == 1000


def test_a_debt_that_becomes_smaller_or_bigger():
    assert [part.paid for part in worked_out(owed=500).parts] == [100, 0]
    assert worked_out(owed=600, money=-50).asked(TODAY) == 50
    assert worked_out(owed=600, money=600).is_done


# --- an agreement ---------------------------------------------------------


async def test_parts_are_paid_one_after_another(desk, travel):
    assert await desk.plan() is None
    await desk.owe(600_000)
    plan = await desk.agree(note="Oylikdan keyin to'laydi")
    assert (plan["state"], plan["next_on"]) == ("kept", "2026-12-20")
    assert (plan["amount"], plan["note"]) == ("600000.00", "Oylikdan keyin to'laydi")
    assert await desk.paid() == [0, 0, 0]

    await desk.pay(250_000, "click")
    plan = await desk.plan()
    assert await desk.paid() == [200_000, 50_000, 0]
    assert (plan["next_on"], plan["next_amount"]) == ("2027-01-20", "150000.00")
    assert await desk.balance() == -350_000  # the account knows nothing of the plan

    travel(date(2027, 1, 20))
    assert (await desk.plan())["state"] == "kept"  # the day is not over
    travel(date(2027, 1, 21))
    plan = await desk.plan()
    assert (plan["state"], plan["late"]) == ("late", "150000.00")


async def test_a_new_month_is_paid_besides(desk, travel):
    """Who pays for the month in time is not late with the old debt, and the other way."""
    await desk.owe(600_000)
    await desk.agree()
    days = [date(2026, 12, 16), date(2026, 12, 18)]
    travel(days[-1])
    await desk.teach(days)
    month = -600_000 - await desk.balance()
    assert month > 0
    assert (await desk.plan())["late"] == "0.00"

    travel(date(2026, 12, 20))
    await desk.pay(200_000, "click")
    assert await desk.paid() == [200_000, 0, 0]
    travel(date(2027, 1, 6))  # the fifth has passed
    assert Decimal((await desk.plan())["late"]) == month
    await desk.pay(month, "click")
    plan = await desk.plan()
    assert (plan["state"], await desk.paid()) == ("kept", [200_000, 0, 0])


async def test_a_cancelled_payment_counts_no_more(desk):
    await desk.owe(600_000)
    await desk.agree()
    payment = await desk.pay(600_000, "click")
    plan = await desk.plan()
    assert await desk.paid() == [200_000] * 3
    assert (plan["next_on"], plan["next_amount"]) == (None, None)
    await desk.call("POST", f"/payments/{payment['id']}/cancel", {"reason": "xato"})
    assert await desk.paid() == [0, 0, 0]


async def test_a_paid_plan_is_closed_at_night(desk, session, travel):
    await desk.owe(600_000)
    await desk.agree()
    await desk.pay(600_000, "click")
    assert await desk.plan()
    travel(date(2026, 12, 17), time(3))
    await refresh_all()
    assert await desk.plan() is None
    assert (await session.exec(select(InstalmentPlan.is_kept))).all() == [True]
    # What is owed after that is an ordinary debt.
    await desk.owe(100_000)
    assert await desk.plan() is None


async def test_another_agreement_takes_the_place(desk, session):
    await desk.owe(600_000)
    await desk.agree()
    await desk.pay(100_000, "click")
    await desk.agree([("2026-12-31", 500_000)])
    assert [part["due_on"] for part in (await desk.plan())["parts"]] == ["2026-12-31"]
    assert await desk.paid() == [0]
    path = f"/students/{desk.student}/instalments"
    await desk.call("DELETE", path)
    await desk.call("DELETE", path)  # twice is no mistake
    assert await desk.plan() is None
    closed = (await session.exec(select(InstalmentPlan.is_kept))).all()
    assert closed == [False, False]


async def test_what_cannot_be_agreed(desk):
    await desk.owe(600_000)
    owes = -int(await desk.balance())
    error = await desk.agree([("2026-12-20", owes + 1)], expected=409)
    assert error["code"] == "instalments_too_large"
    for parts in (
        [],
        [("2026-12-15", 100)],  # yesterday
        [("2026-12-20", 100), ("2026-12-20", 100)],
        [("2027-01-20", 100), ("2026-12-20", 100)],
        [("2026-12-20", 0)],
        [("2029-12-20", 100)],
    ):
        await desk.agree(parts, expected=422)
    no_debt = await desk.agree(student=desk.world.free_student, expected=409)
    assert no_debt["code"] == "instalments_too_large"


async def test_who_may_agree(desk, own, foreign, log_in):
    await desk.owe(600_000)
    await desk.agree()
    path = f"/students/{desk.student}/instalments"
    admin = await log_in(own, RoleCode.ADMIN)
    assert (await admin.get(path)).json()["amount"] == "600000.00"
    assert (await admin.delete(path)).status_code == 403
    teacher = await log_in(own, RoleCode.TEACHER)
    assert (await teacher.get(path)).status_code == 403
    stranger = await log_in(foreign)
    assert (await stranger.get(path)).status_code == 404


# --- lists ----------------------------------------------------------------


async def test_list_of_debtors(desk, travel):
    other = desk.world.free_student
    await desk.owe(600_000)
    await desk.owe(300_000, other)
    await desk.agree()

    async def listed(which: str) -> dict[str, dict]:
        rows = await desk.call("GET", f"/students?debtors=true&instalments={which}")
        return {row["id"]: row["instalments"] for row in rows["items"]}

    assert set(await desk.debtors()) == {desk.student, other}
    assert await listed("none") == {other: None}
    kept = await listed("kept")
    assert kept[desk.student] == {
        "state": "kept",
        "late": "0.00",
        "next_on": "2026-12-20",
        "next_amount": "200000.00",
    }
    assert await listed("late") == {}
    travel(date(2026, 12, 21))
    assert list(await listed("late")) == [desk.student]
    assert await listed("kept") == {}


# --- reminders ------------------------------------------------------------


async def told(session, *kinds) -> list[str]:
    session.expire_all()
    statement = select(Message.text).where(Message.kind.in_(kinds))
    return (await session.exec(statement.order_by(Message.created_at))).all()


async def test_reminders(desk, session, world, mother, travel):  # noqa: F811
    await desk.owe(600_000)
    await desk.agree()
    both = (MessageKind.INSTALMENT, MessageKind.INSTALMENT_LATE)
    for day, hour in ((16, 12), (19, 9)):
        travel(date(2026, 12, day), time(hour))
        await send_all()
    assert await told(session, *both) == []
    for day, hour in ((19, 10), (19, 18), (20, 9)):
        travel(date(2026, 12, day), time(hour))
        await send_all()
    (first,) = await told(session, *both)
    assert "20-dekabr kuni 200 000 so'm to'lash kelishilgan" in first
    assert len(world.telegram) == 1

    await desk.pay(50_000, "click")
    for day in (21, 22, 23):
        travel(date(2026, 12, day), time(11))
        await send_all()
    (late,) = await told(session, MessageKind.INSTALMENT_LATE)
    assert "20-dekabr kuni to'lanadigan 150 000 so'm hali kelmadi" in late


async def test_nobody_is_reminded_of_what_is_paid(
    desk, session, world, travel  # noqa: F811
):
    await desk.owe(600_000)
    await desk.agree()
    await desk.pay(200_000, "click")
    for day in (19, 21):
        travel(date(2026, 12, day), time(11))
        await send_all()
    assert await told(session, *MessageKind) == []


async def test_the_day_to_pay_asks_only_for_what_is_due(
    desk, session, world, travel  # noqa: F811
):
    await desk.owe(600_000)
    await desk.agree([("2027-01-20", 600_000)])
    travel(date(2027, 1, 5), time(10))
    await send_all()
    assert await told(session, MessageKind.DEBT) == []
    travel(date(2027, 2, 5), time(10))
    await send_all()
    (text,) = await told(session, MessageKind.DEBT)
    assert "600 000 so'm" in text


# --- places that are frozen for a debt ------------------------------------


async def status_of(desk) -> str:
    path = f"/enrollments?group_id={desk.group}&student_id={desk.student}"
    return (await desk.call("GET", path))["items"][0]["status"]


async def test_an_agreement_opens_the_place_again(desk, travel):
    await desk.settings(freeze_debt_days=5)
    await desk.owe(600_000)
    await refresh_all()
    assert await status_of(desk) == "frozen"
    await desk.agree()
    assert await status_of(desk) == "active"

    # The part of the twentieth: five days are given for it as well.
    for day, expected in ((21, "active"), (24, "active"), (25, "frozen")):
        travel(date(2026, 12, day), time(3))
        await refresh_all()
        assert await status_of(desk) == expected, day


async def test_the_place_of_one_who_is_late(desk, travel):
    await desk.settings(freeze_debt_days=5)
    await desk.owe(600_000)
    await desk.agree([("2027-01-07", 200_000), ("2027-02-20", 400_000)])
    travel(date(2027, 1, 11), time(3))  # an ordinary debt would be frozen by now
    await refresh_all()
    assert await status_of(desk) == "active"
    travel(date(2027, 1, 12), time(3))
    await refresh_all()
    assert await status_of(desk) == "frozen"
    await desk.pay(150_000, "click")
    assert await status_of(desk) == "frozen"
    await desk.pay(50_000, "click")
    assert await status_of(desk) == "active"
    await refresh_all()
    assert await status_of(desk) == "active"


async def test_without_the_agreement_everything_is_asked_again(desk, travel):
    await desk.settings(freeze_debt_days=5)
    await desk.owe(600_000)
    await desk.agree()
    await refresh_all()
    assert await status_of(desk) == "active"
    await desk.call("DELETE", f"/students/{desk.student}/instalments")
    await refresh_all()
    assert await status_of(desk) == "frozen"
