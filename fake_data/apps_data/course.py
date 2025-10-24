from faker import Faker
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from apps.db.engine import engine

from apps.centre.models import Centre
from apps.course.models import Course, Curriculum


fake = Faker()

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

                # Generate curriculum for course
                for _ in range(10):
                    curriculum = Curriculum(
                        name=fake.name(),
                        description=fake.text()[:25],
                        course_id=course.id
                    )
                    session.add(curriculum)

                # child (sub) courses
                for course_name in course_list:
                    new_course = Course(
                        name=course_name,
                        centre_id=centre.id,
                        parent_id=course.id
                    )
                    session.add(new_course)
                    await session.flush()

                    # Generate curriculum for child course
                    for _ in range(10):
                        curriculum = Curriculum(
                            name=fake.name(),
                            description=fake.text()[:25],
                            course_id=new_course.id
                        )

                        session.add(curriculum)

        await session.commit()

