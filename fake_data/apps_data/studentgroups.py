from datetime import datetime, timedelta
from random import randint, choices
from faker import Faker
from sqlmodel import select, func
from sqlmodel.ext.asyncio.session import AsyncSession

from apps.branch.models import Branch
from apps.centre.models import Centre
from apps.course.models import Course
from apps.group.groups.models import Group
from apps.student.models import Student
from apps.db.engine import engine

from apps.group.studentgroup.models import StudentGroup, DiscountStudentGroup
from apps.room.models import Room
from apps.types import UserTypes
from apps.users.models import Users


faker = Faker()


async def generate_fake_student_groups():



    async with AsyncSession(engine) as session:
        res = await session.exec(select(Centre))
        centres = res.all()

        for centre in centres:

            res = await session.exec(select(Users).where(Users.centre == centre).where(Users.title == UserTypes.ADMIN))
            admin = res.first()

            res = await session.exec(select(Branch).where(Branch.centre == centre))
            branchs = res.all()

            for branch in branchs:

                res = await session.exec(select(Student).where(Student.branch == branch))
                students = res.all()

                res = await session.exec(
                    select(func.count()).select_from(Student).where(Student.branch == branch)
                )
                student_count = res.one()

                res = await session.exec(select(Group).where(Group.branch == branch))
                groups = res.all()

                for group in groups:
                    
                    students = choices(students, k=randint(1, student_count-1))

                    for student in students:
                        studentgroup = StudentGroup(
                            student=student,
                            group=group,
                            active=True,
                            author=admin
                        )

                        session.add(studentgroup)
        
        await session.commit()



