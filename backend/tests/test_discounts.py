"""Discounts by a rule, paying ahead, refunds and frozen places."""

import asyncio
from datetime import date, time
from decimal import Decimal

import pytest
from sqlmodel import select

from apps.messaging.models import Message
from apps.types import MessageKind, RoleCode
from apps.worker import refresh_all, send_all
from tests.conftest import TODAY
from tests.test_messages import MOTHER, mother, world  # noqa: F401
from tests.test_money import FEBRUARY, Office, lesson_days

DECEMBER = date(2026, 12, 1)  # 13 lessons


class Family(Office):
    """Ali studies since September. Vali is his brother and comes later."""

    @property
    def brother(self) -> str:
        return self.world.free_student

    async def rule(self, reason="sibling", value=10, **extra) -> dict:
        body = {"reason": reason, "name": "Aka-uka", "kind": "percent", **extra}
        return await self.call("POST", "/discount-rules", {**body, "value": str(value)})

    async def same_mother(self) -> None:
        body = {"full_name": "Valijon", "phone_number": MOTHER, "relation": "mother"}
        await self.call("POST", f"/students/{self.brother}/guardians", body)

    async def enroll(self, student=None, joined_on="2026-12-16", **extra) -> str:
        body = {"student_id": student or self.brother, "group_id": self.group}
        extra.setdefault("expected", (201,))
        expected = extra.pop("expected")
        body |= {"joined_on": joined_on, **extra}
        place = await self.call("POST", "/enrollments", body, expected=expected)
        return place.get("id") or place["code"]

    async def place(self, student=None) -> dict:
        path = (
            f"/enrollments?group_id={self.group}&student_id={student or self.student}"
        )
        return (await self.call("GET", path))["items"][0]

    async def discounts(self, student=None) -> list[tuple]:
        rows = (await self.place(student))["discounts"]
        return [
            (int(Decimal(row["value"])), row["valid_from"], row["valid_to"])
            for row in rows
            if row["reason"]
        ]


@pytest.fixture
async def family(ceo, own) -> Family:
    family = Family(ceo, own)
    # The rule of the factory is for other tests.
    await family.call("DELETE", f"/discount-rules/{own.ids['discount_rule_id']}")
    return family


# --- brothers and sisters -------------------------------------------------


async def test_second_child_gets_the_discount(family):
    await family.rule()
    await family.enroll()
    assert await family.discounts(family.brother) == []  # nobody knows yet
    await family.same_mother()
    assert await family.discounts(family.brother) == [(10, "2026-12-16", None)]
    assert await family.discounts() == []  # the first one pays in full

    await family.mark(await family.lesson(TODAY), student=family.brother)
    # 600 000 / 13 = 46 154 and a tenth of it less. The factory has paid 100 000.
    assert await family.balance(family.brother) == 100_000 - 46_154 + 4_615


async def test_everyone_and_lessons_of_this_month(family):
    """The rule is set on the 16th but is meant from the beginning of the month."""
    await family.same_mother()
    await family.enroll(joined_on="2026-12-09")
    await family.teach([date(2026, 12, 7), date(2026, 12, 9)])
    await family.mark(await family.lesson(date(2026, 12, 9)), student=family.brother)
    before = await family.balance()
    await family.rule(for_everyone=True, starts_on="2026-10-01")
    # Together since the 9th.
    for student in (family.student, family.brother):
        assert await family.discounts(student) == [(10, "2026-12-09", None)]
    assert await family.balance() == before + 4_615


async def test_discount_ends_with_the_reason(family, travel):
    await family.same_mother()
    await family.enroll(joined_on="2026-12-01")
    rule = await family.rule(starts_on="2026-12-01")
    assert await family.discounts(family.brother) == [(10, "2026-12-01", None)]

    # Another size: lessons before today keep the old one.
    path = f"/discount-rules/{rule['id']}"
    changed = await family.call("PATCH", path, {"value": "20"})
    assert (changed["value"], changed["used"]) == ("20.00", 1)
    assert await family.discounts(family.brother) == [
        (10, "2026-12-01", "2026-12-15"),
        (20, "2026-12-16", None),
    ]
    travel(date(2026, 12, 20))
    leave = f"/enrollments/{await family.enrollment()}/leave"
    await family.call("POST", leave, {"left_on": "2026-12-19"})
    assert (await family.discounts(family.brother))[1] == (
        20,
        "2026-12-16",
        "2026-12-19",
    )
    # He is back: they are two again, and nothing is given twice.
    await family.enroll(family.student, "2026-12-20")
    await refresh_all()
    assert (await family.discounts(family.brother))[2:] == [(20, "2026-12-20", None)]
    await family.call("DELETE", path)
    assert len(await family.discounts(family.brother)) == 2
    assert await family.call("GET", "/discount-rules") == []


async def test_what_a_person_took_away_stays_away(family):
    await family.rule()
    await family.same_mother()
    await family.enroll()
    (discount,) = (await family.place(family.brother))["discounts"]
    await family.call("DELETE", f"/discounts/{discount['id']}")
    await refresh_all()
    assert await family.discounts(family.brother) == []


async def test_transfer_keeps_who_was_first(family, own):
    await family.rule()
    await family.same_mother()
    await family.enroll()
    old = family.group
    body = {"name": "Group B", "branch_id": own.ids["branch_id"]}
    body |= {"course_id": own.ids["course_id"], "price": "600000"}
    new = (await family.call("POST", "/groups", body))["id"]
    for student in (family.student, family.brother):
        path = f"/enrollments/{(await family.place(student))['id']}/transfer"
        await family.call("POST", path, {"group_id": new})
    family.group = new
    assert await family.discounts() == []
    assert await family.discounts(family.brother) == [(10, "2026-12-16", None)]
    family.group = old
    await refresh_all()
    assert await family.discounts() == []


# --- promo codes ----------------------------------------------------------


async def test_promo_code(family, own, log_in):
    rule = await family.rule(
        "promo", 25, code="yangi-yil", months=2, max_uses=1, name="Yangi yil"
    )
    assert rule["code"] == "YANGI-YIL"
    refused = await family.enroll(promo_code="nima", expected=404)
    assert refused == "promo_unknown"
    assert (await family.call("GET", f"/enrollments?student_id={family.brother}"))[
        "total"
    ] == 0  # all of it or nothing

    # The office needs no right to change prices for it.
    admin = Family(await log_in(own, RoleCode.ADMIN), own)
    await admin.enroll(promo_code=" yangi-yil ")
    assert await family.discounts(family.brother) == [(25, "2026-12-16", "2027-02-15")]
    path = f"/enrollments/{await family.enrollment()}/promo-code"
    error = await family.call("POST", path, {"code": "YANGI-YIL"}, expected=409)
    assert error["code"] == "promo_over"  # one student only
    assert (await family.call("GET", "/discount-rules"))[0]["used"] == 1
    await admin.call("GET", "/discount-rules", expected=403)


async def test_promo_code_is_used_once(family, travel):
    await family.rule("promo", 10, code="BIR", name="Bir")
    await family.rule("promo", 10, code="IKKI", name="Ikki", ends_on="2026-12-20")
    path = f"/enrollments/{await family.enrollment()}/promo-code"
    await family.call("POST", path, {"code": "bir"})
    for code in ("bir", "ikki"):
        error = await family.call("POST", path, {"code": code}, expected=409)
        assert error["code"] == "promo_used"
    assert await family.discounts() == [(10, "2026-12-01", None)]
    travel(date(2026, 12, 21))
    error = await family.enroll(promo_code="ikki", expected=409)
    assert error == "promo_over"
    body = {"reason": "promo", "name": "Yana", "code": "bir", "value": "1"}
    error = await family.call(
        "POST", "/discount-rules", {**body, "kind": "amount"}, expected=409
    )
    assert error["code"] == "promo_code_taken"


async def test_last_promo_code_at_the_same_time(family):
    await family.rule("promo", 10, code="BIR", name="Bir", max_uses=1)
    brother = await family.enroll()
    paths = [
        f"/enrollments/{place}/promo-code"
        for place in (await family.enrollment(), brother)
    ]
    answers = await asyncio.gather(
        *(family.client.post(path, json={"code": "BIR"}) for path in paths)
    )
    assert sorted(answer.status_code for answer in answers) == [200, 409]


@pytest.mark.parametrize(
    "body",
    [
        {"reason": "promo"},
        {"reason": "sibling", "code": "ABC"},
        {"reason": "prepayment"},
        {"reason": "sibling", "value": "101"},
    ],
)
async def test_rules_make_sense(family, body):
    rule = {"name": "Rule", "kind": "percent", "value": "10"}
    await family.call("POST", "/discount-rules", {**rule, **body}, expected=422)


async def test_one_rule_for_siblings(family):
    await family.rule()
    body = {"reason": "sibling", "name": "Yana", "kind": "percent", "value": "5"}
    error = await family.call("POST", "/discount-rules", body, expected=409)
    assert error["code"] == "sibling_rule_exists"


# --- paying ahead ---------------------------------------------------------


async def offers(family) -> list[dict]:
    return await family.call("GET", f"/students/{family.student}/prepayment")


async def test_paying_ahead(family, travel):
    travel(FEBRUARY)
    rule = await family.rule("prepayment", 10, months=3, name="3 oy")
    (offer,) = await offers(family)
    assert (offer["since"], offer["until"]) == ("2027-02-01", "2027-04-30")
    assert (offer["amount"], offer["saved"]) == ("1620000.00", "180000.00")

    body = {"student_id": family.student, "method": "cash"}
    body["prepaid_rule_id"] = rule["id"]
    error = await family.call(
        "POST", "/payments", {**body, "amount": "1619999"}, expected=409
    )
    assert error["code"] == "prepayment_too_small"
    assert error["details"] == {"amount": "1620000"}
    assert await family.balance() == 0
    payment = await family.call("POST", "/payments", {**body, "amount": "1620000"})
    assert await family.discounts() == [(10, "2027-02-01", "2027-04-30")]

    # The next months begin after these, and money for these is not counted twice.
    (offer,) = await offers(family)
    assert (offer["since"], offer["until"]) == ("2027-05-01", "2027-07-31")
    assert offer["amount"] == "1620000.00"

    await family.teach([FEBRUARY])
    assert await family.balance() == 1_620_000 - 45_000
    await family.call("POST", f"/payments/{payment['id']}/cancel", {"reason": "xato"})
    assert await family.discounts() == []
    assert await family.balance() == -50_000


async def test_offer_counts_debts_and_other_discounts(family, travel):
    travel(FEBRUARY)
    await family.teach([FEBRUARY])  # 50 000
    await family.rule("prepayment", 100_000, months=1, kind="amount", name="Oy")
    path = f"/enrollments/{await family.enrollment()}/discounts"
    body = {"kind": "percent", "value": "50", "valid_from": "2027-02-01"}
    await family.call("POST", path, {**body, "valid_to": "2027-02-15"})
    (offer,) = await offers(family)
    # Today is in the balance: 25 000 owed. Then 6 lessons for half the price and 5 for
    # the whole, and 100 000 off a month of 12 lessons.
    assert Decimal(offer["amount"]) == 25_000 + 6 * 25_000 + 5 * 50_000 - 91_667
    await family.pay(1_000_000)
    assert await offers(family) == []  # nothing to pay


async def test_refund_of_months_ahead(family, travel, session):
    travel(FEBRUARY)
    rule = await family.rule("prepayment", 10, months=3, name="3 oy")
    body = {"student_id": family.student, "method": "cash", "amount": "1620000"}
    await family.call("POST", "/payments", {**body, "prepaid_rule_id": rule["id"]})
    travel(date(2027, 2, 28))
    await family.teach(lesson_days(FEBRUARY))
    path = f"/students/{family.student}/refund"
    refund = await family.call("GET", path)
    assert refund == {"balance": "1080000.00", "without_prepaid": "1020000.00"}
    assert await family.balance() == 1_080_000  # only asked
    assert len(await family.discounts()) == 1

    body["amount"] = "1080000"
    give = {**body, "ends_prepaid": True}
    error = await family.call("POST", "/payments/refund", give, expected=409)
    assert error["code"] == "refund_too_large"
    assert len(await family.discounts()) == 1  # all of it or nothing
    await family.call("POST", "/payments/refund", {**give, "amount": "1020000"})
    assert await family.balance() == 0
    assert await family.discounts() == []
    assert (await family.call("GET", path))["without_prepaid"] is None


async def test_only_prices_per_month_are_paid_ahead(family):
    await family.rule("prepayment", 10, months=3, name="3 oy")
    await family.new_group(price="50000", price_type="lesson")
    assert await offers(family) == []
    body = {"student_id": family.student, "method": "cash", "amount": "1620000"}
    rule = (await family.call("GET", "/discount-rules"))[0]["id"]
    await family.call("POST", "/payments", {**body, "prepaid_rule_id": rule}, 404)


# --- frozen places --------------------------------------------------------


async def roster(family, day: date) -> list[str]:
    lesson = await family.call("GET", f"/lessons/{await family.lesson(day)}")
    return [row["student"]["id"] for row in lesson["roster"]]


async def test_a_break(family, travel):
    path = f"/enrollments/{await family.enrollment()}"
    body = {"starts_on": "2026-12-18", "ends_on": "2026-12-23", "comment": "Safar"}
    place = await family.call("POST", f"{path}/freeze", body)
    assert place["status"] == "active"
    assert place["freeze"] == {**body, "reason": "asked"}
    error = await family.call(
        "POST", f"{path}/freeze", {"starts_on": "2026-12-23"}, expected=409
    )
    assert error["code"] == "already_frozen"

    travel(date(2026, 12, 30))  # whatever the job of the night has done
    present = {day: len(await roster(family, date(2026, 12, day))) for day in
               (16, 18, 21, 23, 25)}  # fmt: skip
    assert present == {16: 1, 18: 0, 21: 0, 23: 0, 25: 1}
    await family.mark(await family.lesson(date(2026, 12, 21)), expected=400)

    for day, expected in ((17, "active"), (18, "frozen"), (24, "active")):
        travel(date(2026, 12, day))
        await refresh_all()
        assert (await family.place())["status"] == expected


async def test_break_is_ended_by_hand(family, travel):
    path = f"/enrollments/{await family.enrollment()}"
    await family.call("POST", f"{path}/unfreeze", expected=409)
    assert (await family.call("POST", f"{path}/freeze", {}))["status"] == "frozen"
    assert await roster(family, TODAY) == []
    again = await family.call("POST", f"{path}/unfreeze")
    assert (again["status"], again["freeze"]) == ("active", None)
    assert await roster(family, TODAY) == [family.student]

    await family.call("POST", f"{path}/freeze", {})
    travel(date(2026, 12, 21))
    await family.call("POST", f"{path}/unfreeze")
    await refresh_all()
    assert await roster(family, date(2026, 12, 18)) == []  # he was away
    assert await roster(family, date(2026, 12, 21)) == [family.student]


async def test_break_does_not_touch_marks(family):
    await family.teach([date(2026, 12, 14)])
    path = f"/enrollments/{await family.enrollment()}/freeze"
    error = await family.call("POST", path, {"starts_on": "2026-12-11"}, expected=409)
    assert error["code"] == "marked_later"
    body = {"starts_on": "2026-12-09", "ends_on": "2026-12-11"}
    assert (await family.call("POST", path, body))["status"] == "active"
    wrong = {"starts_on": "2026-12-20", "ends_on": "2026-12-19"}
    assert (await family.call("POST", path, wrong, 400))["code"] == "wrong_dates"


async def test_break_moves_to_another_group(family, own):
    path = f"/enrollments/{await family.enrollment()}"
    await family.call("POST", f"{path}/freeze", {"ends_on": "2026-12-25"})
    body = {"name": "Group B", "branch_id": own.ids["branch_id"]}
    body |= {"course_id": own.ids["course_id"], "price": "600000"}
    new = (await family.call("POST", "/groups", body))["id"]
    moved = await family.call("POST", f"{path}/transfer", {"group_id": new})
    assert moved["status"] == "frozen"
    assert moved["freeze"]["ends_on"] == "2026-12-25"


async def test_debtor_is_frozen_until_the_debt_is_paid(
    family, travel, session, world, mother  # noqa: F811
):
    await family.settings(freeze_debt_days=5)
    travel(date(2027, 2, 5))
    await family.teach([date(2027, 2, day) for day in (1, 3, 5)])  # 150 000
    travel(date(2027, 2, 8))
    await family.teach([date(2027, 2, 8)])  # belongs to the next payment
    travel(date(2027, 2, 9))
    await refresh_all()
    assert (await family.place())["status"] == "active"  # the fifth day is tomorrow
    travel(date(2027, 2, 10), time(9))
    await refresh_all()
    place = await family.place()
    assert (place["status"], place["freeze"]["reason"]) == ("frozen", "debt")
    assert await roster(family, date(2027, 2, 10)) == []

    await send_all()
    await send_all()
    told = select(Message).where(Message.kind == MessageKind.FROZEN)
    (message,) = (await session.exec(told)).all()
    assert "200 000 so'm qarz" in message.text

    await family.pay(100_000)
    assert (await family.place())["status"] == "frozen"
    await family.pay(50_000)  # what was owed on the fifth
    assert await family.balance() == -50_000
    place = await family.place()
    assert (place["status"], place["freeze"]) == ("active", None)
    assert await roster(family, date(2027, 2, 10)) == [family.student]
    await refresh_all()
    assert (await family.place())["status"] == "active"


async def test_debtor_who_was_let_in(family, travel):
    await family.settings(freeze_debt_days=1)
    travel(date(2027, 2, 5))
    await family.teach([date(2027, 2, 1)])
    travel(date(2027, 2, 6))
    await refresh_all()
    path = f"/enrollments/{await family.enrollment()}"
    assert (await family.call("POST", f"{path}/unfreeze"))["status"] == "active"
    travel(date(2027, 2, 12))
    await refresh_all()
    assert (await family.place())["status"] == "active"  # a promise counts this month
    travel(date(2027, 3, 6))
    await refresh_all()
    assert (await family.place())["status"] == "frozen"


async def test_nobody_is_frozen_unless_asked(family, travel):
    travel(date(2027, 2, 5))
    await family.teach([date(2027, 2, 1)])
    travel(date(2027, 2, 28))
    await refresh_all()
    assert (await family.place())["status"] == "active"
