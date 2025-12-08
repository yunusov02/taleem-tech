from datetime import datetime, timedelta
from decimal import Decimal
from random import randint, choice
from faker import Faker
from sqlmodel import select
from sqlalchemy.orm import selectinload
from sqlmodel.ext.asyncio.session import AsyncSession

from apps.db.engine import engine

from apps.group.groups.models import Group, GroupTimes
from apps.group.groups.service import GroupService, GroupTimesService
from apps.group.studentgroup.models import StudentGroup
from apps.group.studentgroup.service import StudentGroupService
from apps.lessons.models import LessonStudents, Lessons
from apps.lessons.service import LessonsService
from apps.types import WeekDays, AttendanceType

faker = Faker()

async def generate_fake_lessons():

    today = datetime.now().date()
    start_date = today.replace(day=1)

    async with AsyncSession(engine) as session:

        groups = (await session.exec(
            select(Group).options(selectinload(Group.times))
        )).all()

        for day_offset in range(30):
            lesson_date = start_date + timedelta(days=day_offset)
            weekday_int = lesson_date.weekday()
            weekday_enum = WeekDays.from_int(weekday_int)

            print(lesson_date, weekday_enum.name, weekday_enum.value)

            for group in groups:

                for time in group.times:
                    print(time.week_days, weekday_enum.value, str(time.week_days) != weekday_enum.value)
                    if str(time.week_days) != weekday_enum.value:
                        continue

                    lesson = Lessons(
                        lesson_date=lesson_date,
                        group_id=group.id,
                        teacher_id=group.teacher_id,
                        author_id=group.author_id,
                        curriculum_id=None,
                        bonus=False,
                        made=True,
                    )
                    session.add(lesson)
                    await session.flush()

                    student_groups = (await session.exec(
                        select(StudentGroup)
                        .where(StudentGroup.group_id == group.id)
                        .where(StudentGroup.active == True)
                    )).all()

                    for sg in student_groups:
                        session.add(LessonStudents(
                            lesson_id=lesson.id,
                            student_id=sg.student_id,
                            here=choice(list(AttendanceType)),
                            amount=Decimal(group.amount / 12).quantize(Decimal('0.01'))
                        ))
                    
        await session.commit()
