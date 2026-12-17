"""Old debts that are paid in parts: one family is late, the others keep their word."""

from datetime import timedelta
from decimal import Decimal

from sqlmodel import func, select

from apps import clock
from apps.auth.tenancy import Tenant
from apps.enrollment.models import Enrollment
from apps.instalments.models import InstalmentPart, InstalmentPlan
from apps.payments.billing import balance_of
from apps.payments.models import LedgerEntry, Payment
from apps.payments.schemas import MoneyInput
from apps.payments.service import record
from apps.student.models import Student
from apps.types import EnrollmentStatus, LedgerKind, PaymentKind, PaymentMethod

AGO = timedelta(days=8)
# Days from the agreement to each part, what each part is, and whether it has been paid.
PLANS = [
    ((5, 35, 65), 200_000, False),
    ((6, 36, 66), 150_000, True),
    ((12, 26), 250_000, False),
]


async def divide_debts(tenant: Tenant) -> None:
    session, then = tenant.session, clock.now() - AGO
    lately = select(Payment.student_id).where(Payment.paid_at > then)
    learning = select(Enrollment.student_id).where(
        Enrollment.status == EnrollmentStatus.ACTIVE
    )
    # Whoever has paid ahead would not owe anything after an old debt comes to light.
    balance = balance_of(Student.id)
    students = (
        select(Student)
        .where(
            Student.id.in_(learning),
            Student.id.not_in(lately),
            balance.between(-100_000, 100_000),
        )
        .order_by(func.md5(Student.code))
        .limit(len(PLANS))
    )
    for student, (days, amount, is_paid) in zip(
        (await session.exec(students)).all(), PLANS, strict=False
    ):
        whole = Decimal(amount * len(days))
        session.add(
            LedgerEntry(
                student_id=student.id,
                branch_id=student.branch_id,
                kind=LedgerKind.ADJUSTMENT,
                amount=-whole,
                occurred_on=clock.local_date(then),
                description="O'tgan o'quv yilidan qolgan qarz",
                created_by_id=tenant.id,
                created_at=then,
            )
        )
        plan = InstalmentPlan(
            student_id=student.id,
            amount=whole,
            note="Onasi bilan telefonda kelishildi",
            created_by_id=tenant.id,
            created_at=then,
        )
        session.add(plan)
        await session.flush()
        for after in days:
            due_on = clock.local_date(then) + timedelta(days=after)
            session.add(
                InstalmentPart(plan_id=plan.id, due_on=due_on, amount=Decimal(amount))
            )
        if is_paid:
            money = MoneyInput(
                student_id=student.id, amount=amount, method=PaymentMethod.TRANSFER
            )
            await record(tenant, PaymentKind.PAYMENT, money, commit=False)
    await session.commit()
