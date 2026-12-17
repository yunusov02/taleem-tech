"""Discounts by a rule: brothers and sisters, promo codes.

A rule never changes a price by itself. It puts ordinary `Discount` rows on places in
groups, so the charges, the history and the reports know only one kind of discount.
(The third rule, paying ahead, starts from a payment: see payments/prepayment.py.)
"""

import uuid
from collections import defaultdict
from datetime import date

from sqlalchemy import and_, or_
from sqlmodel import func, select
from sqlmodel.ext.asyncio.session import AsyncSession

from apps import clock
from apps.auth.tenancy import Tenant
from apps.crud import apply, one_at_a_time, save
from apps.enrollment.models import Discount, DiscountRule, Enrollment
from apps.enrollment.schemas import DiscountRuleInput, DiscountRuleUpdate
from apps.errors import ApiError, ErrorCode
from apps.group.service import TAKES_PLACE
from apps.payments.billing import reprice
from apps.student.models import StudentGuardian
from apps.types import DiscountReason

Children = dict[uuid.UUID, date]  # since when the discount is theirs


def _is_running(discount: Discount) -> bool:
    is_over = discount.valid_to is not None and discount.valid_to < clock.today()
    return discount.deleted_at is None and not is_over


def promise(rule: DiscountRule, enrollment_id: uuid.UUID, since: date) -> Discount:
    """What is written down now stays, even if the rule changes later."""
    return Discount(
        enrollment_id=enrollment_id,
        rule_id=rule.id,
        kind=rule.kind,
        value=rule.value,
        reason=rule.name,
        valid_from=since,
    )


# --- rules ----------------------------------------------------------------


async def get_rule(tenant: Tenant, rule_id: uuid.UUID) -> dict:
    return next(rule for rule in await get_rules(tenant) if rule["id"] == rule_id)


async def get_rules(tenant: Tenant) -> list[dict]:
    used = (
        select(func.count(func.distinct(Enrollment.student_id)))
        .join(Discount, Discount.enrollment_id == Enrollment.id)
        .where(Discount.rule_id == DiscountRule.id, Discount.deleted_at.is_(None))
        .scalar_subquery()
    )
    statement = select(DiscountRule, used).order_by(
        DiscountRule.is_active.desc(), DiscountRule.reason, DiscountRule.created_at
    )
    rows = (await tenant.session.exec(statement)).all()
    return [{**rule.model_dump(), "used": count} for rule, count in rows]


async def _check(tenant: Tenant, rule: DiscountRule) -> None:
    """The database would refuse too, but without a word that helps."""
    same = select(DiscountRule.id).where(DiscountRule.id != rule.id)
    if rule.reason is DiscountReason.SIBLING:
        same = same.where(DiscountRule.reason == rule.reason)
        error = ErrorCode.SIBLING_RULE_EXISTS
    elif rule.reason is DiscountReason.PROMO:
        same = same.where(DiscountRule.code == rule.code)
        error = ErrorCode.PROMO_CODE_TAKEN
    else:
        return
    with tenant.session.no_autoflush:
        if (await tenant.session.exec(same)).first():
            raise ApiError(error)


async def create_rule(tenant: Tenant, data: DiscountRuleInput) -> DiscountRule:
    rule = DiscountRule(**data.model_dump())
    if rule.ends_on is not None and rule.ends_on < rule.starts_on:
        raise ApiError(ErrorCode.WRONG_DATES)
    await _check(tenant, rule)
    await save(tenant.session, rule)
    await give_siblings(tenant.session)
    return rule


async def update_rule(
    tenant: Tenant, rule: DiscountRule, data: DiscountRuleUpdate
) -> None:
    """Promises that have been made are kept. Only the one for siblings follows."""
    apply(rule, data)
    if rule.ends_on is not None and rule.ends_on < rule.starts_on:
        raise ApiError(ErrorCode.WRONG_DATES)
    await _check(tenant, rule)
    await save(tenant.session, rule)
    await give_siblings(tenant.session)


async def delete_rule(tenant: Tenant, rule: DiscountRule) -> None:
    rule.is_active = False
    await save(tenant.session, rule)
    await give_siblings(tenant.session)
    rule.deleted_at = clock.now()
    await save(tenant.session, rule)


# --- brothers and sisters -------------------------------------------------


async def _siblings(session: AsyncSession, rule: DiscountRule) -> Children:
    """Children of one guardian who study now.

    The one who came first pays the full price, unless the rule is for everyone.
    """
    shared = (
        select(StudentGuardian.guardian_id)
        .group_by(StudentGuardian.guardian_id)
        .having(func.count() > 1)
    )
    statement = (
        select(
            StudentGuardian.guardian_id,
            Enrollment.student_id,
            func.min(Enrollment.joined_on),
            func.min(Enrollment.joined_on).filter(Enrollment.status.in_(TAKES_PLACE)),
        )
        .join(Enrollment, Enrollment.student_id == StudentGuardian.student_id)
        .where(StudentGuardian.guardian_id.in_(shared), Enrollment.deleted_at.is_(None))
        .group_by(StudentGuardian.guardian_id, Enrollment.student_id)
    )
    families: dict[uuid.UUID, list[tuple[date, uuid.UUID, date]]] = defaultdict(list)
    for guardian_id, student_id, first, current in await session.exec(statement):
        if current is not None:
            families[guardian_id].append((first, student_id, current))

    children: Children = {}
    for family in families.values():
        if len(family) < 2:
            continue
        family.sort()
        together = sorted(current for _, _, current in family)[1]
        for _, student_id, _ in family if rule.for_everyone else family[1:]:
            children[student_id] = min(children.get(student_id, together), together)
    return children


async def give_siblings(session: AsyncSession) -> None:
    """Gives the discount to those who have a right to it and ends it for others.

    Can be repeated at any time: after every change in a family and once a night.
    It commits, because it locks several groups and nothing else may be locked then.
    """
    find = select(DiscountRule).where(DiscountRule.reason == DiscountReason.SIBLING)
    rule = (await session.exec(find)).first()
    if rule is None:
        return
    await one_at_a_time(session, "siblings")
    children = await _siblings(session, rule) if rule.is_active else {}

    today, month = clock.today(), clock.month_of(clock.today())
    given: dict[uuid.UUID, list[Discount]] = defaultdict(list)
    statement = select(Discount).where(Discount.rule_id == rule.id)
    for discount in await session.exec(
        statement.execution_options(include_deleted=True)
    ):
        given[discount.enrollment_id].append(discount)
    places = await session.exec(
        select(Enrollment)
        .where(
            Enrollment.status.in_(TAKES_PLACE),
            or_(Enrollment.student_id.in_(children), Enrollment.id.in_(given)),
        )
        .order_by(Enrollment.group_id, Enrollment.id)  # groups are locked in order
    )
    for place in places.all():
        rows = given[place.id]
        if any(row.ended_by_id for row in rows):
            continue  # a person has decided otherwise
        current = next((row for row in rows if _is_running(row)), None)
        has_right = place.student_id in children
        if current is None:
            if not has_right:
                continue
            # Not further back than this month: those are settled.
            ended = [row.valid_to + clock.DAY for row in rows if row.valid_to]
            together = children[place.student_id]
            since = max(month, together, place.joined_on, rule.starts_on, *ended)
        elif has_right and (current.kind, current.value) == (rule.kind, rule.value):
            continue
        else:
            since = max(today, current.valid_from)
            if current.valid_from >= today:
                current.deleted_at = clock.now()
            else:
                current.valid_to = today - clock.DAY
        if has_right:
            session.add(promise(rule, place.id, since))
        await reprice(session, place.id, since, created_by_id=None)
    await save(session)


# --- promo codes ----------------------------------------------------------


async def use_code(tenant: Tenant, enrollment: Enrollment, code: str) -> None:
    """The caller commits."""
    session = tenant.session
    # The lock keeps two students from being the last one.
    rule = (
        await session.exec(
            select(DiscountRule)
            .where(DiscountRule.code == code.strip().upper())
            .with_for_update()
        )
    ).first()
    today = clock.today()
    if rule is None:
        raise ApiError(ErrorCode.PROMO_UNKNOWN)
    is_open = rule.is_active and rule.starts_on <= today
    if not is_open or (rule.ends_on is not None and rule.ends_on < today):
        raise ApiError(ErrorCode.PROMO_OVER)

    by_code = (
        select(Enrollment.student_id)
        .join(Discount, Discount.enrollment_id == Enrollment.id)
        .join(DiscountRule, DiscountRule.id == Discount.rule_id)
        .where(
            Discount.deleted_at.is_(None),
            DiscountRule.reason == DiscountReason.PROMO,
        )
    )
    again = by_code.where(
        Enrollment.student_id == enrollment.student_id,
        or_(
            DiscountRule.id == rule.id,  # each code once
            # One code at a time.
            and_(
                Enrollment.id == enrollment.id,
                or_(Discount.valid_to.is_(None), Discount.valid_to >= today),
            ),
        ),
    )
    if (await session.exec(again)).first():
        raise ApiError(ErrorCode.PROMO_USED)
    if rule.max_uses is not None:
        users = by_code.where(DiscountRule.id == rule.id).distinct()
        if len((await session.exec(users)).all()) >= rule.max_uses:
            raise ApiError(ErrorCode.PROMO_OVER)

    since = max(enrollment.joined_on, clock.month_of(today))
    discount = promise(rule, enrollment.id, since)
    discount.created_by_id = tenant.id
    if rule.months is not None:
        discount.valid_to = clock.months_later(since, rule.months) - clock.DAY
    session.add(discount)
    await reprice(session, enrollment.id, since, created_by_id=tenant.id)
