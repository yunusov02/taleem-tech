"""The cash book, the plan and the profit. The lessons are those of tests/test_pay.py:
in November Ali and Vali owe 553 846 + 323 077 = 876 923."""

from datetime import date
from decimal import Decimal

import pytest

from apps.types import RoleCode
from tests.test_money import Office, lesson_days
from tests.test_pay import NOVEMBER, Accounts
from tests.test_queries import cost

INCOME = 876_923


class Books(Accounts):
    async def spend(self, amount, category="rent", branch=None, **extra) -> dict:
        body = {
            "branch_id": branch or self.world.ids["branch_id"],
            "category": category,
            "amount": str(amount),
            "method": "transfer",
            **extra,
        }
        return await self.call("POST", "/cash-entries", body)

    async def profit(self, month="2026-11-01", branch=None) -> dict:
        path = f"/finance/profit?month={month}"
        page = await self.call("GET", path + (f"&branch_id={branch}" if branch else ""))
        numbers = {
            row["category"]: (
                int(Decimal(row["amount"])),
                row["plan"] and int(Decimal(row["plan"])),
            )
            for row in page["rows"]
        }
        assert Decimal(page["income"]) - Decimal(page["expense"]) == Decimal(
            page["profit"]
        )
        assert len(page["months"]) == 6
        last = page["months"][-1]
        assert (last["income"], last["expense"]) == (page["income"], page["expense"])
        return {**page, "rows": numbers}


@pytest.fixture
async def books(ceo, own) -> Books:
    books = Books(ceo, own)
    await books.call("DELETE", f"/payrolls/{own.ids['payroll_id']}")
    await books.call("DELETE", f"/salary-rules/{own.ids['salary_rule_id']}")
    return books


async def test_profit_counts_what_was_earned_in_the_month(books, own):
    await books.november()
    await books.rule("per_lesson", 80_000)
    november = {"period": "2026-11-15"}
    rent = await books.spend(500_000, **november)  # paid in December
    await books.spend(50_000, "other_income", **november)
    await books.spend(70_000, "internet")  # for December
    for category in ("owner_in", "owner_out"):
        await books.spend(9_000_000, category, **november)

    page = await books.profit()
    assert page["rows"] == {
        "student_payment": (INCOME, None),
        "salary": (1_040_000, None),  # nobody has counted the month yet
        "other_income": (50_000, None),
        "rent": (500_000, None),
    }
    assert Decimal(page["profit"]) == INCOME + 50_000 - 1_040_000 - 500_000
    assert Decimal(page["received"]) == 0

    # The sheet says the same, and what is written there by hand counts as well.
    await books.count()
    advance = {
        "staff_id": books.teacher,
        "branch_id": own.ids["branch_id"],
        "method": "cash",
        "amount": "300000",
        "period": "2026-11-01",
    }
    await books.call("POST", "/payrolls/advances", advance)
    sheet = await books.sheet()
    bonus = [{"kind": "bonus", "amount": "100000"}]
    await books.call("PUT", f"/payrolls/{sheet['id']}", {"lines": bonus})
    assert (await books.profit())["rows"]["salary"] == (1_140_000, None)

    december = await books.profit("2026-12-01")
    assert december["rows"]["internet"] == (70_000, None)
    assert december["rows"]["rent"] == (5_000, None)  # from the factory
    assert Decimal(december["received"]) == 100_000

    # A mistake disappears from the month it was counted in.
    await books.call("POST", f"/cash-entries/{rent['id']}/reverse", {"reason": "x"})
    assert "rent" not in (await books.profit())["rows"]
    assert (await books.profit("2026-12-01"))["rows"]["rent"] == (5_000, None)


async def test_profit_of_one_branch(books, own):
    await books.november()
    await books.rule("per_lesson", 80_000)
    await books.rule("fixed", 3_000_000, staff=own.staff[RoleCode.MANAGER])
    second = (await books.call("GET", "/branches"))["items"]
    second = next(b["id"] for b in second if b["id"] != own.ids["branch_id"])
    november = {"period": "2026-11-01"}
    await books.spend(500_000, **november)
    await books.spend(200_000, branch=second, **november)

    assert (await books.profit())["rows"]["rent"] == (700_000, None)
    assert (await books.profit())["rows"]["salary"] == (4_040_000, None)
    page = await books.profit(branch=own.ids["branch_id"])
    assert page["rows"]["rent"] == (500_000, None)
    assert page["rows"]["salary"] == (1_040_000, None)
    assert Decimal(page["common_salaries"]) == 3_000_000
    page = await books.profit(branch=second)
    assert page["rows"] == {"rent": (200_000, None)}


async def test_the_plan(books, own):
    branch = own.ids["branch_id"]

    async def plan(branch_id=None, **amounts):
        lines = [{"category": key, "amount": str(v)} for key, v in amounts.items()]
        body = {"month": "2026-11-20", "branch_id": branch_id, "lines": lines}
        await books.call("PUT", "/finance/budget", body)

    await plan(branch, rent=400_000)
    assert (await books.profit())["rows"]["rent"] == (0, 400_000)  # of its branches
    await plan(rent=1_000_000, student_payment=5_000_000)
    assert (await books.profit())["rows"] == {
        "student_payment": (0, 5_000_000),
        "rent": (0, 1_000_000),
    }
    assert (await books.profit(branch=branch))["rows"] == {"rent": (0, 400_000)}
    await plan(salary=10_000_000)  # what is left out is no longer planned
    assert (await books.profit())["rows"] == {"salary": (0, 10_000_000)}
    assert (await books.profit("2026-12-01"))["rows"]["rent"] == (5_000, None)

    wrong = [{"category": "transfer", "amount": "5"}]
    body = {"month": "2026-11-01", "lines": wrong}
    await books.call("PUT", "/finance/budget", body, expected=422)


async def test_profit_of_groups(books, own):
    """Two groups share 900 000 of rent by their hours: 13 * 1.5 and 4 * 1.5."""
    await books.november()
    await books.rule("per_lesson", 50_000)
    first = books.group
    await books.new_group(teacher_id=books.teacher, started_on="2026-11-01")
    await books.teach(lesson_days(NOVEMBER, weekdays=(1,)))
    await books.spend(850_000, period="2026-11-01")
    # An advertisement and a fixed pay are common costs as well.
    await books.rule("fixed", 50_000, staff=own.staff[RoleCode.MARKETING])

    page = await books.call("GET", "/finance/groups?month=2026-11-30")
    assert Decimal(page["common"]) == 900_000
    groups = {row["id"]: row for row in page["groups"]}
    assert len(groups) == 2
    row = groups[first]
    assert (row["students"], row["lessons"]) == (2, 13)
    common = round(900_000 * 13 / 17)
    assert Decimal(row["income"]) == INCOME
    assert Decimal(row["teacher"]) == 650_000
    assert Decimal(row["common"]) == common
    assert Decimal(row["profit"]) == INCOME - 650_000 - common
    # The groups together are the whole month.
    total = sum(Decimal(row["profit"]) for row in page["groups"])
    assert abs(total - Decimal((await books.profit())["profit"])) <= 1
    profits = [Decimal(row["profit"]) for row in page["groups"]]
    assert profits == sorted(profits)


async def test_reports_do_not_run_a_query_for_every_group(books):
    paths = ["/finance/profit?month=2026-11-01", "/finance/groups?month=2026-11-01"]
    await books.november()
    await books.rule("per_lesson", 50_000)
    few = [len(await cost(books.client.get(path))) for path in paths]
    await books.new_group(teacher_id=books.teacher, started_on="2026-11-01")
    await books.teach(lesson_days(NOVEMBER, weekdays=(1,)))
    assert [len(await cost(books.client.get(path))) for path in paths] == few


async def test_the_manager_does_not_see_the_pay_of_a_teacher(books, own, log_in):
    manager = Office(await log_in(own, RoleCode.MANAGER), own)
    await manager.call("GET", "/finance/profit")
    await manager.call("GET", "/finance/groups", expected=403)


async def test_money_between_cash_boxes(books, own):
    branch = own.ids["branch_id"]

    async def summary(query="") -> tuple[int, int, dict]:
        page = await books.call("GET", f"/cash-entries/summary{query}")
        balances = {
            row["method"]: int(Decimal(row["amount"])) for row in page["balances"]
        }
        return int(Decimal(page["income"])), int(Decimal(page["expense"])), balances

    assert await summary() == (100_000, 5_000, {"cash": 95_000})
    move = {
        "source": {"branch_id": branch, "method": "cash"},
        "target": {"branch_id": branch, "method": "transfer"},
        "amount": "60000",
    }
    await books.call("POST", "/cash-entries/transfer", move)
    balances = {"cash": 35_000, "transfer": 60_000}
    assert await summary() == (100_000, 5_000, balances)
    await books.spend(10_000, "owner_out")
    balances["transfer"] = 50_000
    assert await summary() == (100_000, 15_000, balances)
    assert await summary("?category=rent") == (0, 5_000, balances)

    entries = await books.call("GET", "/cash-entries?category=transfer")
    assert entries["total"] == 2
    path = f"/cash-entries/{entries['items'][0]['id']}/reverse"
    await books.call("POST", path, {"reason": "x"}, expected=409)
    move["target"] = move["source"]
    await books.call("POST", "/cash-entries/transfer", move, expected=422)


async def test_transfers_are_in_the_open_shift(books, own):
    branch = own.ids["branch_id"]
    shift = await books.call("POST", "/cash-shifts", {"branch_id": branch})
    await books.pay(100_000)
    move = {
        "source": {"branch_id": branch, "method": "cash"},
        "target": {"branch_id": branch, "method": "transfer"},
        "amount": "80000",
    }
    await books.call("POST", "/cash-entries/transfer", move)
    path = f"/cash-shifts/{shift['id']}/close"
    closed = await books.call("POST", path, {"counted_cash": "20000"})
    assert Decimal(closed["expected_cash"]) == 20_000


async def test_the_cash_book_says_whose_money_it_is(books, own):
    entries = (await books.call("GET", "/cash-entries"))["items"]
    about = {entry["category"]: entry["about"] for entry in entries}
    assert about == {"student_payment": "Vali Aliyev", "rent": None}
    entry = await books.spend(10, "internet")
    assert entry["created_by"]["name"] == "Ceo Own"


@pytest.mark.parametrize(
    ("frequency", "still_paid", "due_again"),
    [
        ("daily", date(2026, 12, 16), date(2026, 12, 17)),
        ("weekly", date(2026, 12, 20), date(2026, 12, 21)),
        ("monthly", date(2026, 12, 31), date(2027, 1, 1)),
        ("quarterly", date(2026, 12, 31), date(2027, 1, 1)),
        ("annual", date(2026, 12, 31), date(2027, 1, 1)),
    ],
)
async def test_repeating_expenses(books, own, travel, frequency, still_paid, due_again):
    body = {
        "branch_id": own.ids["branch_id"],
        "name": "Security",
        "amount": "100",
        "category": "security",
        "frequency": frequency,
    }
    template = await books.call("POST", "/expense-templates", body)
    assert (template["is_due"], template["paid_on"]) == (True, None)

    async def is_due() -> bool:
        rows = (await books.call("GET", "/expense-templates"))["items"]
        return next(row["is_due"] for row in rows if row["id"] == template["id"])

    entry = await books.spend(100, "security", expense_template_id=template["id"])
    assert not await is_due()
    await books.call("POST", f"/cash-entries/{entry['id']}/reverse", {"reason": "x"})
    assert await is_due()
    await books.spend(100, "security", expense_template_id=template["id"])
    travel(still_paid)
    assert not await is_due()
    travel(due_again)
    assert await is_due()


async def test_rent_paid_for_another_month(books, own):
    template = own.ids["template_id"]

    async def is_due() -> bool:
        (row,) = (await books.call("GET", "/expense-templates"))["items"]
        return row["is_due"]

    # In December for November: December itself is not paid yet.
    await books.spend(5_000, expense_template_id=template, period="2026-11-01")
    assert await is_due()
    await books.spend(5_000, expense_template_id=template, period="2026-12-01")
    assert not await is_due()
