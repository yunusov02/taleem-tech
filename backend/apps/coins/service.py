"""Coins for coming to lessons and for good work, and what they are spent on."""

import uuid
from collections.abc import Sequence
from typing import Any

from sqlalchemy.orm import joinedload
from sqlmodel import delete, func, select
from sqlmodel.ext.asyncio.session import AsyncSession

from apps import clock
from apps.auth.models import Membership
from apps.auth.permissions import Permission
from apps.auth.tenancy import Tenant
from apps.centre.models import CentreSettings
from apps.centre.service import get_settings
from apps.coins.models import CoinEntry, Prize, PrizeOrder, PrizePicture
from apps.coins.schemas import GiveInput
from apps.crud import one_at_a_time, save
from apps.enrollment.models import Enrollment
from apps.errors import ApiError, ErrorCode, not_found
from apps.group.models import Group
from apps.group.service import TAKES_PLACE
from apps.lessons.models import Lesson, LessonAttendance
from apps.pictures import check_picture
from apps.student.models import Student
from apps.types import AttendanceStatus, CoinKind, LessonStatus, OrderStatus

ENTRIES = 30


async def check_used(session: AsyncSession) -> CentreSettings:
    rules = await get_settings(session)
    if rules.coins_per_lesson is None:
        raise ApiError(ErrorCode.COINS_OFF)
    return rules


# --- the balance ----------------------------------------------------------


async def get_balance(session: AsyncSession, student_id: uuid.UUID) -> int:
    total = func.coalesce(func.sum(CoinEntry.amount), 0)
    statement = select(total).where(CoinEntry.student_id == student_id)
    return (await session.exec(statement)).one()


async def get_entries(
    session: AsyncSession, student_id: uuid.UUID
) -> Sequence[CoinEntry]:
    statement = (
        select(CoinEntry)
        .where(CoinEntry.student_id == student_id)
        .options(joinedload(CoinEntry.created_by).joinedload(Membership.user))
        .order_by(CoinEntry.created_at.desc(), CoinEntry.id)
        .limit(ENTRIES)
    )
    return (await session.exec(statement)).all()


async def get_rating(session: AsyncSession, group: Group) -> list[dict[str, Any]]:
    """Who has earned how much this month. Spending does not move anybody down."""
    begins = clock.at(clock.month_of(clock.today()))
    earned = func.sum(CoinEntry.amount).filter(
        CoinEntry.kind != CoinKind.PRIZE, CoinEntry.created_at >= begins
    )
    statement = (
        select(
            Student,
            func.coalesce(earned, 0).label("earned"),
            func.coalesce(func.sum(CoinEntry.amount), 0).label("balance"),
        )
        .join(Enrollment, Enrollment.student_id == Student.id)
        .outerjoin(CoinEntry, CoinEntry.student_id == Student.id)
        .where(Enrollment.group_id == group.id, Enrollment.status.in_(TAKES_PLACE))
        .group_by(Student.id)
        .order_by(func.coalesce(earned, 0).desc(), Student.first_name, Student.id)
    )
    return [
        {"student": student, "earned": earned, "balance": balance}
        for student, earned, balance in (await session.exec(statement)).all()
    ]


# --- earning --------------------------------------------------------------


async def give(tenant: Tenant, data: GiveInput) -> None:
    await check_used(tenant.session)
    if data.amount < 0:
        tenant.require(Permission.STUDENTS_MANAGE)
    wanted = set(data.student_ids)
    known = select(Student.id).where(Student.id.in_(wanted), *tenant.visible(Student))
    if set((await tenant.session.exec(known)).all()) != wanted:
        raise not_found("Student")
    for student_id in wanted:
        tenant.session.add(
            CoinEntry(
                student_id=student_id,
                kind=CoinKind.GIFT,
                amount=data.amount,
                reason=data.reason,
                created_by_id=tenant.id,
            )
        )
    await save(tenant.session)


async def settle_lesson(session: AsyncSession, lesson: Lesson, per_lesson: int) -> None:
    """Those who were there have their coins, the others do not. Does not commit.

    Can be repeated. Whoever has got coins for the lesson keeps that number, also if
    the centre gives more or fewer now.
    """
    has = func.sum(CoinEntry.amount)
    statement = (
        select(CoinEntry.student_id, has)
        .where(CoinEntry.lesson_id == lesson.id)
        .group_by(CoinEntry.student_id)
        .having(has != 0)
    )
    given = dict((await session.exec(statement)).all())
    came: set[uuid.UUID] = set()
    if lesson.status is LessonStatus.HELD and lesson.deleted_at is None:
        present = select(LessonAttendance.student_id).where(
            LessonAttendance.lesson_id == lesson.id,
            LessonAttendance.status == AttendanceStatus.PRESENT,
        )
        came = set((await session.exec(present)).all())
    changes = {student_id: per_lesson for student_id in came - given.keys()}
    changes |= {id_: -amount for id_, amount in given.items() if id_ not in came}
    session.add_all(
        CoinEntry(
            student_id=student_id,
            kind=CoinKind.LESSON,
            amount=amount,
            lesson_id=lesson.id,
        )
        for student_id, amount in changes.items()
        if amount
    )


# --- the shop -------------------------------------------------------------


async def get_shelf(session: AsyncSession) -> Sequence[Prize]:
    """What can be chosen now."""
    statement = (
        select(Prize)
        .where(Prize.is_active, func.coalesce(Prize.stock, 1) > 0)
        .order_by(Prize.price, Prize.name, Prize.id)
    )
    return (await session.exec(statement)).all()


async def get_orders(
    session: AsyncSession, student_id: uuid.UUID
) -> Sequence[PrizeOrder]:
    statement = (
        select(PrizeOrder)
        .where(PrizeOrder.student_id == student_id)
        .order_by(PrizeOrder.created_at.desc(), PrizeOrder.id)
        .limit(ENTRIES)
    )
    return (await session.exec(statement)).all()


async def order(
    session: AsyncSession,
    student: Student,
    prize_id: uuid.UUID,
    by: uuid.UUID | None = None,
) -> PrizeOrder:
    """`by`: the person in the office, if not the family itself. Does not commit."""
    await check_used(session)
    # Two phones must not spend the same coins, nor take the last prize.
    await one_at_a_time(session, f"coins {student.id}")
    statement = select(Prize).where(Prize.id == prize_id).with_for_update()
    prize = (await session.exec(statement)).first()
    if prize is None or not prize.is_active:
        raise not_found("Prize")
    if prize.stock == 0:
        raise ApiError(ErrorCode.PRIZE_IS_OVER)
    if await get_balance(session, student.id) < prize.price:
        raise ApiError(ErrorCode.COINS_NOT_ENOUGH)
    if prize.stock is not None:
        prize.stock -= 1
    row = PrizeOrder(
        student_id=student.id, prize_id=prize.id, name=prize.name, price=prize.price
    )
    await save(session, row, prize, commit=False)
    await _move(session, row, -prize.price, by)
    return row


async def _move(
    session: AsyncSession, row: PrizeOrder, amount: int, by: uuid.UUID | None
) -> None:
    entry = CoinEntry(
        student_id=row.student_id,
        kind=CoinKind.PRIZE,
        amount=amount,
        order_id=row.id,
        created_by_id=by,
    )
    await save(session, entry, commit=False)


async def close(
    session: AsyncSession,
    order_id: uuid.UUID,
    status: OrderStatus,
    by: uuid.UUID | None = None,
) -> None:
    """The prize has been handed over, or nobody wants it any more. Does not commit."""
    statement = select(PrizeOrder).where(PrizeOrder.id == order_id).with_for_update()
    row = (await session.exec(statement)).one()
    if row.status is not OrderStatus.NEW:
        raise ApiError(ErrorCode.ORDER_CLOSED)
    row.status, row.closed_at, row.closed_by_id = status, clock.now(), by
    if status is OrderStatus.CANCELLED:
        prize = (
            select(Prize)
            .where(Prize.id == row.prize_id)
            .with_for_update()
            .execution_options(include_deleted=True)  # it may be gone by now
        )
        found = (await session.exec(prize)).one()
        if found.stock is not None:
            found.stock += 1
        await _move(session, row, row.price, by)
    await session.flush()


async def cancel_own(
    session: AsyncSession, student: Student, order_id: uuid.UUID
) -> None:
    statement = select(PrizeOrder.id).where(
        PrizeOrder.id == order_id, PrizeOrder.student_id == student.id
    )
    if (await session.exec(statement)).first() is None:
        raise not_found("PrizeOrder")
    await close(session, order_id, OrderStatus.CANCELLED)


# --- pictures -------------------------------------------------------------


async def set_picture(tenant: Tenant, prize: Prize, content: bytes | None) -> None:
    """Nothing instead of a picture: the old one is removed."""
    media_type = None if content is None else check_picture(content)
    old = delete(PrizePicture).where(PrizePicture.prize_id == prize.id)
    await tenant.session.exec(old)
    prize.picture_id = None
    if content is not None:
        picture = PrizePicture(
            prize_id=prize.id, content=content, media_type=media_type
        )
        await save(tenant.session, picture, commit=False)
        prize.picture_id = picture.id
    await save(tenant.session, prize)


async def find_picture(
    session: AsyncSession, picture_id: uuid.UUID
) -> PrizePicture | None:
    """No secret, so the session is not bound to a centre."""
    statement = select(PrizePicture).where(PrizePicture.id == picture_id)
    return (await session.exec(statement)).first()
