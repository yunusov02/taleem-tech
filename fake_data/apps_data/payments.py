import random
from sqlmodel.ext.asyncio.session import AsyncSession
from apps.branch.models import Branch
from apps.centre.models import Centre
from apps.db.engine import engine

from sqlmodel import select

from faker import Faker

from apps.hr.models import BranchEmployees
from apps.payments.payment.models import Payment
from apps.student.models import Student
from apps.types import PaymentStatus, PaymentTypes, UserTypes
from apps.users.models import Users


faker = Faker()


async def generate_fake_payment_data():
    async with AsyncSession(engine) as session:
        
        centres = await session.exec(select(Centre))

        for centre in centres.all():
            branches = await session.exec(select(Branch).where(Branch.centre == centre))

            for branch in branches.all():

                branch_empl = await session.exec(
                    select(BranchEmployees)
                    .join(BranchEmployees.employee)
                    .where(BranchEmployees.branch == branch)
                    .where(Users.title == UserTypes.ADMIN)
                )

                author = branch_empl.first().employee

                students = await session.exec(select(Student).where(Student.branch  == branch))

                for student in students.all():
                    for _ in range(2):
                        payment = Payment(
                            amount=random.randint(500_000, 1_000_000),
                            type=random.choice(list(PaymentTypes)),
                            status=PaymentStatus.APPROVED,
                            student=student,
                            author=author,
                            branch=branch
                        )

                        session.add(payment)

                        student.balance += payment.amount
        
        await session.commit()
                    

