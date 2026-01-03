from datetime import datetime, timedelta
from decimal import Decimal
from random import choice, randint

from faker import Faker
from sqlalchemy.orm import selectinload
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from src.apps.group.groups.models import Group, GroupTimes
from src.apps.group.groups.service import GroupService, GroupTimesService
from src.apps.group.studentgroup.models import StudentGroup
from src.apps.group.studentgroup.service import StudentGroupService
from src.apps.lessons.models import Lessons, LessonStudents
from src.apps.lessons.service import LessonsService
from src.core.types import AttendanceType, GroupPaymentTypes, PaymentTypes, WeekDays
from src.db.engine import engine

faker = Faker()


async def generate_fake_lessons():

    today = datetime.now().date()
    start_date = today.replace(day=1)

    last_day = today.day

    async with AsyncSession(engine) as session:

        groups = (
            await session.exec(select(Group).options(selectinload(Group.times)))
        ).all()

        for day_offset in range(last_day):
            lesson_date = start_date + timedelta(days=day_offset)
            weekday_int = lesson_date.weekday()
            weekday_enum = WeekDays.from_int(weekday_int)

            for group in groups:

                for time in group.times:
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

                    student_groups = (
                        await session.exec(
                            select(StudentGroup)
                            .where(StudentGroup.group_id == group.id)
                            .where(StudentGroup.active == True)
                        )
                    ).all()

                    for sg in student_groups:
                        flag = (
                            group.payment_type == GroupPaymentTypes.FREE
                            or lesson.bonus == True
                        )

                        paid = True if flag else choice([True, False])
                        amount = (
                            0
                            if flag
                            else Decimal(group.amount / 12).quantize(Decimal("0.01"))
                        )
                        gived_teacher = flag

                        session.add(
                            LessonStudents(
                                lesson_id=lesson.id,
                                student_id=sg.student_id,
                                here=choice(list(AttendanceType)),
                                amount=amount,
                                paid=paid,
                                gived_teacher=gived_teacher,
                            )
                        )

        await session.commit()
