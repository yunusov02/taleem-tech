from datetime import datetime, timedelta
from random import randint, choice
from faker import Faker
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from apps.centre.models import Centre
from apps.course.models import Course
from apps.db.engine import engine

from apps.branch.models import Branch
from apps.group.models.groups import Group, GroupTimes
from apps.room.models import Room
from apps.users.models import Users

from apps.types import UserTypes, GroupPaymentTypes, Days

faker = Faker()


async def generate_fake_groups():

    week_days_data = {
        Days.ALL_DAYS: [1, 2, 3, 4, 5, 6, 7],
        Days.ODD_DAYS: [1, 3, 5],
        Days.EVEN_DAYS: [2, 4, 6],
        Days.CUSTOM: [1, 2, 3, 4]
    }


    async with AsyncSession(engine) as session:

        centres = await session.exec(select(Centre))

        for centre in centres.all():
            r = await session.exec(select(Branch).where(Branch.centre == centre))
            branchs = r.all()
            
            r = await session.exec(select(Course).where(Course.centre == centre))
            courses = r.all()


            t = await session.exec(select(Users).where(Users.centre == centre).where(Users.title == UserTypes.ADMIN))
            admins = t.all()

            t = await session.exec(select(Users).where(Users.centre == centre).where(Users.title == UserTypes.TEACHER))
            teachers = t.all()

            for branch in branchs:

                t = await session.exec(select(Room).where(Room.branch == branch))
                rooms = t.all()

                for _ in range(randint(2, 4)):
                    group = Group(
                        name = faker.name(),
                        course=choice(courses),
                        room=choice(rooms),
                        branch=branch,
                        author=choice(admins),
                        teacher=choice(teachers),
                        payment_type=choice(list(GroupPaymentTypes)),
                        amount=randint(200000, 1000000)
                    )

                    session.add(group)
                    await session.flush()

                    frequency = choice(list(Days))
                    days = week_days_data[frequency]

                    base_dt = faker.date_time_this_year()
                    start_time = base_dt.time()
                    end_time   = (base_dt + timedelta(hours=1)).time()
                    
                    for day in days:
                        group_times = GroupTimes(
                            group=group,
                            start_time=start_time,
                            end_time=end_time,
                            week_days=day
                        )

                        session.add(group_times)
                        await session.flush()

        await session.commit()


                





