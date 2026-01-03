import random

from faker import Faker
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from src.apps.branch.models import Branch
from src.apps.centre.models import Centre
from src.apps.hr.models import BranchEmployees
from src.apps.payments.payment.models import Payment
from src.apps.student.models import Student
from src.apps.users.models import Users
from src.core.types import PaymentStatus, PaymentTypes, UserTypes
from src.db.engine import engine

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

                students = await session.exec(
                    select(Student).where(Student.branch == branch)
                )

                for student in students.all():
                    for _ in range(2):
                        payment = Payment(
                            amount=random.randint(500_000, 1_000_000),
                            type=random.choice(list(PaymentTypes)),
                            status=PaymentStatus.APPROVED,
                            student=student,
                            author=author,
                            branch=branch,
                        )

                        session.add(payment)

                        student.balance += payment.amount

        await session.commit()
