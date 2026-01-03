import random
from datetime import datetime, timedelta

from faker import Faker
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from src.apps.branch.models import Branch
from src.apps.centre.models import Centre
from src.apps.hr.models import Attendance, BranchEmployees, WorkDays
from src.apps.users.models import Users
from src.core.types import AttendanceType, SalaryTypes, UserTypes, WeekDays
from src.db.engine import engine

faker = Faker()


async def generate_fake_hr_data():
    async with AsyncSession(engine) as session:
        centres = (await session.exec(select(Centre))).all()

        for centre in centres:
            users = (
                await session.exec(
                    select(Users)
                    .where(Users.centre_id == centre.id)
                    .where(Users.title != UserTypes.CEO)
                )
            ).all()

            branches = (
                await session.exec(select(Branch).where(Branch.centre_id == centre.id))
            ).all()

            for branch in branches:
                for user in users:

                    salary_type = random.choice(list(SalaryTypes))
                    percentage = (
                        random.randint(10, 50)
                        if salary_type == SalaryTypes.PERCENTAGE
                        else 0
                    )

                    branch_employee = BranchEmployees(
                        employee=user,
                        salary_type=salary_type,
                        base_salary=random.randint(1_000_000, 5_000_000),
                        percentage=percentage,
                        branch=branch,
                    )
                    session.add(branch_employee)
                    await session.flush()  # flush to get ID

                    emp_days = random.sample(list(WeekDays), k=random.randint(1, 7))

                    for day in emp_days:
                        base_dt = faker.date_time_this_year()
                        start_time = base_dt.time()
                        end_time = (base_dt + timedelta(hours=1)).time()

                        work_day = WorkDays(
                            day=day.value,
                            start_time=start_time,
                            end_time=end_time,
                            branchemployee=branch_employee,
                        )
                        session.add(work_day)
                        await session.flush()

                        attendance = Attendance(
                            here=AttendanceType.HERE,
                            day=work_day.day,
                            start_time=start_time,
                            end_time=end_time,
                            branchemployee=branch_employee,
                        )
                        session.add(attendance)

        await session.commit()
