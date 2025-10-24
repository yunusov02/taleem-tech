from apps.db.commands import custom_select
from apps.dependencies import CommonParametersDependency, SessionDependency
from apps.service import BaseService

from .models import Payment
from .schemas import (
    PaymentReadSchema,
    PaymentCreateSchema,
    PaymentUpdateSchema
)

class PaymentService(
    BaseService[Payment, PaymentCreateSchema, PaymentUpdateSchema]
):
    model = Payment

    @classmethod
    async def get_payments_by_student(
        cls,
        student_id: str,
        session: SessionDependency,
        commons: CommonParametersDependency
    ) -> list[PaymentReadSchema] | None:
        
        statement = custom_select(Payment, commons, Payment.student_id == student_id)

        payments = await session.exec(statement)

        return payments.all()
    
    

