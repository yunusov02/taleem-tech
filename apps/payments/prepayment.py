"""A discount for paying several months ahead, and what happens to it later."""

import uuid
from collections.abc import Iterable
from datetime import date
from decimal import Decimal
from typing import Any

from sqlalchemy import or_
from sqlalchemy.orm import joinedload, selectinload
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from apps import clock
from apps.auth.tenancy import Tenant
from apps.enrollment.discounts import promise
from apps.enrollment.models import Discount, DiscountRule, Enrollment
from apps.errors import ApiError, ErrorCode, not_found
from apps.group.models import Group
from apps.group.service import TAKES_PLACE
from apps.lessons.models import Lesson
from apps.payments.billing import (
    BILLED_AT,
    ZERO,
    discount_on,
    get_balance,
    lesson_days,
    price_of,
    reprice,
    round_money,
)
from apps.payments.models import Payment
from apps.types import DiscountReason, LessonStatus, PriceType


async def _places(session: AsyncSession, student_id: uuid.UUID) -> list[Enrollment]:
    """Only where the price is for a month: "three months" means nothing elsewhere."""
    statement = (
        select(Enrollment)
        .join(Group, Group.id == Enrollment.group_id)
        .where(
            Enrollment.student_id == student_id,
            Enrollment.status.in_(TAKES_PLACE),
            Group.price_type == PriceType.MONTHLY,
        )
        .options(joinedload(Enrollment.group), selectinload(Enrollment.discounts))
    )
    return (await session.exec(statement)).all()


def _first_day(places: list[Enrollment]) -> date:
    """Today, or after the months that have been paid ahead already."""
    paid = [
        discount.valid_to
        for place in places
        for discount in place.discounts
        if discount.payment_id and discount.valid_to
    ]
    return max([clock.today(), *(day + clock.DAY for day in paid)])


async def _lessons_ahead(
    session: AsyncSession, places: list[Enrollment], since: date, until: date
) -> list[tuple[Enrollment, date, date, int]]:
    """Every lesson that will be charged: place, month, day, and lessons that month."""
    groups = {place.group_id for place in places}
    # Marked lessons are in the balance already.
    held = select(Lesson.group_id, BILLED_AT).where(
        Lesson.group_id.in_(groups),
        Lesson.status == LessonStatus.HELD,
        BILLED_AT >= clock.at(since),
    )
    marked = {
        (group_id, clock.local_date(moment))
        for group_id, moment in await session.exec(held)
    }
    lessons = []
    month = clock.month_of(since)
    while month <= until:
        days = await lesson_days(session, groups, month)
        for place in places:
            group = place.group
            for day in days[place.group_id]:
                if (
                    max(since, place.joined_on, group.started_on or since) <= day
                    and day <= min(until, group.ends_on or until)
                    and (group.id, day) not in marked
                ):
                    lessons.append((place, month, day, len(days[group.id])))
        month = clock.next_month(month)
    return lessons


def _cost(
    lessons: list[tuple[Enrollment, date, date, int]], *more: Discount
) -> Decimal:
    """As `settle` will count it: rounded for each place and month."""
    sums: dict[tuple[uuid.UUID, date], list[Decimal]] = {}
    for place, month, day, number in lessons:
        price = price_of(place, place.group)
        discount = discount_on([*place.discounts, *more], price, day)
        total = sums.setdefault((place.id, month), [ZERO, ZERO])
        total[0] += price / number
        total[1] += discount / number
    return sum(
        (
            round_money(price) - round_money(discount)
            for price, discount in sums.values()
        ),
        ZERO,
    )


async def get_offers(
    tenant: Tenant, student_id: uuid.UUID, rule_id: uuid.UUID | None = None
) -> list[dict[str, Any]]:
    """What has to be paid now to get the discount. The balance is counted in."""
    session = tenant.session
    places = await _places(session, student_id)
    statement = select(DiscountRule).where(
        DiscountRule.reason == DiscountReason.PREPAYMENT,
        DiscountRule.is_active,
        DiscountRule.starts_on <= clock.today(),
    )
    if rule_id is not None:
        statement = statement.where(DiscountRule.id == rule_id)
    rules = (await session.exec(statement.order_by(DiscountRule.months))).all()
    if not places or not rules:
        return []

    since = _first_day(places)
    ends = {
        rule.id: clock.months_later(since, rule.months) - clock.DAY for rule in rules
    }
    ahead = await _lessons_ahead(session, places, since, max(ends.values()))
    # Already paid for, so this money is not free: months that are still running.
    until_then = await _lessons_ahead(session, places, clock.today(), since - clock.DAY)
    free = await get_balance(session, student_id) - _cost(until_then)
    offers = []
    for rule in rules:
        until = ends[rule.id]
        lessons = [lesson for lesson in ahead if lesson[2] <= until]
        new = promise(rule, places[0].id, since)
        full, cost = _cost(lessons), _cost(lessons, new)
        amount = cost - free
        if cost < full and amount > 0:
            offers.append(
                {
                    "rule_id": rule.id,
                    "name": rule.name,
                    "months": rule.months,
                    "since": since,
                    "until": until,
                    "amount": amount,
                    "saved": full - cost,
                }
            )
    return offers


async def prepare(
    tenant: Tenant, student_id: uuid.UUID, rule_id: uuid.UUID, amount: Decimal
) -> dict[str, Any]:
    offers = await get_offers(tenant, student_id, rule_id)
    if not offers:
        raise not_found("DiscountRule")
    if amount < offers[0]["amount"]:
        raise ApiError(
            ErrorCode.PREPAYMENT_TOO_SMALL, amount=f"{offers[0]['amount']:.0f}"
        )
    return offers[0]


async def give(tenant: Tenant, payment: Payment, offer: dict[str, Any]) -> None:
    session = tenant.session
    rule = await session.get_one(DiscountRule, offer["rule_id"])
    places = await _places(session, payment.student_id)
    for place in sorted(places, key=lambda place: place.group_id):
        discount = promise(rule, place.id, offer["since"])
        discount.valid_to = offer["until"]
        discount.payment_id = payment.id
        discount.created_by_id = tenant.id
        session.add(discount)
        await reprice(session, place.id, offer["since"], created_by_id=tenant.id)


# --- taking it back -------------------------------------------------------


async def _take_back(tenant: Tenant, discounts: Iterable[Discount]) -> bool:
    """Lessons that have taken place cost the full price after all."""
    session = tenant.session
    rows = list(discounts)
    for discount in rows:
        discount.deleted_at = clock.now()
        discount.ended_by_id = tenant.id
    for discount in rows:
        await reprice(
            session,
            discount.enrollment_id,
            discount.valid_from,
            created_by_id=tenant.id,
        )
    return bool(rows)


async def forget_payment(tenant: Tenant, payment: Payment) -> None:
    """The payment was a mistake: there is nothing to give a discount for."""
    given = select(Discount).where(Discount.payment_id == payment.id)
    await _take_back(tenant, (await tenant.session.exec(given)).all())


async def end_prepaid(tenant: Tenant, student_id: uuid.UUID) -> bool:
    """The student does not stay for the months that were paid ahead."""
    given = (
        select(Discount)
        .join(Enrollment, Enrollment.id == Discount.enrollment_id)
        .where(
            Enrollment.student_id == student_id,
            Discount.payment_id.is_not(None),
            or_(Discount.valid_to.is_(None), Discount.valid_to >= clock.today()),
        )
        .order_by(Enrollment.group_id)
    )
    return await _take_back(tenant, (await tenant.session.exec(given)).all())


async def get_refund(tenant: Tenant, student_id: uuid.UUID) -> dict[str, Any]:
    """How much may be given back."""
    session = tenant.session
    balance = await get_balance(session, student_id)
    # The exact answer needs the whole calculation, so it is made and undone.
    attempt = await session.begin_nested()
    try:
        is_changed = await end_prepaid(tenant, student_id)
        without = await get_balance(session, student_id) if is_changed else None
    finally:
        await attempt.rollback()
    return {"balance": balance, "without_prepaid": without}
