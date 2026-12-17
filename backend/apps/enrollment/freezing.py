"""Places that are kept while a student does not come and does not pay.

`Freeze` holds the days, `Enrollment.status` only says what is true today: that is
what lists and counts use. The job of every night (`refresh`) keeps both in line and
freezes the places of debtors, if the centre has asked for it.
"""

import uuid
from collections.abc import Iterable
from datetime import date, timedelta
from typing import Any

from sqlalchemy import ColumnElement, and_, or_
from sqlmodel import func, select
from sqlmodel.ext.asyncio.session import AsyncSession

from apps import clock
from apps.centre.models import CentreSettings
from apps.centre.service import get_settings
from apps.enrollment.models import Enrollment, Freeze
from apps.group.models import Group
from apps.instalments.state import close_kept, read_plans
from apps.payments.models import LedgerEntry
from apps.types import EnrollmentStatus, FreezeReason, LedgerKind, PriceType

LESSONS = (LedgerKind.CHARGE, LedgerKind.DISCOUNT)


def covers(day: Any) -> ColumnElement[bool]:
    return and_(
        Freeze.starts_on <= day, or_(Freeze.ends_on.is_(None), Freeze.ends_on >= day)
    )


def frozen_on(day: Any) -> ColumnElement[bool]:
    """SQL condition on Enrollment. `day` may be an expression too."""
    return (
        select(Freeze.id)
        .where(
            Freeze.enrollment_id == Enrollment.id,
            Freeze.deleted_at.is_(None),
            covers(day),
        )
        .exists()
    )


def in_group_on(day: Any) -> ColumnElement[bool]:
    """SQL condition on Enrollment: is the student expected at a lesson of this day?"""
    return and_(
        Enrollment.deleted_at.is_(None),
        ~frozen_on(day),
        Enrollment.joined_on <= day,
        or_(Enrollment.left_on.is_(None), Enrollment.left_on >= day),
    )


def end(freeze: Freeze) -> None:
    """From today the student comes again."""
    if freeze.starts_on >= clock.today():
        freeze.deleted_at = clock.now()
    else:
        freeze.ends_on = clock.today() - clock.DAY


# --- debts ----------------------------------------------------------------


def last_due_day(rules: CentreSettings) -> date:
    today = clock.today()
    due = today.replace(day=rules.payment_due_day)
    if due > today:
        due = clock.months_later(due, -1)
    return due


async def overdue(
    session: AsyncSession, due: date, student_ids: Iterable[uuid.UUID] | None = None
) -> set[uuid.UUID]:
    """Who still owes what they owed on the payment day.

    Lessons after that day are not asked for yet: they belong to the next payment.
    """
    old = func.sum(LedgerEntry.amount).filter(
        or_(LedgerEntry.occurred_on <= due, LedgerEntry.kind.not_in(LESSONS))
    )
    statement = (
        select(LedgerEntry.student_id)
        .group_by(LedgerEntry.student_id)
        .having(old < 0, func.sum(LedgerEntry.amount) < 0)
    )
    if student_ids is not None:
        statement = statement.where(LedgerEntry.student_id.in_(student_ids))
    return set((await session.exec(statement)).all())


async def freeze_debtors(session: AsyncSession) -> None:
    rules = await get_settings(session)
    if rules.freeze_debt_days is None:
        return
    due = last_due_day(rules)
    patience = timedelta(days=rules.freeze_debt_days)
    # Who, and until when they should have paid.
    debtors: dict[uuid.UUID, date] = {}
    if clock.today() >= due + patience:
        debtors = dict.fromkeys(await overdue(session, due), due)
    # Those who pay in parts have days of their own.
    for student_id, plan in (await read_plans(session)).items():
        debtors.pop(student_id, None)
        if missed := plan.missed(clock.today() - patience):
            debtors[student_id] = missed
    if not debtors:
        return
    # Once for each such day: somebody may have let the student in on a promise.
    tried = (
        select(Freeze.enrollment_id, func.max(Freeze.starts_on))
        .join(Enrollment, Enrollment.id == Freeze.enrollment_id)
        .where(Freeze.reason == FreezeReason.DEBT, Enrollment.student_id.in_(debtors))
        .group_by(Freeze.enrollment_id)
        .execution_options(include_deleted=True)
    )
    last = dict((await session.exec(tried)).all())
    statement = (
        select(Enrollment)
        .join(Group, Group.id == Enrollment.group_id)
        .where(
            Enrollment.student_id.in_(debtors),
            Enrollment.status == EnrollmentStatus.ACTIVE,
            Enrollment.joined_on <= clock.today(),
            Group.price_type != PriceType.FREE,
            ~frozen_on(clock.today()),
        )
    )
    for enrollment in (await session.exec(statement)).all():
        if last.get(enrollment.id, date.min) > debtors[enrollment.student_id]:
            continue
        enrollment.status = EnrollmentStatus.FROZEN
        session.add(
            Freeze(
                enrollment_id=enrollment.id,
                starts_on=clock.today(),
                reason=FreezeReason.DEBT,
            )
        )
    await session.flush()


async def thaw(
    session: AsyncSession, student_ids: Iterable[uuid.UUID] | None = None
) -> None:
    """The debt is paid: the places that were frozen for it are open again."""
    statement = (
        select(Freeze, Enrollment)
        .join(Enrollment, Enrollment.id == Freeze.enrollment_id)
        .where(
            Freeze.reason == FreezeReason.DEBT,
            Enrollment.status == EnrollmentStatus.FROZEN,
            covers(clock.today()),
        )
    )
    if student_ids is not None:
        statement = statement.where(Enrollment.student_id.in_(student_ids))
    rows = (await session.exec(statement)).all()
    if not rows:
        return
    due = last_due_day(await get_settings(session))
    students = {place.student_id for _, place in rows}
    owing = await overdue(session, due, students)
    for student_id, plan in (await read_plans(session, students)).items():
        owing.discard(student_id)
        if plan.late:
            owing.add(student_id)
    for freeze, enrollment in rows:
        if enrollment.student_id not in owing:
            end(freeze)
            enrollment.status = EnrollmentStatus.ACTIVE
    await session.flush()


# --- every night ----------------------------------------------------------


async def refresh(session: AsyncSession) -> None:
    today = clock.today()
    for now, then, is_frozen in (
        (EnrollmentStatus.ACTIVE, EnrollmentStatus.FROZEN, frozen_on(today)),
        (EnrollmentStatus.FROZEN, EnrollmentStatus.ACTIVE, ~frozen_on(today)),
    ):
        statement = select(Enrollment).where(Enrollment.status == now, is_frozen)
        for enrollment in (await session.exec(statement)).all():
            enrollment.status = then
        await session.flush()
    await close_kept(session)
    await thaw(session)
    await freeze_debtors(session)
