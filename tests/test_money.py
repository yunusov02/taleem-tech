"""Charges, payments and balances. The examples use the group of `own`:
600 000 a month, on Monday, Wednesday and Friday."""

import asyncio
import uuid
from datetime import date, timedelta
from decimal import Decimal

import pytest
from sqlmodel import func, select

from apps.finance.models import CashEntry
from apps.payments.models import LedgerEntry
from apps.types import RoleCode

FEBRUARY = date(2027, 2, 1)  # exactly 12 lessons with this schedule
NOVEMBER = date(2026, 11, 1)  # 13 lessons


def lesson_days(month: date, weekdays=(0, 2, 4)) -> list[date]:
    days = [month + timedelta(days=n) for n in range(31)]
    return [d for d in days if d.month == month.month and d.weekday() in weekdays]


class Office:
    """Does the daily work of a centre through the API."""

    def __init__(self, client, world):
        self.client, self.world = client, world
        self.group = world.ids["group_id"]
        self.student = world.ids["student_id"]

    async def call(self, method, path, body=None, expected=(200, 201, 204)):
        response = await self.client.request(method, path, json=body)
        if isinstance(expected, int):
            expected = (expected,)
        assert response.status_code in expected, response.text
        return response.json() if response.content else None

    async def lesson(self, day: date, hour=9, **extra) -> str:
        """The planned lesson of this day, or a new one."""
        query = f"/lessons?group_id={self.group}&day_from={day}&day_to={day}"
        planned = (await self.call("GET", query))["items"]
        if planned and not extra:
            return planned[0]["id"]
        body = {
            "group_id": self.group,
            "starts_at": f"{day}T{hour:02}:00+05:00",
            "ends_at": f"{day}T{hour + 1:02}:30+05:00",
            **extra,
        }
        return (await self.call("POST", "/lessons", body))["id"]

    async def mark(self, lesson: str, status="present", student=None, **kwargs):
        marks = [{"student_id": student or self.student, "status": status}]
        path = f"/lessons/{lesson}/attendance"
        return await self.call("PUT", path, {"marks": marks}, **kwargs)

    async def teach(self, days, status="present", student=None) -> list[str]:
        lessons = []
        for day in days:
            lessons.append(await self.lesson(day))
            await self.mark(lessons[-1], status, student)
        return lessons

    async def pay(self, amount, method="cash", student=None, **kwargs):
        body = {
            "student_id": student or self.student,
            "amount": str(amount),
            "method": method,
        }
        return await self.call("POST", "/payments", body, **kwargs)

    async def ledger(self, student=None) -> dict:
        path = f"/students/{student or self.student}/ledger?limit=100"
        return await self.call("GET", path)

    async def balance(self, student=None) -> Decimal:
        """The same number in every place that shows it."""
        student = student or self.student
        statement = await self.ledger(student)
        balance = Decimal(statement["balance"])
        assert sum(Decimal(row["amount"]) for row in statement["items"]) == balance
        card = await self.call("GET", f"/students/{student}")
        assert Decimal(card["balance"]) == balance
        listed = (await self.call("GET", "/students?limit=100"))["items"]
        assert Decimal({s["id"]: s for s in listed}[student]["balance"]) == balance
        return balance

    async def debtors(self) -> list[str]:
        page = await self.call("GET", "/students?debtors=true")
        assert page["total"] == len(page["items"])
        return [student["id"] for student in page["items"]]

    async def settings(self, **values):
        await self.call("PATCH", "/centre/settings", values)

    async def new_group(self, weekdays=("tuesday",), student=None, **extra) -> None:
        """A second group with one student becomes the current one."""
        times = [
            {"weekday": day, "start_time": "15:00", "end_time": "16:30"}
            for day in weekdays
        ]
        body = {
            "name": "Group B",
            "branch_id": self.world.ids["branch_id"],
            "course_id": self.world.ids["course_id"],
            "times": times,
            **extra,
        }
        self.group = (await self.call("POST", "/groups", body))["id"]
        self.student = student or self.world.free_student
        await self.call(
            "POST",
            "/enrollments",
            {
                "student_id": self.student,
                "group_id": self.group,
                "joined_on": "2026-01-01",
            },
        )

    async def enrollment(self) -> str:
        path = f"/enrollments?group_id={self.group}&student_id={self.student}"
        return (await self.call("GET", path))["items"][0]["id"]


@pytest.fixture
async def office(ceo, own) -> Office:
    return Office(ceo, own)


# --- how much a lesson costs ----------------------------------------------


async def test_paid_month_leaves_no_debt(office, travel):
    """The scenario of section 3.2 of the roadmap."""
    travel(date(2027, 2, 28))
    days = lesson_days(FEBRUARY)
    assert len(days) == 12

    await office.teach(days[:1])
    assert await office.balance() == -50_000
    await office.teach(days[1:])
    assert await office.balance() == -600_000
    assert office.student in await office.debtors()

    await office.pay(600_000)
    assert await office.balance() == 0
    assert office.student not in await office.debtors()


async def test_thirteen_lessons_cost_the_same_month(office, travel):
    travel(date(2026, 11, 30))
    days = lesson_days(NOVEMBER)
    assert len(days) == 13
    await office.teach(days[:1])
    assert await office.balance() == Decimal("-46153.85")
    await office.teach(days[1:])
    assert await office.balance() == -600_000


async def test_eight_lessons_cost_the_same_month(office, travel):
    travel(date(2027, 2, 28))
    await office.new_group(("tuesday", "thursday"))
    days = lesson_days(FEBRUARY, (1, 3))
    assert len(days) == 8
    before = await office.balance()
    await office.teach(days)
    assert await office.balance() - before == -600_000


async def test_joining_in_the_middle_costs_a_part(office, own, travel):
    travel(date(2027, 2, 28))
    days = lesson_days(FEBRUARY)
    body = {
        "student_id": own.free_student,
        "group_id": office.group,
        "joined_on": "2027-02-15",
    }
    await office.call("POST", "/enrollments", body)
    before = await office.balance(own.free_student)
    lessons = await office.teach(days)
    for day, lesson in zip(days, lessons):
        if day < date(2027, 2, 15):
            await office.mark(lesson, student=own.free_student, expected=400)
        else:
            await office.mark(lesson, student=own.free_student)
    assert await office.balance(own.free_student) - before == -300_000
    assert await office.balance() == -600_000


async def test_leaving_in_the_middle_costs_a_part(office, travel):
    travel(date(2027, 2, 12))
    days = [day for day in lesson_days(FEBRUARY) if day <= date(2027, 2, 12)]
    lessons = await office.teach(days)
    leave = f"/enrollments/{await office.enrollment()}/leave"
    await office.call("POST", leave, {"left_on": "2027-02-03"}, expected=409)
    await office.call("POST", leave, {"reason": "lack_of_time"})
    assert await office.balance() == -300_000
    # The last mark may still be corrected, a new lesson has nobody to mark.
    await office.mark(lessons[-1], "excused")
    assert await office.balance() == -250_000
    travel(date(2027, 2, 15))
    await office.mark(await office.lesson(date(2027, 2, 15)), expected=400)


async def test_group_that_starts_in_the_middle_costs_a_part(office, travel):
    travel(date(2027, 2, 28))
    weekdays = ("monday", "wednesday", "friday")
    await office.new_group(weekdays, started_on="2027-02-15")
    before = await office.balance()
    await office.teach([d for d in lesson_days(FEBRUARY) if d.day >= 15])
    assert await office.balance() - before == -300_000


async def test_price_per_lesson(office):
    await office.new_group(price="70000", price_type="lesson")
    before = await office.balance()
    await office.teach([date(2026, 12, 1), date(2026, 12, 8)])
    assert await office.balance() - before == -140_000


async def test_price_per_course(office, travel):
    travel(date(2027, 2, 28))
    await office.new_group(price="1000000", price_type="course", lessons_total=10)
    before = await office.balance()
    days = [date(2026, 12, 1) + timedelta(days=7 * n) for n in range(11)]
    await office.teach(days[:5])
    assert await office.balance() - before == -500_000
    await office.teach(days[5:10])
    assert await office.balance() - before == -1_000_000
    # One more lesson than planned does not cost more.
    await office.teach(days[10:])
    assert await office.balance() - before == -1_000_000


async def test_free_group(office):
    await office.new_group(price="70000", price_type="free")
    before = await office.balance()
    await office.teach([date(2026, 12, 1)])
    assert await office.balance() == before


async def test_agreed_price_and_new_group_price(office, travel):
    travel(date(2027, 2, 28))
    days = lesson_days(FEBRUARY)
    await office.teach(days[:6])
    await office.call("PATCH", f"/groups/{office.group}", {"price": "900000"})
    assert await office.balance() == -300_000  # lessons already marked keep the price
    await office.teach(days[6:8])
    assert await office.balance() == -450_000
    await office.call(
        "PATCH", f"/enrollments/{await office.enrollment()}", {"price": "0"}
    )
    await office.teach(days[8:])
    assert await office.balance() == -450_000


# --- missed, extra and cancelled lessons ----------------------------------


@pytest.mark.parametrize(
    "price_type, status, settings, charged",
    [
        ("monthly", "present", {}, True),
        ("monthly", "late", {}, True),
        ("monthly", "absent", {}, True),
        ("monthly", "absent", {"charge_absent_monthly": False}, False),
        ("monthly", "excused", {}, False),
        ("monthly", "excused", {"charge_excused": True}, True),
        ("lesson", "absent", {}, False),
        ("lesson", "absent", {"charge_absent_per_lesson": True}, True),
        ("lesson", "excused", {"charge_absent_per_lesson": True}, False),
    ],
)
async def test_missed_lessons_follow_the_settings(
    office, price_type, status, settings, charged
):
    if settings:
        await office.settings(**settings)
    await office.new_group(price_type=price_type)
    before = await office.balance()
    await office.teach([date(2026, 12, 1)], status)
    assert (await office.balance() < before) is charged


async def test_marking_again_changes_nothing(office, own):
    lesson = own.ids["lesson_id"]
    await office.mark(lesson)
    once = await office.ledger()
    await office.mark(lesson)
    assert await office.ledger() == once


async def test_corrected_mark_corrects_the_charge(office, own):
    lesson = own.ids["lesson_id"]
    await office.mark(lesson)
    assert await office.balance() == Decimal("-46153.85")
    await office.mark(lesson, "excused")
    assert await office.balance() == 0
    await office.mark(lesson, "late")
    assert await office.balance() == Decimal("-46153.85")
    assert (await office.ledger())["total"] == 3  # nothing was overwritten


async def test_cancelled_lesson_is_free_and_the_month_costs_the_same(office, travel):
    travel(date(2027, 2, 28))
    days = lesson_days(FEBRUARY)
    lessons = await office.teach(days[:6])
    assert await office.balance() == -300_000
    cancel = f"/lessons/{lessons[0]}/cancel"
    await office.call("POST", cancel, {"reason": "The teacher is ill"})
    # Five lessons out of the eleven that are left.
    assert await office.balance() == Decimal("-272727.27")
    await office.call("POST", cancel, {"reason": "Again"}, expected=409)
    await office.mark(lessons[0], expected=409)
    await office.teach(days[6:])
    assert await office.balance() == -600_000


async def test_extra_lesson_does_not_raise_the_price(office, travel):
    travel(date(2027, 2, 28))
    await office.teach(lesson_days(FEBRUARY))
    await office.teach([date(2027, 2, 27)])
    assert await office.balance() == -600_000
    bonus = await office.lesson(date(2027, 2, 20), is_bonus=True)
    await office.mark(bonus)
    assert await office.balance() == -600_000


async def test_unused_lesson_can_be_deleted_and_a_marked_one_cannot(office, own):
    await office.mark(own.ids["lesson_id"])
    path = f"/lessons/{own.ids['lesson_id']}"
    await office.call("DELETE", path, expected=409)
    extra = await office.lesson(date(2026, 12, 5))
    cheaper = await office.balance()
    await office.call("DELETE", f"/lessons/{extra}")
    assert cheaper > await office.balance() == Decimal("-46153.85")


async def test_future_lesson_cannot_be_marked(office):
    await office.mark(await office.lesson(date(2026, 12, 18)), expected=409)


async def test_changed_schedule_does_not_change_past_months(office, own, travel):
    travel(date(2026, 11, 30))
    await office.teach(lesson_days(NOVEMBER))
    travel(date(2026, 12, 16))
    for weekday in ("tuesday", "saturday"):
        time = {"weekday": weekday, "start_time": "18:00", "end_time": "19:00"}
        await office.call("POST", f"/groups/{office.group}/times", time)
    await office.call("DELETE", f"/group-times/{own.ids['group_time_id']}")
    november = (await office.ledger())["items"][0]["lesson_id"]
    await office.mark(november)  # settles the old month once more
    assert await office.balance() == -600_000


# --- discounts ------------------------------------------------------------


async def test_discount_is_taken_off_the_price(office, travel):
    """M5: a discount of 10% is not a price of 10."""
    travel(date(2027, 2, 28))
    path = f"/enrollments/{await office.enrollment()}/discounts"
    body = {"kind": "percent", "value": "10", "valid_from": "2027-02-01"}
    await office.call("POST", path, body)
    await office.teach(lesson_days(FEBRUARY))
    assert await office.balance() == -540_000

    kinds = {}
    for row in (await office.ledger())["items"]:
        kinds[row["kind"]] = kinds.get(row["kind"], 0) + Decimal(row["amount"])
    assert kinds == {"charge": -600_000, "discount": 60_000}


async def test_late_discount_corrects_past_lessons(office, travel):
    travel(date(2027, 2, 28))
    await office.teach(lesson_days(FEBRUARY))
    path = f"/enrollments/{await office.enrollment()}/discounts"
    body = {"kind": "amount", "value": "120000", "valid_from": "2027-02-15"}
    created = await office.call("POST", path, body)
    assert await office.balance() == -540_000  # for six lessons out of twelve

    discount = next(d for d in created["discounts"] if d["kind"] == "amount")["id"]
    await office.call("PATCH", f"/discounts/{discount}", {"valid_to": "2027-02-19"})
    assert await office.balance() == -570_000
    await office.call("DELETE", f"/discounts/{discount}")
    assert await office.balance() == -600_000


async def test_discounts_never_exceed_the_price(office, travel):
    travel(date(2027, 2, 28))
    path = f"/enrollments/{await office.enrollment()}/discounts"
    for value in ("70", "60"):
        body = {"kind": "percent", "value": value, "valid_from": "2027-02-01"}
        await office.call("POST", path, body)
    await office.teach(lesson_days(FEBRUARY))
    assert await office.balance() == 0


# --- payments -------------------------------------------------------------


async def cash_total(session) -> Decimal:
    return (await session.exec(select(func.sum(CashEntry.amount)))).one()


async def test_cancelled_payment_restores_the_debt(office, own, session):
    """M2: the balance comes back, and so does the cash book."""
    await office.mark(own.ids["lesson_id"])
    debt, cash = await office.balance(), await cash_total(session)
    payment = await office.pay(600_000)
    assert await cash_total(session) == cash + 600_000

    cancel = f"/payments/{payment['id']}/cancel"
    result = await office.call("POST", cancel, {"reason": "Wrong student"})
    assert (result["status"], result["cancel_reason"]) == ("cancelled", "Wrong student")
    assert await office.balance() == debt
    assert await cash_total(session) == cash
    await office.call("POST", cancel, {"reason": "Again"}, expected=409)


async def test_yesterdays_payment_is_refunded_not_cancelled(office, travel):
    payment = await office.pay(100_000)
    travel(date(2026, 12, 17))
    cancel = f"/payments/{payment['id']}/cancel"
    await office.call("POST", cancel, {"reason": "Late"}, expected=409)

    body = {"student_id": office.student, "amount": "100001", "method": "cash"}
    await office.call("POST", "/payments/refund", body, expected=409)
    refund = await office.call("POST", "/payments/refund", {**body, "amount": "40000"})
    assert await office.balance() == 60_000
    await office.call("POST", f"/payments/{refund['id']}/cancel", {"reason": "No"})
    assert await office.balance() == 100_000


async def test_payments_cannot_be_edited_or_deleted(office, own):
    path = f"/payments/{own.ids['payment_id']}"
    for method in ("PUT", "PATCH", "DELETE"):
        await office.call(method, path, {"amount": "1"}, expected=405)


@pytest.mark.parametrize("amount", ["0", "-5", "0.001", "1e20", "NaN", "abc"])
async def test_strange_amounts_are_rejected(office, amount):
    await office.pay(amount, expected=422)


async def test_corrections_are_visible_and_reversible(office, own):
    path = f"/students/{office.student}/ledger"
    bonus = {"kind": "bonus", "amount": "30000", "description": "Brought a friend"}
    entry = (await office.call("POST", path, bonus))["items"][0]["id"]
    assert await office.balance() == 30_000
    await office.call("POST", path, {**bonus, "amount": "-1"}, expected=422)

    reverse = f"/ledger/{entry}/reverse"
    await office.call("POST", reverse, {"reason": "Mistake"})
    await office.call("POST", reverse, {"reason": "Mistake"}, expected=409)
    assert await office.balance() == 0
    # Charges and payments are corrected through lessons and payments.
    charge = f"/ledger/{own.ids['entry_id']}/reverse"
    await office.call("POST", charge, {"reason": "Mistake"}, expected=409)


# --- at the same time -----------------------------------------------------


async def statuses(calls) -> list[int]:
    return sorted(r.status_code for r in await asyncio.gather(*calls))


async def test_simultaneous_marks_charge_once(office, own):
    body = {"marks": [{"student_id": office.student, "status": "present"}]}
    path = f"/lessons/{own.ids['lesson_id']}/attendance"
    calls = [office.client.put(path, json=body) for _ in range(5)]
    assert await statuses(calls) == [200] * 5
    assert await office.balance() == Decimal("-46153.85")


async def test_simultaneous_marks_of_different_lessons(office, travel):
    travel(date(2027, 2, 28))
    lessons = [await office.lesson(day) for day in lesson_days(FEBRUARY)]
    body = {"marks": [{"student_id": office.student, "status": "present"}]}
    calls = [office.client.put(f"/lessons/{x}/attendance", json=body) for x in lessons]
    assert await statuses(calls) == [200] * 12
    assert await office.balance() == -600_000


async def test_payment_is_cancelled_once(office):
    payment = await office.pay(100_000)
    path = f"/payments/{payment['id']}/cancel"
    calls = [office.client.post(path, json={"reason": "x"}) for _ in range(5)]
    assert await statuses(calls) == [200, 409, 409, 409, 409]
    assert await office.balance() == 0


async def test_balance_is_refunded_once(office):
    await office.pay(100_000)
    body = {"student_id": office.student, "amount": "100000", "method": "cash"}
    calls = [office.client.post("/payments/refund", json=body) for _ in range(5)]
    assert await statuses(calls) == [201, 409, 409, 409, 409]
    assert await office.balance() == 0


async def test_last_place_is_taken_once(office, ceo, own):
    await office.call("PATCH", f"/groups/{office.group}", {"max_students": 2})
    ids = []
    for number in range(4):
        body = {
            "first_name": f"Student{number}",
            "last_name": "New",
            "branch_id": own.ids["branch_id"],
        }
        ids.append((await office.call("POST", "/students", body))["id"])
    calls = [
        ceo.post("/enrollments", json={"student_id": x, "group_id": office.group})
        for x in ids
    ]
    assert await statuses(calls) == [201, 409, 409, 409]


# --- cash desk ------------------------------------------------------------


async def test_cash_shift(office, own, log_in, session):
    await office.settings(require_cash_shift=True)
    admin = Office(await log_in(own, RoleCode.ADMIN), own)
    shift = own.ids["shift_id"]  # opened by the administrator in the factory
    payment = await admin.pay(100_000)
    assert payment["shift_id"] == shift
    await admin.pay(50_000, "terminal")
    body = {"branch_id": own.ids["branch_id"]}
    await admin.call("POST", "/cash-shifts", body, expected=409)

    closed = await admin.call(
        "POST", f"/cash-shifts/{shift}/close", {"counted_cash": "90000"}
    )
    assert (
        Decimal(closed["expected_cash"]) == 100_000
    )  # the terminal is not in the drawer
    assert Decimal(closed["counted_cash"]) == 90_000
    close = f"/cash-shifts/{shift}/close"
    await admin.call("POST", close, {"counted_cash": "0"}, expected=409)

    await admin.pay(1_000, expected=409)  # no open shift any more
    await admin.pay(1_000, "terminal")
    # The counted money must not change behind the cashier's back.
    cancel = f"/payments/{payment['id']}/cancel"
    await office.call("POST", cancel, {"reason": "Late"}, expected=409)

    opened = await admin.call("POST", "/cash-shifts", {**body, "opening_cash": "5000"})
    await admin.pay(2_000)
    closed = await admin.call(
        "POST", f"/cash-shifts/{opened['id']}/close", {"counted_cash": "7000"}
    )
    assert Decimal(closed["expected_cash"]) == 7_000


async def test_cashiers_do_not_close_each_others_shifts(office, own, log_in):
    mine = await office.call(
        "POST", "/cash-shifts", {"branch_id": own.ids["branch_id"]}
    )
    admin = Office(await log_in(own, RoleCode.ADMIN), own)
    close = f"/cash-shifts/{mine['id']}/close"
    await admin.call("POST", close, {"counted_cash": "0"}, expected=403)
    shifts = await admin.call("GET", "/cash-shifts")
    assert [s["id"] for s in shifts["items"]] == [own.ids["shift_id"]]


async def test_expenses_have_the_right_sign(office, own):
    body = {"branch_id": own.ids["branch_id"], "amount": "700", "method": "cash"}
    rent = await office.call("POST", "/cash-entries", {**body, "category": "rent"})
    income = {**body, "category": "other_income"}
    income = await office.call("POST", "/cash-entries", income)
    assert (Decimal(rent["amount"]), Decimal(income["amount"])) == (-700, 700)
    salary = {**body, "category": "salary"}
    await office.call("POST", "/cash-entries", salary, expected=422)

    reverse = f"/cash-entries/{rent['id']}/reverse"
    back = await office.call("POST", reverse, {"reason": "Mistake"})
    assert Decimal(back["amount"]) == 700
    await office.call("POST", reverse, {"reason": "Mistake"}, expected=409)
    reverse = f"/cash-entries/{back['id']}/reverse"
    await office.call("POST", reverse, {"reason": "Mistake"}, expected=409)


async def test_entries_of_payments_are_reversed_by_the_payment(office, session):
    payment = await office.pay(100)
    statement = select(CashEntry.id).where(
        CashEntry.payment_id == uuid.UUID(payment["id"])
    )
    entry = (await session.exec(statement)).one()
    path = f"/cash-entries/{entry}/reverse"
    await office.call("POST", path, {"reason": "x"}, expected=409)


async def test_payroll(office, own, session):
    path = f"/payrolls/{own.ids['payroll_id']}"
    pay = {"branch_id": own.ids["branch_id"], "method": "transfer"}
    await office.call("POST", f"{path}/pay", pay, expected=409)  # not approved
    lines = [
        {"kind": "base", "amount": "1000000"},
        {"kind": "advance", "amount": "-300000"},
    ]
    wrong = [{"kind": "penalty", "amount": "5"}]
    await office.call("PUT", path, {"lines": wrong}, expected=422)
    payroll = await office.call("PUT", path, {"lines": lines})
    assert Decimal(payroll["total"]) == 700_000

    await office.call("POST", f"{path}/approve")
    await office.call("PUT", path, {"lines": lines}, expected=409)
    cash = await cash_total(session)
    calls = [office.client.post(f"{path}/pay", json=pay) for _ in range(3)]
    assert await statuses(calls) == [200, 409, 409]
    assert await cash_total(session) == cash - 700_000
    await office.call("DELETE", path, expected=409)


async def test_balance_is_the_sum_of_the_ledger(office, own, session, travel):
    """After everything that can happen, for every student."""
    travel(date(2027, 2, 28))
    lessons = await office.teach(lesson_days(FEBRUARY)[:5])
    payment = await office.pay(250_000)
    await office.pay(90_000, "terminal", own.free_student)
    await office.call("POST", f"/payments/{payment['id']}/cancel", {"reason": "x"})
    await office.mark(lessons[1], "excused")
    await office.call("POST", f"/lessons/{lessons[2]}/cancel", {"reason": "x"})
    sums = await session.exec(
        select(LedgerEntry.student_id, func.sum(LedgerEntry.amount)).group_by(
            LedgerEntry.student_id
        )
    )
    for student, total in sums:
        assert await office.balance(str(student)) == total
