from datetime import date
from decimal import Decimal
from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError
from sqlmodel import update
from apps.branch.models import Branch
from apps.db.commands import custom_select
from apps.dependencies import CommonParametersDependency, SessionDependency
from apps.service import BaseService
from apps.student.models import Student
from apps.student.service import StudentService
from apps.types import PaymentStatus, PaymentTypes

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

    
    @classmethod
    async def create(
        cls,
        payment_data: PaymentCreateSchema,
        session: SessionDependency,
    ) -> Payment:

        if Decimal(payment_data.amount) <= 0:
            raise HTTPException(status_code=400, detail="Amount must be positive")

        student = await StudentService.get_by_id(payment_data.student_id, session)

        if student is None:
            raise HTTPException(status_code=404, detail="Student not found")

        payment = Payment(**payment_data.model_dump())

        try:
            session.add(payment)
            await session.flush()

            await session.exec(
                update(Student)
                .where(Student.id == student.id)
                .values(balance=Student.balance + payment.amount)
            )

            await session.commit()
        except IntegrityError as e:
            await session.rollback()
            raise HTTPException(status_code=400, detail="Payment could not be created") from e
        except Exception:
            await session.rollback()
            raise

        await session.refresh(payment)

        return payment

    
    @classmethod
    async def update(
        cls,
        payment_id: str,
        payment_data: PaymentUpdateSchema,
        session: SessionDependency,
    ) -> Payment | None:
        
        payment = await cls.get_by_id(payment_id, session)

        if not payment:
            raise HTTPException(status_code=404, detail="Payment not found")
        
        if payment.status == PaymentStatus.CANCELED:
            raise HTTPException(status_code=400, detail="Cannot update a canceled payment")
        
        if payment.created_at.date() != date.today():
            raise HTTPException(status_code=400, detail="Only today's payments can be updated")

        if Decimal(payment_data.amount) <= 0:
            raise HTTPException(status_code=400, detail="Amount must be positive")

        old_amount = payment.amount
        new_amount = Decimal(payment_data.amount)

        for key, value in payment_data.model_dump(exclude_unset=True).items():
            setattr(payment, key, value)

        try:
            session.add(payment)
            await session.flush()

            balance_difference = new_amount - old_amount
            if balance_difference != 0:
                await session.exec(
                    update(Student)
                    .where(Student.id == payment.student_id)
                    .values(balance=Student.balance + balance_difference)
                )

            await session.commit()
        except IntegrityError as e:
            await session.rollback()
            raise HTTPException(status_code=400, detail="Payment could not be updated") from e
        except Exception:
            await session.rollback()
            raise

        await session.refresh(payment)

        return payment


    @classmethod
    async def cancel_payment(
        cls,
        payment_id: str,
        session: SessionDependency,
    ) -> Payment:
        
        payment = await cls.get_by_id(payment_id, session)

        if not payment:
            raise HTTPException(status_code=404, detail="Payment not found")
        
        if payment.status == PaymentStatus.CANCELED:
            raise HTTPException(status_code=400, detail="Cannot cancel a canceled payment")
        
        if payment.created_at.date() != date.today():
            raise HTTPException(status_code=400, detail="Only today's payments can be canceled")

        student = await StudentService.get_by_id(payment.student_id, session)

        if not student:
            raise HTTPException(status_code=404, detail="Associated student not found")

        try:

            payment.status = PaymentStatus.CANCELED
            session.add(payment)

            await session.exec(
                update(Student)
                .where(Student.id == student.id)
                .values(balance=Student.balance - payment.amount)
            )

            await session.commit()
        except Exception as e:
            await session.rollback()
            raise HTTPException(status_code=400, detail="Payment could not be canceled") from e

        await session.refresh(payment)

        return payment
    
