from datetime import datetime, time, timedelta
from random import choice, randint

from faker import Faker
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from src.apps.branch.models import Branch
from src.apps.centre.models import Centre
from src.apps.course.models import Course
from src.apps.group.groups.models import Group, GroupTimes
from src.apps.room.models import Room
from src.apps.users.models import Users
from src.core.types import Days, GroupPaymentTypes, UserTypes, WeekDays
from src.db.engine import engine

faker = Faker()


async def generate_fake_groups():

    week_days_data = {
        Days.ALL_DAYS: [
            WeekDays.MONDAY,
            WeekDays.TUESDAY,
            WeekDays.WEDNESDAY,
            WeekDays.THURSDAY,
            WeekDays.FRIDAY,
            WeekDays.SATURDAY,
            WeekDays.SUNDAY,
        ],
        Days.ODD_DAYS: [WeekDays.MONDAY, WeekDays.WEDNESDAY, WeekDays.FRIDAY],
        Days.EVEN_DAYS: [WeekDays.TUESDAY, WeekDays.THURSDAY, WeekDays.SATURDAY],
        Days.CUSTOM: [
            WeekDays.MONDAY,
            WeekDays.TUESDAY,
            WeekDays.WEDNESDAY,
            WeekDays.THURSDAY,
            WeekDays.FRIDAY,
        ],
    }

    def get_perfect_time():

        start_time, end_time = None, None

        while True:
            start_hour = randint(6, 23)
            end_hour = randint(6, 23)

            if start_hour < end_hour:
                start_time = time(start_hour, 0, 0, 0)
                end_time = time(end_hour, 0, 0, 0)
                break

        return start_time, end_time

    async with AsyncSession(engine) as session:

        centres = await session.exec(select(Centre))

        for centre in centres.all():
            r = await session.exec(select(Branch).where(Branch.centre == centre))
            branchs = r.all()

            r = await session.exec(select(Course).where(Course.centre == centre))
            courses = r.all()

            t = await session.exec(
                select(Users)
                .where(Users.centre == centre)
                .where(Users.title == UserTypes.ADMIN)
            )
            admins = t.all()

            t = await session.exec(
                select(Users)
                .where(Users.centre == centre)
                .where(Users.title == UserTypes.TEACHER)
            )
            teachers = t.all()

            for branch in branchs:

                t = await session.exec(select(Room).where(Room.branch == branch))
                rooms = t.all()

                for _ in range(randint(2, 4)):
                    group = Group(
                        name=faker.name(),
                        course=choice(courses),
                        room=choice(rooms),
                        branch=branch,
                        author=choice(admins),
                        teacher=choice(teachers),
                        payment_type=choice(list(GroupPaymentTypes)),
                        amount=randint(200000, 1000000),
                    )

                    session.add(group)
                    await session.flush()

                    frequency = choice(list(Days))
                    days = week_days_data[frequency]

                    start_time, end_time = get_perfect_time()

                    for day in days:
                        group_times = GroupTimes(
                            group=group,
                            start_time=start_time,
                            end_time=end_time,
                            week_days=day.value,
                        )

                        session.add(group_times)
                        await session.flush()

        await session.commit()
