from datetime import datetime, time, timedelta
from random import randint, choice
from faker import Faker
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from apps.centre.models import Centre
from apps.course.models import Course
from apps.db.engine import engine

from apps.branch.models import Branch
from apps.group.groups.models import Group, GroupTimes
from apps.room.models import Room
from apps.users.models import Users

from apps.types import UserTypes, GroupPaymentTypes, Days, WeekDays

faker = Faker()


async def generate_fake_groups():

    week_days_data = {
        Days.ALL_DAYS: [WeekDays.MONDAY, WeekDays.TUESDAY, WeekDays.WEDNESDAY, WeekDays.THURSDAY, WeekDays.FRIDAY, WeekDays.SATURDAY, WeekDays.SUNDAY],
        Days.ODD_DAYS: [WeekDays.MONDAY, WeekDays.WEDNESDAY, WeekDays.FRIDAY],
        Days.EVEN_DAYS: [WeekDays.TUESDAY, WeekDays.THURSDAY, WeekDays.SATURDAY],
        Days.CUSTOM: [WeekDays.MONDAY, WeekDays.TUESDAY, WeekDays.WEDNESDAY, WeekDays.THURSDAY, WeekDays.FRIDAY]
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

                    # Round nearest Hour
                    hour = base_dt.hour
                    minute = base_dt.minute

                    if minute >= 30:
                        hour += 1  # round up
                    hour %= 24 

                    start_time = base_dt.replace(hour=hour, minute=0, second=0, microsecond=0).time()

                    dt_start = datetime.combine(datetime.today(), start_time)
                    dt_end = dt_start + timedelta(hours=randint(2, 5))
                    end_time = dt_end.time()

                    if end_time > time(0, 0, 0):
                        end_time = time(23, 0, 0)
                    
                    for day in days:
                        group_times = GroupTimes(
                            group=group,
                            start_time=start_time,
                            end_time=end_time,
                            week_days=day.value
                        )

                        session.add(group_times)
                        await session.flush()

        await session.commit()

