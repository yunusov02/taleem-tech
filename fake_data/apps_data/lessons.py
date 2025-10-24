from datetime import datetime, timedelta
from random import randint, choice
from faker import Faker
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from apps.centre.models import Centre
from apps.course.models import Course
from apps.db.engine import engine

from apps.group.groups.models import Group
from apps.group.studentgroup.models import StudentGroup

faker = Faker()


async def generate_fake_lessons():

    async with AsyncSession(engine) as session:

        centres = (await session.exec(select(Centre))).all()

        for centre in centres:

            st = select(StudentGroup).where(StudentGroup)

            
        await session.commit()

