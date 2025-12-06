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

            res = await session.exec(
                select(Users).where(
                    Users.centre == centre, Users.title == UserTypes.ADMIN
                )
            )
            admin = res.first()

            res = await session.exec(select(Branch).where(Branch.centre == centre))
            branches = res.all()

            for branch in branches:

                res = await session.exec(select(Student).where(Student.branch == branch))
                branch_students = res.all()

                total_students = len(branch_students)

                if total_students <= 1:
                    continue

                res = await session.exec(select(Group).where(Group.branch == branch))
                groups = res.all()

                for group in groups:

                    subset = choices(branch_students, k=randint(1, total_students - 1))

                    for student in subset:
                        
                        # Use IDs directly to avoid lazy loading issues
                        student_id = student.id
                        group_id = group.id

                        studentgroup = await session.exec(
                            select(StudentGroup).where(
                                StudentGroup.student_id == student_id,
                                StudentGroup.group_id == group_id,
                            )
                        )
                        existing_sg = studentgroup.first()

                        if existing_sg:
                            continue

                        try:
                            sg = StudentGroup(
                                student=student, 
                                group=group, 
                                active=True, 
                                author=admin
                            )
                            session.add(sg)
                        except:
                            continue

        await session.commit()
        
                        