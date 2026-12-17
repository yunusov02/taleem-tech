"""What teachers earn. In November 2026 the group of `own` has 13 lessons of 1.5 hours.

Ali comes to 12 of them and is excused once (nobody pays for that), Vali joins on the
16th and comes to 7. Both pay 600 000 a month.
"""

from datetime import date
from decimal import Decimal

import pytest
from sqlmodel import func, select

from apps.finance.models import CashEntry
from apps.types import RoleCode
from tests.test_money import NOVEMBER, Office, lesson_days, statuses
from tests.test_queries import cost

DAYS = lesson_days(NOVEMBER)
DECEMBER = date(2026, 12, 1)


class Accounts(Office):
    def __init__(self, client, world):
        super().__init__(client, world)
        self.teacher = world.ids["staff_id"]

    async def rule(self, kind, value, staff=None, **extra) -> str:
        body = {"kind": kind, "value": str(value), "valid_from": "2026-11-01", **extra}
        path = f"/staff/{staff or self.teacher}/salary-rules"
        return (await self.call("POST", path, body))["id"]

    async def november(self) -> list[str]:
        """The month from the top of this file. Gives the lessons."""
        vali = {
            "student_id": self.world.free_student,
            "group_id": self.group,
            "joined_on": "2026-11-16",
        }
        await self.call("POST", "/enrollments", vali)
        lessons = []
        for day in DAYS:
            lesson = await self.lesson(day)
            lessons.append(lesson)
            await self.mark(lesson, "excused" if day == DAYS[0] else "present")
            if day >= date(2026, 11, 16):
                await self.mark(lesson, student=self.world.free_student)
        return lessons

    async def count(self, period=NOVEMBER, **extra):
        await self.call("POST", "/payrolls/count", {"period": str(period), **extra})

    async def sheet(self, period=NOVEMBER, staff=None) -> dict:
        staff = staff or self.teacher
        path = f"/payrolls?staff_id={staff}&period={period}"
        (document,) = (await self.call("GET", path))["items"]
        return document

    async def details(self, period=NOVEMBER, staff=None) -> dict:
        path = f"/payrolls/details/{staff or self.teacher}?period={period}"
        return await self.call("GET", path)

    async def amounts(self, period=NOVEMBER, staff=None) -> list[tuple[str, int]]:
        lines = (await self.sheet(period, staff))["lines"]
        return [(line["kind"], int(Decimal(line["amount"]))) for line in lines]


@pytest.fixture
async def accounts(ceo, own) -> Accounts:
    accounts = Accounts(ceo, own)
    # The sheet and the rule of the factory are for other tests.
    await accounts.call("DELETE", f"/payrolls/{own.ids['payroll_id']}")
    await accounts.call("DELETE", f"/salary-rules/{own.ids['salary_rule_id']}")
    return accounts


async def salaries(session) -> Decimal:
    statement = select(func.coalesce(func.sum(CashEntry.amount), 0))
    return (await session.exec(statement.where(CashEntry.category == "salary"))).one()


@pytest.mark.parametrize(
    ("kind", "value", "amount", "quantity"),
    [
        ("fixed", 3_000_000, 3_000_000, 1),
        ("percent", 40, 350_769, 876_923.08),  # 40% of 600 000 * 19/13
        ("per_lesson", 80_000, 1_040_000, 13),
        ("per_hour", 50_000, 975_000, 19.5),
        ("per_student", 60_000, 87_692, 1.46),  # 19/13 of a month
        ("per_visit", 5_000, 95_000, 19),
    ],
)
async def test_formulas(accounts, kind, value, amount, quantity):
    await accounts.november()
    await accounts.rule(kind, value)
    await accounts.count()
    (line,) = (await accounts.sheet())["lines"]
    assert Decimal(line["amount"]) == amount
    assert float(line["quantity"]) == quantity
    assert line["rule"]["kind"] == kind
    # Lesson by lesson and student by student it is the same money.
    (earning,) = (await accounts.details())["earnings"]
    assert Decimal(earning["amount"]) == amount
    if kind != "fixed":
        assert line["group"]["id"] == accounts.group
        assert len(earning["lessons"]) == 13
        by_lesson = sum(Decimal(row["amount"]) for row in earning["lessons"])
        assert abs(by_lesson - amount) < 1
    if kind in ("percent", "per_student", "per_visit"):
        assert [row["name"] for row in earning["students"]] == [
            "Ali Valiyev",
            "Vali Aliyev",
        ]
        by_student = sum(Decimal(row["amount"]) for row in earning["students"])
        assert abs(by_student - amount) < 1


async def test_percent_of_what_was_paid(accounts):
    """The teacher gets the rest when the student brings the money, a month later."""
    await accounts.november()
    await accounts.rule("percent_paid", 40)
    await accounts.count()
    assert await accounts.amounts() == [("base", 40_000)]  # Vali has paid 100 000

    ali = 600_000 * 12 // 13  # what the lessons of Ali cost
    await accounts.pay(ali // 2)
    await accounts.count()
    assert await accounts.amounts() == [("base", 150_769)]
    await accounts.call("POST", f"/payrolls/{(await accounts.sheet())['id']}/approve")

    await accounts.pay(600_000)  # more than is needed
    await accounts.count(DECEMBER)
    assert await accounts.amounts(DECEMBER) == [("correction", 110_769)]
    await accounts.count(DECEMBER)
    assert await accounts.amounts(DECEMBER) == [("correction", 110_769)]


async def test_money_covers_the_oldest_lessons_first(accounts):
    await accounts.rule("percent_paid", 50)
    await accounts.teach(DAYS)
    await accounts.teach([date(2026, 12, 2), date(2026, 12, 4)])
    await accounts.pay(600_000)  # November, and nothing of December
    await accounts.count()
    await accounts.count(DECEMBER)
    assert await accounts.amounts() == [("base", 300_000)]
    assert (await accounts.details(DECEMBER))["earnings"][0]["amount"] == "0.00"


async def test_a_substitute_is_paid_for_the_lessons_they_held(accounts, own):
    lessons = await accounts.november()
    other = own.staff[RoleCode.MANAGER]
    change = {"substitute_teacher_id": other}
    await accounts.call("PATCH", f"/lessons/{lessons[3]}", change)
    await accounts.rule("per_lesson", 80_000)
    await accounts.rule("per_lesson", 100_000, staff=other)
    await accounts.count()
    assert await accounts.amounts() == [("base", 960_000)]
    assert await accounts.amounts(staff=other) == [("base", 100_000)]
    (earning,) = (await accounts.details(staff=other))["earnings"]
    assert [row["is_substitute"] for row in earning["lessons"]] == [True]


async def test_a_rule_for_the_group_comes_before_the_general_one(accounts):
    await accounts.november()
    await accounts.rule("per_lesson", 80_000)
    await accounts.rule("fixed", 1_000_000)  # on top of the lessons
    await accounts.rule("per_hour", 10_000, group_id=accounts.group)
    await accounts.count()
    assert await accounts.amounts() == [("base", 1_000_000), ("base", 195_000)]


async def test_rules_count_only_on_their_days(accounts):
    await accounts.november()
    await accounts.rule("per_lesson", 10_000, valid_to="2026-11-15")
    await accounts.rule("per_lesson", 20_000, valid_from="2026-11-16")
    await accounts.rule("fixed", 3_000_000, valid_from="2026-11-16")
    await accounts.count()
    expected = {("base", 60_000), ("base", 140_000), ("base", 1_500_000)}
    assert set(await accounts.amounts()) == expected


async def test_lessons_that_nobody_marked_are_not_counted(accounts):
    await accounts.rule("per_lesson", 80_000)
    await accounts.lesson(DAYS[0])
    await accounts.teach(DAYS[1:3])
    details = await accounts.details()
    assert details["unmarked"] == 1
    assert Decimal(details["earnings"][0]["amount"]) == 160_000
    assert details["payroll"] is None


async def test_from_the_count_to_the_money(accounts, own, session):
    await accounts.november()
    await accounts.rule("per_lesson", 100_000)
    pay = {"branch_id": own.ids["branch_id"], "method": "transfer"}
    advance = {
        **pay,
        "staff_id": accounts.teacher,
        "period": "2026-11-20",
        "amount": "300000",
    }
    sheet = await accounts.call("POST", "/payrolls/advances", advance)
    assert await salaries(session) == -300_000
    path = f"/payrolls/{sheet['id']}"
    await accounts.call("POST", f"{path}/approve", expected=409)  # below zero
    await accounts.call("DELETE", path, expected=409)  # money was given

    lines = [
        {"kind": "bonus", "amount": "200000", "description": "Olympiad"},
        {"kind": "penalty", "amount": "-50000"},
    ]
    await accounts.call("PUT", path, {"lines": lines})
    for _ in range(2):  # counting again changes only the counted lines
        await accounts.count()
        assert sorted(await accounts.amounts()) == [
            ("advance", -300_000),
            ("base", 1_300_000),
            ("bonus", 200_000),
            ("penalty", -50_000),
        ]
    await accounts.call("POST", f"{path}/approve")
    await accounts.call("POST", "/payrolls/advances", advance, expected=409)
    calls = [accounts.client.post(f"{path}/pay", json=pay) for _ in range(3)]
    assert await statuses(calls) == [200, 409, 409]
    assert await salaries(session) == -1_450_000

    # Twice back: the money returns, but not the advance.
    back = {"reason": "Wrong person"}
    sheet = await accounts.call("POST", f"{path}/step-back", back)
    assert (sheet["status"], await salaries(session)) == ("approved", -300_000)
    sheet = await accounts.call("POST", f"{path}/step-back", back)
    assert (sheet["status"], sheet["approved_at"]) == ("draft", None)
    await accounts.call("POST", f"{path}/step-back", back, expected=409)

    # It can be paid again, and only once.
    await accounts.call("POST", f"{path}/approve")
    await accounts.call("POST", f"{path}/pay", pay)
    assert await salaries(session) == -1_450_000
    sheet = await accounts.call("POST", f"{path}/step-back", back)
    assert await salaries(session) == -300_000


async def test_an_advance_can_be_cancelled(accounts, own, session):
    advance = {
        "staff_id": accounts.teacher,
        "period": "2026-11-01",
        "amount": "300000",
        "branch_id": own.ids["branch_id"],
        "method": "cash",
    }
    sheet = await accounts.call("POST", "/payrolls/advances", advance)
    (line,) = sheet["lines"]
    path = f"/payrolls/{sheet['id']}/advances"
    cancel = {"reason": "Not given"}
    await accounts.call("POST", f"{path}/{sheet['id']}/cancel", cancel, expected=404)
    sheet = await accounts.call("POST", f"{path}/{line['id']}/cancel", cancel)
    assert sheet["lines"] == []
    assert await salaries(session) == 0
    await accounts.call("DELETE", f"/payrolls/{sheet['id']}")


async def test_a_lesson_corrected_after_the_pay_changes_the_next_month(accounts):
    lessons = await accounts.november()
    await accounts.rule("per_visit", 10_000)
    await accounts.count()
    sheet = await accounts.sheet()
    assert Decimal(sheet["total"]) == 190_000
    await accounts.call("POST", f"/payrolls/{sheet['id']}/approve")

    await accounts.mark(lessons[5], "absent")
    await accounts.count()
    assert Decimal((await accounts.sheet())["total"]) == 190_000  # it is closed
    await accounts.count(DECEMBER)
    (line,) = (await accounts.sheet(DECEMBER))["lines"]
    assert (line["kind"], line["earned_for"]) == ("correction", "2026-11-01")
    assert Decimal(line["amount"]) == -10_000

    await accounts.mark(lessons[5])  # it was right after all
    await accounts.count(DECEMBER)
    assert (await accounts.sheet(DECEMBER))["lines"] == []


async def test_counting_one_person_leaves_the_others_alone(accounts, own):
    manager = own.staff[RoleCode.MANAGER]
    await accounts.rule("fixed", 1_000_000)
    await accounts.rule("fixed", 2_000_000, staff=manager)
    await accounts.count(staff_ids=[manager])
    sheets = (await accounts.call("GET", "/payrolls"))["items"]
    assert [sheet["staff"]["id"] for sheet in sheets] == [manager]


async def test_a_used_rule_is_ended_not_deleted(accounts):
    rule = await accounts.rule("fixed", 1_000_000)
    await accounts.count()
    path = f"/payrolls/{(await accounts.sheet())['id']}"
    await accounts.call("POST", f"{path}/approve")
    await accounts.call("DELETE", f"/salary-rules/{rule}", expected=409)
    await accounts.call("PATCH", f"/salary-rules/{rule}", {"valid_to": "2026-11-30"})


async def test_everybody_sees_only_their_own_pay(accounts, own, log_in):
    await accounts.november()
    await accounts.rule("per_lesson", 80_000)
    await accounts.rule("fixed", 9_000_000, staff=own.staff[RoleCode.MANAGER])
    await accounts.count()
    teacher = Office(await log_in(own, RoleCode.TEACHER), own)
    mine = await teacher.call("GET", "/my-pay?period=2026-11-20")
    assert Decimal(mine["payroll"]["total"]) == 1_040_000
    assert [len(earning["lessons"]) for earning in mine["earnings"]] == [13]
    await teacher.call("GET", "/payrolls", expected=403)
    path = f"/payrolls/details/{own.staff[RoleCode.MANAGER]}?period=2026-11-01"
    await teacher.call("GET", path, expected=403)


async def test_the_number_of_queries_does_not_grow(accounts):
    await accounts.rule("percent_paid", 40)
    path = f"/payrolls/details/{accounts.teacher}?period=2026-11-01"
    await accounts.teach(DAYS[:1])
    await accounts.pay(600_000)
    few = await cost(accounts.client.get(path))
    await accounts.teach(DAYS[1:])
    await accounts.new_group(teacher_id=accounts.teacher, started_on="2026-11-01")
    await accounts.teach(lesson_days(NOVEMBER, weekdays=(1,)))
    assert len((await accounts.details())["earnings"]) == 2
    assert len(await cost(accounts.client.get(path))) == len(few)


async def test_the_whole_month_at_once(accounts, own, session):
    people = [own.staff[role] for role in (RoleCode.MANAGER, RoleCode.HR)]
    for staff in people:
        await accounts.rule("fixed", 1_000_000, staff=staff)
    await accounts.rule("fixed", 1_000_000)
    month = {"period": "2026-11-01"}
    pay = {"branch_id": own.ids["branch_id"], "method": "transfer"}
    await accounts.count()
    # This one has had more than they have earned: a person must look at it.
    advance = {**pay, **month, "staff_id": accounts.teacher, "amount": "1500000"}
    await accounts.call("POST", "/payrolls/advances", advance)

    assert await accounts.call("POST", "/payrolls/pay", {**pay, **month}) == {
        "count": 0
    }
    assert await accounts.call("POST", "/payrolls/approve", month) == {"count": 2}
    calls = [
        accounts.client.post("/payrolls/pay", json={**pay, **month}) for _ in range(2)
    ]
    assert await statuses(calls) == [200, 200]
    assert await salaries(session) == -3_500_000
    assert [(await accounts.sheet(staff=staff))["status"] for staff in people] == [
        "paid",
        "paid",
    ]
    assert (await accounts.sheet())["status"] == "draft"
