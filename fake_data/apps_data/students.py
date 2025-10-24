from datetime import datetime
from random import randint, choice
from faker import Faker
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from apps.db.engine import engine

from apps.branch.models import Branch
from apps.student.models import Student, StudentInfo
from apps.types import GenderType, StudentType


faker = Faker()

from .common import _fake_uzb_phone


async def generate_fake_students():
    async with AsyncSession(engine) as session:

        statement = select(Branch)
        
        branches = await session.exec(statement)

        for branch in branches.all():

            count_of_students = randint(8, 15)

            for _ in range(count_of_students):
                
                student = Student(
                    first_name=faker.first_name(),
                    last_name=faker.last_name(),
                    phone_number=_fake_uzb_phone(faker),
                    branch=branch,
                    status=faker.random_element([StudentType.ACTIVE, StudentType.FREEZE, StudentType.GRADUATED])
                )
                session.add(student)
                await session.flush() # assign student id
                
                student_info = StudentInfo(
                    student=student,
                    address=faker.address(),
                    longitude=faker.longitude(),
                    latitude=faker.latitude(),
                    birthday=faker.date_between_dates(
                        date_start=datetime(2007, 1, 1),
                        date_end=datetime(2015, 1, 1),
                    ),
                    gender=faker.random_element([GenderType.FEMALE, GenderType.MALE]),
                    guardian_name=faker.name(),
                    guardian_phone=_fake_uzb_phone(faker),
                    notes=faker.text(max_nb_chars=20)
                )
                session.add(student_info)
        
            await session.commit()


