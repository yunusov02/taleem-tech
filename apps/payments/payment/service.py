from apps.branch.models import Branch
from apps.db.commands import custom_select
from apps.dependencies import CommonParametersDependency, SessionDependency
from apps.service import BaseService
from apps.types import PaymentTypes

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
    
    @classmethod
    async def get_payments_by_branch(
        cls,
        branch_id: str,
        session: SessionDependency,
        commons: CommonParametersDependency,
        payment_type: PaymentTypes | None
    ) -> list[PaymentReadSchema]:
        
        statement = custom_select(
            Payment, 
            commons, 
            Payment.branch_id == branch_id, 
            Payment.type == payment_type if payment_type is not None else True
        )

        payments = await session.exec(statement)

        return payments.all()
    

    @classmethod
    async def get_payments_by_centre(
        cls,
        centre_id,
        session: SessionDependency,
        commons: CommonParametersDependency,
        payment_type: PaymentTypes | None
    ) -> list[PaymentReadSchema]:
        
        statement = (
            custom_select(Payment, commons, Payment.type == payment_type if payment_type is not None else True)
            .join(Branch)
            .where(Branch.centre_id == centre_id)
        )

        payments = await session.exec(statement)
        
        return payments.all()

    

