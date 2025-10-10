from random import randint

from faker import Faker
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from apps.db.engine import engine

from apps.centre.models import Centre
from apps.branch.models import Branch
from apps.room.models import Room
from apps.course.models import Course
from apps.types import UserTypes
from apps.users.models import Users


fake = Faker()


async def generate_fake_centre():

    async with AsyncSession(engine) as session:
        
        for _ in range(10):
            centre = Centre(
                name=fake.company()[:20],
                phone=fake.phone_number(),
                description=fake.text(max_nb_chars=50)
            )
            session.add(centre)

        await session.commit()


async def generate_fake_branch():

    async with AsyncSession(engine) as session:

        statement = select(Centre)
        centres = await session.exec(statement)
        centres = centres.all()

        statement = select(Users).where(Users.title == UserTypes.MANAGER)
        manager = await session.exec(statement)
        manager = manager.first()

        for centre in centres:

            count_of_branches = randint(1, 3)

            for _ in range(count_of_branches):

                branch = Branch(
                    name= f"{centre.name} - {fake.city()}"[:30],
                    location=fake.address(),
                    centre_id=centre.id,
                    manager=manager
                )

                session.add(branch)
            
        await session.commit()


async def generate_fake_room():
    async with AsyncSession(engine) as session:

        statement = select(Branch)
        branches = await session.exec(statement)
        branches = branches.all()

        for branch in branches:

            count_of_rooms = randint(1, 5)

            for _ in range(count_of_rooms):
                room = Room(
                    name=fake.color_name()[:30],
                    capacity=randint(10, 50),
                    branch_id=branch.id
                )
                session.add(room)
        await session.commit()


async def generate_fake_course():
    courses = {
        "Math": ["Math 1", "Math 2", "Math 3", "Math 4"],
        "English": [
            "Beginner",
            "Pre Intermediate",
            "Intermediate",
            "Upper Intermediate",
            "Advanced"
        ],
        "IT": ["Foundation", "C", "C++", "Python", "Backend", "Frontend"]
    }

    async with AsyncSession(engine) as session:
        
        statement = select(Centre)
        centres = await session.exec(statement)
        centres = centres.all()

        for centre in centres:

            for main_course, course_list in courses.items():

                # main (parent) course
                course = Course(
                    name=main_course,
                    centre=centre
                )
                session.add(course)
                await session.flush()  # to get the id of the parent course

                # child (sub) courses
                for course_name in course_list:
                    new_course = Course(
                        name=course_name,
                        centre_id=centre.id,
                        parent_id=course.id
                    )
                    session.add(new_course)
        await session.commit()

