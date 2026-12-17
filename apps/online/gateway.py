"""One payment from a payment system, whichever it is.

They repeat a request when our answer is lost, so everything here can be asked twice:
the second time nothing happens. The protocols (payme.py, click.py, uzum.py) only
translate their words into these, and the answers back.
"""

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from enum import Enum, auto

from sqlmodel import select, update
from sqlmodel.ext.asyncio.session import AsyncSession

from apps import clock
from apps.crud import one_at_a_time, save
from apps.db.session import Scope, enter_centre
from apps.online.models import OnlinePayment, PaymentProvider
from apps.payments.service import write
from apps.student.models import Student
from apps.types import OnlineState, PaymentKind, PaymentMethod

EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)
LEAST, MOST = Decimal(1_000), Decimal(100_000_000)  # so'm


class Why(Enum):
    CLOSED = auto()  # the centre does not take such payments now
    NO_STUDENT = auto()
    WRONG_AMOUNT = auto()
    NO_PAYMENT = auto()
    EXISTS = auto()
    PAID = auto()
    CANCELLED = auto()


class Refused(Exception):
    def __init__(self, why: Why):
        self.why = why


class Gateway:
    """`lifetime`: a payment that is not finished in this time never will be."""

    def __init__(
        self, session: AsyncSession, provider: PaymentProvider, lifetime: timedelta
    ):
        self.session, self.provider, self.lifetime = session, provider, lifetime

    async def enter(self) -> None:
        """Only after the request has proved that it comes from them."""
        await enter_centre(self.session, Scope(self.provider.centre_id))

    async def check(self, code: object, amount: Decimal | None) -> Student:
        """Can this student be paid for? `amount` is empty when they do not know yet."""
        if not self.provider.is_active:
            raise Refused(Why.CLOSED)
        # People type the code by hand.
        code = "".join(str(code or "").split()).upper()[:20]
        statement = select(Student).where(Student.code == code)
        student = (await self.session.exec(statement)).first()
        if student is None:
            raise Refused(Why.NO_STUDENT)
        if amount is not None and not LEAST <= amount <= MOST:
            raise Refused(Why.WRONG_AMOUNT)
        return student

    async def find(self, external_id: object) -> OnlinePayment | None:
        """Locked: nobody else changes it until we have answered."""
        statement = (
            select(OnlinePayment)
            .where(
                OnlinePayment.provider_id == self.provider.id,
                OnlinePayment.external_id == str(external_id),
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return (await self.session.exec(statement)).first()

    async def get(self, external_id: object) -> OnlinePayment:
        payment = await self.find(external_id)
        if payment is None:
            raise Refused(Why.NO_PAYMENT)
        return payment

    async def create(
        self, external_id: object, code: object, amount: Decimal, at: datetime
    ) -> tuple[OnlinePayment, bool]:
        """The payment, and whether it is new."""
        await one_at_a_time(self.session, f"online {external_id}")
        if payment := await self.find(external_id):
            return payment, False
        student = await self.check(code, amount)
        payment = OnlinePayment(
            provider_id=self.provider.id,
            student_id=student.id,
            external_id=str(external_id),
            amount=amount,
            external_time=at,
        )
        await save(self.session, payment)
        return payment, True

    async def perform(self, payment: OnlinePayment) -> None:
        """The money has been taken from the card. Also for a student who has left."""
        if payment.state is OnlineState.PAID:
            raise Refused(Why.PAID)
        if payment.state is OnlineState.CREATED and self._is_late(payment):
            await self.cancel(payment, reason=4)
        if payment.state is not OnlineState.CREATED:
            raise Refused(Why.CANCELLED)
        paid = await self._write(payment, PaymentKind.PAYMENT)
        payment.state = OnlineState.PAID
        payment.payment_id, payment.paid_at = paid.id, paid.paid_at
        await save(self.session, payment)

    async def cancel(self, payment: OnlinePayment, reason: int | None = None) -> None:
        """Before the payment nothing has to be undone, after it this is a refund.

        The money is already on its way back to the card, so the balance is not asked:
        it may become a debt.
        """
        if payment.state in (OnlineState.CANCELLED, OnlineState.REFUNDED):
            raise Refused(Why.CANCELLED)
        if payment.state is OnlineState.PAID:
            payment.refund_id = (await self._write(payment, PaymentKind.REFUND)).id
            payment.state = OnlineState.REFUNDED
        else:
            payment.state = OnlineState.CANCELLED
        payment.cancelled_at, payment.cancel_reason = clock.now(), reason
        await save(self.session, payment)

    def _is_late(self, payment: OnlinePayment) -> bool:
        return clock.now() - payment.external_time > self.lifetime

    async def _write(self, payment: OnlinePayment, kind: PaymentKind):
        statement = select(Student).where(Student.id == payment.student_id)
        statement = statement.execution_options(include_deleted=True)
        student = (await self.session.exec(statement)).one()
        method = PaymentMethod(self.provider.kind.value)
        return await write(
            self.session,
            student,
            kind,
            payment.amount,
            method,
            branch_id=student.branch_id,
            commit=False,
        )


async def close_abandoned(session: AsyncSession) -> None:
    """Somebody opened the page of a payment system and did not pay.

    Nobody will tell us about it. A day is longer than all of them wait for the money.
    """
    await session.exec(
        update(OnlinePayment)
        .where(
            OnlinePayment.state == OnlineState.CREATED,
            OnlinePayment.created_at < clock.now() - clock.DAY,
        )
        .values(state=OnlineState.CANCELLED, cancelled_at=clock.now(), cancel_reason=4)
    )
    await session.commit()


def short_name(student: Student) -> str:
    """Enough for a parent to see a wrong code, and for a stranger to learn nothing."""
    return f"{student.first_name} {student.last_name[:1]}."


def from_tiyin(amount: object) -> Decimal:
    """Refused if it is not a whole number above zero."""
    if isinstance(amount, bool) or not isinstance(amount, int) or amount <= 0:
        raise Refused(Why.WRONG_AMOUNT)
    return Decimal(amount) / 100


def to_tiyin(amount: Decimal) -> int:
    return int(amount * 100)


def from_ms(value: int) -> datetime:
    return EPOCH + timedelta(milliseconds=value)


def to_ms(value: datetime | None) -> int:
    """The same moment is always the same number, so a repeated answer is equal."""
    return (value - EPOCH) // timedelta(milliseconds=1) if value else 0
