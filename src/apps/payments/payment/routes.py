from fastapi import APIRouter, HTTPException, status

from src.core.dependencies import CommonParametersDependency, SessionDependency
from src.core.errors import ResourceNotFound

from .models import Payment
from .schemas import PaymentCreateSchema, PaymentReadSchema, PaymentUpdateSchema
from .service import PaymentService

payments = APIRouter()


@payments.get("/", response_model=list[PaymentReadSchema])
async def get_all_payments(
    session: SessionDependency, commons: CommonParametersDependency
) -> list[PaymentReadSchema]:

    payments = await PaymentService.get_all(session, commons)

    return payments


@payments.get("/{payment_id}", response_model=PaymentReadSchema)
async def get_payment_by_id(
    payment_id: str, session: SessionDependency
) -> PaymentReadSchema | None:

    payment = await PaymentService.get_by_id(payment_id, session)

    if payment is None:
        raise ResourceNotFound("Payment")

    return payment


@payments.post(
    "/", response_model=PaymentReadSchema, status_code=status.HTTP_201_CREATED
)
async def create_payment(
    payment_data: PaymentCreateSchema, session: SessionDependency
) -> PaymentReadSchema | None:

    payment = await PaymentService.create(payment_data, session)

    return payment


@payments.put(
    "/{payment_id}", response_model=PaymentReadSchema, status_code=status.HTTP_200_OK
)
async def update_payment(
    payment_id: str, payment_data: PaymentUpdateSchema, session: SessionDependency
) -> PaymentReadSchema | None:

    payment_to_update = await PaymentService.update(payment_id, payment_data, session)

    if payment_to_update is None:
        raise ResourceNotFound("Payment")

    return payment_to_update


@payments.delete("/{payment_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_payment(payment_id: str, session: SessionDependency) -> None:

    payment_to_delete = await PaymentService.delete(payment_id, session)

    if not payment_to_delete:
        raise ResourceNotFound("Payment")
