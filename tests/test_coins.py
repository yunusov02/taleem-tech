"""Coins for lessons and good work, and the small shop where they are spent."""

import asyncio
from datetime import date, timedelta

import pytest

from apps.types import RoleCode
from tests.conftest import TODAY
from tests.test_logo import JPEG, PNG
from tests.test_money import Office
from tests.test_telegram import (  # noqa: F401
    bot,
    contact,
    family,
    message,
    open_app,
    tell,
)

MONDAY = TODAY - timedelta(days=2)


class Shop(Office):
    async def coins(self, student=None) -> dict:
        return await self.call("GET", f"/students/{student or self.student}/coins")

    async def has(self, student=None) -> int:
        """The balance, and the rows agree with it."""
        coins = await self.coins(student)
        assert sum(row["amount"] for row in coins["entries"]) == coins["balance"]
        return coins["balance"]

    async def give(self, amount=50, *students, **kwargs) -> None:
        body = {
            "student_ids": students or [self.student],
            "amount": amount,
            "reason": "Olimpiada",
        }
        await self.call("POST", "/coins", body, **kwargs)

    async def prize(self, **values) -> str:
        body = {"name": "Futbolka", "price": 30, **values}
        return (await self.call("POST", "/prizes", body))["id"]

    async def order(self, prize: str, **kwargs) -> dict:
        body = {"student_id": self.student, "prize_id": prize}
        return await self.call("POST", "/prize-orders", body, **kwargs)

    async def stock(self, prize: str) -> int | None:
        rows = (await self.call("GET", "/prizes"))["items"]
        return next(row["stock"] for row in rows if row["id"] == prize)


@pytest.fixture
async def office(ceo, own) -> Shop:
    office = Shop(ceo, own)
    await office.settings(coins_per_lesson=10)
    return office


# --- for lessons ----------------------------------------------------------


async def test_coins_follow_the_mark(office):
    lesson = await office.lesson(TODAY)
    await office.mark(lesson, "present")
    await office.mark(lesson, "present")  # saved twice
    assert await office.has() == 10
    for status in ("late", "absent", "excused"):
        await office.mark(lesson, status)
        assert await office.has() == 0
    await office.mark(lesson, "present")
    assert await office.has() == 10


async def test_cancelled_lesson_takes_its_coins_back(office):
    lesson = await office.lesson(TODAY)
    await office.mark(lesson)
    await office.call("POST", f"/lessons/{lesson}/cancel", {"reason": "Xato"})
    assert await office.has() == 0
    await office.call("POST", f"/lessons/{lesson}/restore")
    assert await office.has() == 10


async def test_another_number_is_for_later_lessons(office):
    first = await office.lesson(MONDAY)
    await office.mark(first)
    await office.settings(coins_per_lesson=25)
    await office.mark(first)  # it has been given already
    assert await office.has() == 10
    await office.teach([TODAY])
    assert await office.has() == 35


async def test_centre_without_coins(office, family):  # noqa: F811
    await office.settings(coins_per_lesson=None)
    await office.teach([TODAY])
    assert await office.has() == 0
    await office.give(expected=409)
    page = (await family.get(f"/family/students/{office.student}")).json()
    assert page["coins"] is None
    path = f"/family/students/{office.student}/coins"
    assert (await family.get(path)).json()["code"] == "coins_off"


async def test_only_gifts(office):
    """Zero for a lesson: coins are used, but nobody gets them for just coming."""
    await office.settings(coins_per_lesson=0)
    await office.teach([TODAY])
    assert (await office.coins())["entries"] == []
    await office.give(5)
    assert await office.has() == 5


# --- by hand --------------------------------------------------------------


async def test_gift_says_why_and_from_whom(office, own):
    await office.give(50, office.student, own.free_student)
    assert await office.has(own.free_student) == 50
    (row,) = (await office.coins())["entries"]
    assert (row["kind"], row["amount"], row["reason"]) == ("gift", 50, "Olimpiada")
    assert row["created_by"]["id"] == own.staff[RoleCode.CEO]

    await office.give(-20)
    assert await office.has() == 30


@pytest.mark.parametrize("amount", [0, 1001, -1001, 2.5])
async def test_strange_gifts(office, amount):
    await office.give(amount, expected=(400, 422))


async def test_teacher_rewards_only_their_own_students(office, own, log_in):
    teacher = Shop(await log_in(own, RoleCode.TEACHER), own)
    await teacher.give(20)
    assert await office.has() == 20
    await teacher.give(20, office.student, own.free_student, expected=404)
    assert await office.has() == 20  # all or nobody
    await teacher.give(-20, expected=403)


async def test_group_is_ranked_by_what_was_earned_this_month(office, own, travel):
    place = {"student_id": own.free_student, "group_id": office.group}
    await office.call("POST", "/enrollments", {**place, "joined_on": "2026-09-01"})
    await office.give(40)
    await office.give(60, own.free_student)
    await office.order(await office.prize())

    async def rating() -> list[tuple]:
        rows = await office.call("GET", f"/groups/{office.group}/coins")
        return [(r["student"]["name"], r["earned"], r["balance"]) for r in rows]

    assert await rating() == [("Vali Aliyev", 60, 60), ("Ali Valiyev", 40, 10)]
    travel(date(2027, 1, 4))
    await office.give(5)
    assert await rating() == [("Ali Valiyev", 5, 15), ("Vali Aliyev", 0, 60)]


# --- the shop -------------------------------------------------------------


async def test_order_takes_coins_and_stock_at_once(office):
    prize = await office.prize(stock=1)
    await office.order(prize, expected=409)  # no coins yet
    await office.give(70)
    order = await office.order(prize)
    assert (order["name"], order["price"], order["status"]) == ("Futbolka", 30, "new")
    assert (await office.has(), await office.stock(prize)) == (40, 0)
    refused = await office.order(prize, expected=409)
    assert refused["code"] == "prize_is_over"

    given = await office.call("POST", f"/prize-orders/{order['id']}/give")
    assert given["status"] == "given" and given["closed_at"]
    late = await office.call("POST", f"/prize-orders/{order['id']}/cancel", None, 409)
    assert late["code"] == "order_closed"
    assert await office.has() == 40


async def test_cancelled_order_gives_everything_back(office):
    prize = await office.prize(stock=3)
    await office.give(30)
    order = await office.order(prize)
    # It costs more now, and then it is not sold any more.
    await office.call("PATCH", f"/prizes/{prize}", {"price": 500, "name": "Kepka"})
    await office.call("DELETE", f"/prizes/{prize}")
    await office.call("POST", f"/prize-orders/{order['id']}/cancel")
    assert await office.has() == 30
    (listed,) = (await office.call("GET", "/prize-orders?status=cancelled"))["items"]
    assert (listed["name"], listed["price"]) == ("Futbolka", 30)
    await office.order(prize, expected=404)


async def test_the_same_coins_are_not_spent_twice(office):
    prize = await office.prize(stock=10)
    await office.give(50)
    body = {"student_id": office.student, "prize_id": prize}
    answers = await asyncio.gather(
        *(office.client.post("/prize-orders", json=body) for _ in range(4))
    )
    assert sorted(a.status_code for a in answers) == [201, 409, 409, 409]
    assert (await office.has(), await office.stock(prize)) == (20, 9)


async def test_picture_of_a_prize(office, ceo, anonymous):
    prize = await office.prize()

    async def put(content) -> dict:
        path = f"/prizes/{prize}/picture"
        return (await ceo.put(path, files={"file": ("a.png", content)})).json()

    async def get(url):
        return await anonymous.get(url.removeprefix("/api/v1"))

    first = (await put(PNG))["picture_url"]
    assert (await get(first)).content == PNG
    second = (await put(JPEG))["picture_url"]
    assert (await get(first)).status_code == 404
    assert (await get(second)).headers["content-type"] == "image/jpeg"
    assert (await put(b"<svg/>"))["code"] == "not_a_picture"
    await ceo.delete(f"/prizes/{prize}/picture")
    assert (await get(second)).status_code == 404


async def test_orders_of_another_branch(office, own, ceo, log_in):
    await office.give(30)
    await office.order(await office.prize())
    body = {"branch_ids": [own.other_branch]}
    await office.call("PATCH", f"/staff/{own.staff[RoleCode.ADMIN]}", body)
    admin = await log_in(own, RoleCode.ADMIN)
    assert (await admin.get("/prize-orders")).json()["items"] == []
    query = f"/prize-orders?branch_id={own.ids['branch_id']}&status=new"
    assert (await office.call("GET", query))["total"] == 2  # and one of the factory


# --- at home --------------------------------------------------------------


async def test_family_chooses_a_prize(office, family):  # noqa: F811
    await office.give(40)
    shirt = await office.prize(stock=1)
    await office.prize(name="Sumka", price=900)
    await office.prize(name="Eski", is_active=False)
    await office.prize(name="Tugagan", stock=0)
    path = f"/family/students/{office.student}"
    assert (await family.get(path)).json()["coins"] == 40

    shop = (await family.get(f"{path}/coins")).json()
    assert [p["name"] for p in shop["prizes"]] == ["Ruchka", "Futbolka", "Sumka"]
    assert "created_by" not in shop["entries"][0]

    body = {"prize_id": shirt}
    shop = (await family.post(f"{path}/prize-orders", json=body)).json()
    assert shop["balance"] == 10
    order = shop["orders"][0]
    assert (order["name"], order["status"]) == ("Futbolka", "new")
    (listed, _) = (await office.call("GET", "/prize-orders?status=new"))["items"]
    assert listed["student"]["id"] == office.student

    cancel = f"{path}/prize-orders/{order['id']}/cancel"
    assert (await family.post(cancel)).json()["balance"] == 40
    assert (await family.post(cancel)).status_code == 409


async def test_family_cannot_touch_others(office, own, family):  # noqa: F811
    await office.give(40, own.free_student)
    prize = await office.prize()
    body = {"student_id": own.free_student, "prize_id": prize}
    order = (await office.call("POST", "/prize-orders", body))["id"]
    stranger = f"/family/students/{own.free_student}"
    assert (await family.get(f"{stranger}/coins")).status_code == 404
    answer = await family.post(f"{stranger}/prize-orders", json={"prize_id": prize})
    assert answer.status_code == 404
    path = f"/family/students/{office.student}/prize-orders/{order}/cancel"
    assert (await family.post(path)).status_code == 404
    assert await office.has(own.free_student) == 10
