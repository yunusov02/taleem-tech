"""A student brings a friend, and both get a bonus."""

from decimal import Decimal

import pytest

from apps.settings import settings
from apps.types import RoleCode
from tests.test_campaigns import NEW
from tests.test_money import Office
from tests.test_telegram import (  # noqa: F401
    bot,
    contact,
    family,
    message,
    open_app,
    tell,
)


class Friends(Office):
    """Ali learns here. Sobir comes because of him."""

    newcomer: str

    async def bring(self, friend=None, **extra) -> str:
        body = {
            "first_name": "Sobir",
            "last_name": "Olimov",
            "branch_id": self.world.ids["branch_id"],
            "referred_by_id": friend or self.student,
            **extra,
        }
        return (await self.call("POST", "/students", body))["id"]

    async def bonuses(self, student=None) -> list[int]:
        """The newest first."""
        rows = (await self.ledger(student))["items"]
        return [int(Decimal(r["amount"])) for r in rows if r["kind"] == "bonus"]

    async def both(self) -> tuple[list[int], list[int]]:
        return await self.bonuses(), await self.bonuses(self.newcomer)


@pytest.fixture
async def office(ceo, own) -> Friends:
    office = Friends(ceo, own)
    await office.settings(referral_bonus="50000", referral_welcome="30000")
    office.newcomer = await office.bring()
    return office


async def test_first_payment_gives_both_a_bonus_once(office):
    assert await office.both() == ([], [])
    await office.pay(100_000, student=office.newcomer)
    assert await office.both() == ([50_000], [30_000])
    await office.pay(200_000, student=office.newcomer)
    assert await office.both() == ([50_000], [30_000])
    assert await office.balance(office.newcomer) == 330_000

    row = next(r for r in (await office.ledger())["items"] if r["kind"] == "bonus")
    assert row["referral"] == {"id": office.newcomer, "name": "Sobir Olimov"}


async def test_nothing_is_given_until_the_centre_wants_it(office):
    await office.settings(referral_bonus="0", referral_welcome="0")
    await office.pay(100_000, student=office.newcomer)
    assert await office.both() == ([], [])
    # Too late: this was not promised to them.
    await office.settings(referral_bonus="50000")
    await office.pay(100_000, student=office.newcomer)
    assert await office.both() == ([], [])


async def test_bonus_leaves_with_the_money(office):
    payment = await office.pay(100_000, student=office.newcomer)
    await office.call("POST", f"/payments/{payment['id']}/cancel", {"reason": "Xato"})
    assert await office.both() == ([-50_000, 50_000], [-30_000, 30_000])
    assert await office.balance(office.newcomer) == 0
    # The same payment, now without the mistake.
    await office.pay(120_000, student=office.newcomer)
    assert sum(await office.bonuses()) == 50_000

    refund = {"student_id": office.newcomer, "amount": "20000", "method": "cash"}
    await office.call("POST", "/payments/refund", {**refund, "comment": "Ortiqcha"})
    assert sum(await office.bonuses()) == 50_000  # the rest has stayed
    await office.call("POST", "/payments/refund", {**refund, "amount": "100000"})
    assert sum(await office.bonuses()) == 0
    assert await office.balance(office.newcomer) == 0


async def test_who_has_brought_is_written_down_later(office):
    late = await office.bring(referred_by_id=None, first_name="Kech")
    await office.pay(100_000, student=late)
    path = f"/students/{late}"
    await office.call("PATCH", path, {"referred_by_id": office.student})
    assert await office.bonuses() == [50_000]
    error = await office.call("PATCH", path, {"referred_by_id": None}, expected=409)
    assert error["code"] == "referral_paid"
    await office.call(
        "PATCH", path, {"referred_by_id": office.student, "last_name": "Boshqa"}
    )


async def test_nobody_brings_themselves(office):
    body = {"referred_by_id": office.newcomer}
    path = f"/students/{office.newcomer}"
    assert (await office.call("PATCH", path, body, 409))["code"] == "referral_self"


async def test_both_see_each_other_on_their_pages(office, own, log_in):
    old = await office.call("GET", f"/students/{office.student}")
    new = await office.call("GET", f"/students/{office.newcomer}")
    assert [row["name"] for row in old["has_brought"]] == ["Sobir Olimov"]
    assert new["referred_by"]["id"] == office.student
    teacher = await log_in(own, RoleCode.TEACHER)
    page = (await teacher.get(f"/students/{office.student}")).json()
    assert page["has_brought"] == []


# --- the link of a student ------------------------------------------------


async def invitation(office, family) -> dict:  # noqa: F811
    page = (await family.get(f"/family/students/{office.student}")).json()
    return page["invitation"]


async def test_friend_follows_the_link(
    office, anonymous, family, monkeypatch  # noqa: F811
):
    monkeypatch.setattr(settings, "TELEGRAM_BOT_NAME", None)
    found = await invitation(office, family)
    assert (found["bonus"], found["welcome"]) == ("50000.00", "30000.00")
    code = found["link"].rpartition("/")[2]

    form = (await anonymous.get(f"/applications/{code}")).json()
    assert form["centre"] == "own" and form["course"] is None
    body = {"name": "Nodira", "phone_number": NEW}
    sent = await anonymous.post(f"/applications/{code}", json=body)
    assert sent.status_code == 204, sent.text
    lead = (await office.call("GET", "/leads?q=935554433"))["items"][0]
    assert lead["source"] == "referral"
    assert lead["referred_by"]["id"] == office.student

    student = {
        "first_name": "Nodira",
        "last_name": "Salimova",
        "branch_id": office.world.ids["branch_id"],
    }
    await office.call("POST", f"/leads/{lead['id']}/student", {"student": student})
    lead = await office.call("GET", f"/leads/{lead['id']}")
    await office.pay(100_000, student=lead["student_id"])
    assert await office.bonuses() == [50_000]


async def test_friend_comes_through_the_bot(
    office, family, tell, monkeypatch  # noqa: F811
):
    monkeypatch.setattr(settings, "TELEGRAM_BOT_NAME", "tizm_bot")
    link = (await invitation(office, family))["link"]
    code = link.rpartition("start=")[2]
    assert code == link[len("https://t.me/tizm_bot?start=") :] and len(code) <= 64
    await tell(message=message(99, text=f"/start {code}"))
    await tell(message=contact(NEW, owner=99, telegram_id=99))
    lead = (await office.call("GET", "/leads?q=935554433"))["items"][0]
    assert lead["referred_by"]["id"] == office.student


async def test_no_invitation_without_a_bonus(office, family):  # noqa: F811
    await office.settings(referral_bonus="0", referral_welcome="0")
    assert await invitation(office, family) is None


@pytest.mark.parametrize("code", ["r-", "r-abc", "r-" + "A" * 22, "r-!!!!", "r-" + "я"])
async def test_wrong_links(anonymous, code):
    answer = await anonymous.get(f"/applications/{code}")
    assert answer.status_code == 404, answer.text
    assert answer.json()["code"] == "link_closed"
