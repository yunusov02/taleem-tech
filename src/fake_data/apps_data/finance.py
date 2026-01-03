import random
from datetime import datetime, timedelta

from faker import Faker
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from src.apps.branch.models import Branch
from src.apps.centre.models import Centre
from src.apps.finance.models import Expense, Invoice, Salary
from src.apps.hr.models import Attendance, BranchEmployees, WorkDays
from src.apps.users.models import Users
from src.core.types import (
    AttendanceType,
    ExpenseCategory,
    ExpenseFrequency,
    InvoiceTypes,
    SalaryTypes,
    UserTypes,
    WeekDays,
)
from src.db.engine import engine

faker = Faker()


async def generate_fake_finance_data():
    async with AsyncSession(engine) as session:

        centres = await session.exec(select(Centre))
        centres = centres.all()

        for centre in centres:
            branches = await session.exec(
                select(Branch).where(Branch.centre_id == centre.id)
            )
            branches = branches.all()

            for branch in branches:
                # Expenses

                for _ in range(15):

                    expense = Expense(
                        name=faker.word(),
                        amount=random.randint(5000, 50000),
                        frequency=random.choice(list(ExpenseFrequency)),
                        category=random.choice(list(ExpenseCategory)),
                        description=faker.text(max_nb_chars=30),
                        active=True,
                        branch=branch,
                    )

                    session.add(expense)

                # Invoices
                for _ in range(20):

                    invoice = Invoice(
                        manager=branch.manager,
                        approved=True,
                        amount=200000,
                        type=random.choice(list(InvoiceTypes)),
                        description=faker.text(max_nb_chars=20),
                        branch=branch,
                        author_id=branch.manager_id,
                    )

                    session.add(invoice)

                # Salaries

                branchemployees = await session.exec(
                    select(BranchEmployees).where(BranchEmployees.branch == branch)
                )

                branchemployees = branchemployees.all()

                for be in branchemployees:

                    salary = Salary(
                        employee=be.employee,
                        appr_emp=True,
                        appr_man=True,
                        amount=1_000_000,
                        bonus=200_000,
                        manager=branch.manager,
                        branch=branch,
                    )

                    session.add(salary)

        await session.commit()
