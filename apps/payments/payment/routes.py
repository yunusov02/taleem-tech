from fastapi import APIRouter, status

from apps.auth.dependencies import ACCOUNTING, CASHIERS
from apps.auth.tenancy import OwnedPayment, TenantDependency
from apps.branch.models import Branch
from apps.dependencies import CommonParametersDependency, SessionDependency
from apps.student.models import Student

from .models import Payment
from .schemas import PaymentCreateSchema, PaymentReadSchema, PaymentUpdateSchema
from .service import PaymentService

payments = APIRouter()


@payments.get("/", response_model=list[PaymentReadSchema], dependencies=[CASHIERS])
async def get_all_payments(
    session: SessionDependency,
    commons: CommonParametersDependency,
    tenant: TenantDependency,
):
    return await PaymentService.get_all(session, commons, tenant.owns(Payment))


@payments.get(
    "/{payment_id}", response_model=PaymentReadSchema, dependencies=[CASHIERS]
)
async def get_payment_by_id(payment: OwnedPayment):
    return payment


@payments.post(
    "/",
    response_model=PaymentReadSchema,
    status_code=status.HTTP_201_CREATED,
    dependencies=[CASHIERS],
)
async def create_payment(
    payment_data: PaymentCreateSchema,
    session: SessionDependency,
    tenant: TenantDependency,
):
    await tenant.check(
        (Student, payment_data.student_id), (Branch, payment_data.branch_id)
    )
    payment_data.author_id = tenant.user.id
    return await PaymentService.create(payment_data, session)


# Administrators take money but cannot change or cancel what they have recorded.


@payments.put(
    "/{payment_id}", response_model=PaymentReadSchema, dependencies=[ACCOUNTING]
)
async def update_payment(
    payment: OwnedPayment, payment_data: PaymentUpdateSchema, session: SessionDependency
):
    payment_data.author_id = payment.author_id
    return await PaymentService.update(payment.id, payment_data, session)


@payments.post(
    "/{payment_id}/cancel",
    response_model=PaymentReadSchema,
    dependencies=[ACCOUNTING],
)
async def cancel_payment(payment: OwnedPayment, session: SessionDependency):
    """Payments are never deleted: the row stays, the balance is corrected."""
    return await PaymentService.cancel_payment(payment.id, session)
