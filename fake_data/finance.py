from datetime import datetime, timedelta
import random
from sqlmodel.ext.asyncio.session import AsyncSession
from apps.branch.models import Branch
from apps.centre.models import Centre
from apps.db.engine import engine

from sqlmodel import select

from faker import Faker

from apps.finance.models import Invoice, Salary
from apps.hr.models import Attendance, BranchEmployees, WorkDays
from apps.types import AttendanceType, InvoiceCategory, InvoiceTypes, SalaryTypes, UserTypes, WeekDays
from apps.users.models import Users



faker = Faker()

async def generate_fake_finance_data():
    async with AsyncSession(engine) as session:

        centres = await session.exec(select(Centre))
        centres = centres.all()

        for centre in centres:
            branches = await session.exec(select(Branch).where(Branch.centre_id == centre.id))
            branches = branches.all()

            for branch in branches:
                
                # Invoices 
                for _ in range(20):

                    invoice = Invoice(
                        manager=branch.manager,
                        approved=True,
                        amount=200000,
                        type=random.choice(list(InvoiceTypes)),
                        category=random.choice(list(InvoiceCategory)),
                        description=faker.text(max_nb_chars=20),
                        branch=branch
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
                        branch=branch
                    )

                    session.add(salary)
        
        await session.commit()

