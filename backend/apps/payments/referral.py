"""A student has brought a friend. Both get a bonus when the friend pays first."""

import base64
import uuid
from decimal import Decimal

from sqlalchemy.orm import aliased
from sqlmodel import case, func, select
from sqlmodel.ext.asyncio.session import AsyncSession

from apps.centre.models import Centre
from apps.centre.service import get_settings
from apps.crud import one_at_a_time
from apps.payments.models import LedgerEntry, Payment
from apps.settings import settings
from apps.student.models import Student
from apps.types import LedgerKind, PaymentKind, PaymentStatus

# The links of campaigns have no dash in them.
MARK = "r-"


def code_of(student_id: uuid.UUID) -> str:
    """For ?start= of Telegram: letters, digits, _ and - only."""
    return MARK + base64.urlsafe_b64encode(student_id.bytes).decode().rstrip("=")


def _read_code(code: str) -> uuid.UUID | None:
    try:
        return uuid.UUID(bytes=base64.urlsafe_b64decode(code[len(MARK) :] + "=="))
    except ValueError:
        return None


async def find_friend(
    session: AsyncSession, code: str
) -> tuple[Student, Centre] | None:
    """The session is not bound to a centre: the code says which one it is."""
    student_id = _read_code(code) if code.startswith(MARK) else None
    if student_id is None:
        return None
    statement = (
        select(Student, Centre)
        .join(Centre, Centre.id == Student.centre_id)
        .where(Student.id == student_id, Centre.is_active)
    )
    return (await session.exec(statement)).first()


async def describe(session: AsyncSession, student: Student) -> dict | None:
    """What a student may promise to a friend. Nothing if the centre gives nothing."""
    rules = await get_settings(session)
    if not (rules.referral_bonus or rules.referral_welcome):
        return None
    code, bot = code_of(student.id), settings.TELEGRAM_BOT_NAME
    centre = await session.get_one(Centre, student.centre_id)
    return {
        "bonus": rules.referral_bonus,
        "welcome": rules.referral_welcome,
        "link": (
            f"https://t.me/{bot}?start={code}"
            if bot
            else f"{centre.public_url}/a/{code}"
        ),
    }


async def get_given(session: AsyncSession, student_id: uuid.UUID) -> list[LedgerEntry]:
    """The bonuses for this newcomer that nobody has taken back."""
    back = aliased(LedgerEntry)
    statement = select(LedgerEntry).where(
        LedgerEntry.referral_id == student_id,
        LedgerEntry.reverses_id.is_(None),
        ~select(back.id).where(back.reverses_id == LedgerEntry.id).exists(),
    )
    return (await session.exec(statement)).all()


async def _get_paid(
    session: AsyncSession, student_id: uuid.UUID
) -> tuple[Decimal, int]:
    """What has stayed with the centre, and how many times the student has paid."""
    is_refund = Payment.kind == PaymentKind.REFUND
    statement = select(
        func.coalesce(
            func.sum(case((is_refund, -Payment.amount), else_=Payment.amount)), 0
        ),
        func.count().filter(~is_refund),
    ).where(Payment.student_id == student_id, Payment.status == PaymentStatus.APPROVED)
    return (await session.exec(statement)).one()


async def settle_referral(session: AsyncSession, student: Student) -> None:
    """After every payment, refund and cancellation of a newcomer. Does not commit.

    The first payment earns the bonuses. If all the money goes back, so do they.
    """
    if student.referred_by_id is None:
        return
    await one_at_a_time(session, f"referral {student.id}")
    paid, times = await _get_paid(session, student.id)
    given = await get_given(session, student.id)
    if paid <= 0:
        session.add_all(entry.opposite() for entry in given)
    elif not given and times == 1:
        await _give(session, student)
    await session.flush()


async def _give(session: AsyncSession, student: Student) -> None:
    rules = await get_settings(session)
    friend = select(Student).where(Student.id == student.referred_by_id)
    for receiver, amount in (
        ((await session.exec(friend)).first(), rules.referral_bonus),
        (student, rules.referral_welcome),
    ):
        if receiver is not None and amount:
            session.add(
                LedgerEntry(
                    student_id=receiver.id,
                    branch_id=receiver.branch_id,
                    kind=LedgerKind.BONUS,
                    amount=amount,
                    referral_id=student.id,
                )
            )
