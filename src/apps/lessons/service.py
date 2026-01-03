import random
from ast import List
from datetime import date
from decimal import Decimal

from sqlalchemy.orm import selectinload
from sqlmodel import and_, desc, func, select

from src.apps.student.models import Student
from src.apps.users.service import UserService
from src.apps.group.groups.service import GroupService
from src.apps.group.studentgroup.service import (
    DiscountStudentGroupService,
    StudentGroupService,
)
from src.core.dependencies import CommonParametersDependency, SessionDependency
from src.core.errors import ResourceNotFound
from src.core.service import BaseService
from src.core.types import AttendanceType, GroupPaymentTypes, PaymentTypes, PaymentTypes
from src.db.commands import custom_select

from .models import Lessons, LessonStudents
from .schemas import (
    AttendanceCreateSchema,
    AttendanceUpdateSchema,
    LessonCreateSchema,
    LessonStudentsCreateSchema,
    LessonStudentsUpdateSchema,
    LessonUpdateSchema,
)


class LessonsService(BaseService[Lessons, LessonCreateSchema, LessonUpdateSchema]):
    model = Lessons

    @classmethod
    async def generate_lesson_day(
        cls,
        session: SessionDependency,
    ) -> None:

        groups = await GroupService.get_groups_by_current_day(session=session)

        created: list[Lessons] = []

        today = date.today()

        for group in groups:
            
            exists_stmt = (
                select(func.count())
                .select_from(cls.model)
                .where(cls.model.group_id == group.id)
                .where(cls.model.lesson_date == today)
                .where(cls.model.deleted_at == None)
            )

            exists_count = (await session.exec(exists_stmt)).scalar_one()
            if exists_count > 0:
                continue

            bonus = False

            if group.payment_type == GroupPaymentTypes.FREE:
                bonus = True
            else:
                total_stmt = (
                    select(func.count())
                    .select_from(cls.model)
                    .where(cls.model.group_id == group.id)
                    .where(cls.model.deleted_at == None)
                )

                total_lessons = (await session.exec(total_stmt)).scalar_one()

                bonus = total_lessons >= 12

            lesson_obj = cls.model(
                group_id=group.id,
                teacher_id=group.teacher_id,
                author_id=group.author_id,
                curriculum_id=None,
                lesson_date=today,
                bonus=bonus,
            )

            session.add(lesson_obj)
            created.append(lesson_obj)

        await session.commit()

        for lesson in created:
            await session.refresh(lesson)

        print(f"Generated {len(created)} lessons for today.")

    @classmethod
    async def get_unmade_lessons(
        cls,
        session: SessionDependency,
        commons: CommonParametersDependency,
    ) -> list[Lessons] | None:

        statement = custom_select(cls.model, commons, cls.model.made == False).order_by(
            cls.model.lesson_date
        )

        results = await session.exec(statement)
        return results.all()

    @classmethod
    async def get_today_lesson(
        cls,
        group_id: str,
        session: SessionDependency,
    ):
        today = date.today()

        statement = (
            select(cls.model)
            .where(cls.model.group_id == group_id)
            .where(cls.model.lesson_date == today)
            .where(cls.model.deleted_at == None)
            .where(cls.model.made == False)
        )

        results = await session.exec(statement)
        return results.first()

    @classmethod
    async def get_lessons_by_group(
        cls,
        group_id: str,
        session: SessionDependency,
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> list[Lessons] | None:

        statement = (
            select(cls.model)
            .options(selectinload(cls.model.lesson_students))
            .where(cls.model.group_id == group_id)
            .where(cls.model.deleted_at == None)
            .order_by(cls.model.lesson_date)
        )

        if start_date is not None:
            statement = statement.where(cls.model.lesson_date >= start_date)

        if end_date is not None:
            statement = statement.where(cls.model.lesson_date <= end_date)

        if start_date is None and end_date is None:
            statement = statement.order_by(desc(cls.model.lesson_date)).limit(12)
        
        results = await session.exec(statement)
        return results.all()


class LessonStudentService(
    BaseService[LessonStudents, LessonStudentsCreateSchema, LessonStudentsUpdateSchema]
):
    model = LessonStudents

    @classmethod
    async def late_lesson_student(
        cls, lesson_student_id: str, session: SessionDependency
    ) -> LessonStudents:

        lesson_student = await cls.get_by_id(lesson_student_id, session)

        if not lesson_student:
            raise ResourceNotFound("Lesson Student")
        lesson_student.here = AttendanceType.LATE

        await session.commit()

        return lesson_student

    @classmethod
    async def get_lesson_students(
        cls,
        lesson_id: str,
        session: SessionDependency,
        commons: CommonParametersDependency,
    ) -> list[LessonStudents] | None:

        statement = custom_select(
            cls.model, commons, cls.model.lesson_id == lesson_id
        ).options(selectinload(cls.model.student))

        results = await session.exec(statement)
        return results.all()

    @classmethod
    async def get_student_attendances(
        cls,
        student_id: str,
        session: SessionDependency,
        commons: CommonParametersDependency,
    ) -> list[LessonStudents] | None:

        statement = custom_select(
            cls.model, commons, cls.model.student_id == student_id
        )

        results = await session.exec(statement)
        return results.all()

    @classmethod
    async def create_lesson_students_for_lesson(
        cls, session: SessionDependency
    ) -> None:

        lessons = await LessonsService.get_unmade_lessons(session, None)
        for lesson in lessons:

            studentgroups = await StudentGroupService.get_group_students(
                lesson.group_id, session, None
            )

            for studentgroup in studentgroups:
                attendance_status = random.choices(
                    [AttendanceType.HERE, AttendanceType.ABSENT, AttendanceType.LATE],
                    weights=[0.7, 0.2, 0.1],
                    k=1,
                )[0]

                amount = Decimal(studentgroup.group.amount / 12)
                amount = amount.quantize(Decimal("0.01"))

                lesson_student_obj = cls.model(
                    lesson_id=lesson.id,
                    student_id=studentgroup.student_id,
                    here=attendance_status,
                    amount=amount,
                    paid=True,
                    gived_teacher=False,
                )

                session.add(lesson_student_obj)

            lesson.made = True
        await session.commit()


    @classmethod
    async def pay_for_unpaid_lessons(cls, session: SessionDependency) -> None:

        lesson_students = (await session.exec(
            select(cls.model)
            .where(cls.model.paid == False)
            .where(cls.model.deleted_at == None)
            .where(cls.model.amount > 0)
        )).all()

        student_ids = {ls.student_id for ls in lesson_students}

        students = (await session.exec(
            select(Student)
            .where(Student.id.in_(student_ids))
        )).all()

        student_map = {s.id: s for s in students}

        for lesson_student in lesson_students:
            student = student_map.get(lesson_student.student_id)
            if not student:
                continue

            if student.balance >= lesson_student.amount:
                student.balance -= lesson_student.amount
                lesson_student.paid = True
                session.add(student)
                session.add(lesson_student)

        await session.commit()

        print("Paid for unpaid lessons.")



class AttendanceService:

    @classmethod
    async def make_attendance(
        cls, attendance_data: AttendanceCreateSchema, session: SessionDependency
    ) -> None:

        lesson = await LessonsService.get_by_id(attendance_data.lesson_id, session)
        if not lesson:
            raise ResourceNotFound("Lesson")

        teacher = await UserService.get_by_id(attendance_data.teacher_id, session)
        if not teacher:
            raise ResourceNotFound("Teacher")

        lesson.teacher_id = teacher.id
        await LessonsService.update(lesson.id, lesson, session)

        group = await GroupService.get_by_id(lesson.group_id, session)
        if not group:
            raise ResourceNotFound("Group")

        for student_attendance in attendance_data.students:
            lesson_student = await session.exec(
                select(LessonStudents)
                .where(LessonStudents.lesson_id == lesson.id)
                .where(LessonStudents.student_id == student_attendance.student_id)
            )
            lesson_student_obj = lesson_student.first()

            if lesson_student_obj:
                lesson_student_obj.here = student_attendance.here
                lesson_student_obj.amount = lesson_student_obj.amount
                await LessonStudentService.update(
                    lesson_student_obj.id, lesson_student_obj, session
                )
            else:

                amount = 0
                if not lesson.bonus:

                    discount = await DiscountStudentGroupService.get_discount_student_and_group(
                        student_id=student_attendance.student_id,
                        group_id=lesson.group_id,
                        session=session,
                    )

                    if discount:
                        amount = Decimal((discount.amount / 12)).quantize(
                            Decimal("0.01")
                        )
                    else:
                        amount = Decimal(group.amount / 12).quantize(Decimal("0.01"))

                new_lesson_student = LessonStudents(
                    lesson_id=lesson.id,
                    student_id=student_attendance.student_id,
                    here=student_attendance.here,
                    amount=amount,
                    paid=True if amount == 0 else False,
                    gived_teacher=True if amount == 0 else False,
                )

                session.add(new_lesson_student)

        lesson.made = True
        await session.commit()

    @classmethod
    async def update_attendance(
        cls, attendance_data: AttendanceUpdateSchema, session: SessionDependency
    ) -> None:

        statement = (
            select(Lessons)
            .options(selectinload(Lessons.lesson_students))
            .options(selectinload(Lessons.teacher))
            .where(Lessons.id == attendance_data.lesson_id)
            .where(Lessons.deleted_at == None)
        )

        lesson = await session.exec(statement)
        lesson = lesson.first()

        if not lesson:
            raise ResourceNotFound("Lesson")

        if lesson.teacher_id != attendance_data.teacher_id:

            changeble = any(
                ls.gived_teacher == True or ls.paid == True
                for ls in lesson.lesson_students
            )
            if changeble:
                raise Exception(
                    "Cannot change teacher after payments have been made to the teacher."
                )

            teacher = await UserService.get_by_id(attendance_data.teacher_id, session)
            if not teacher:
                raise ResourceNotFound("Teacher")
            lesson.teacher_id = teacher.id
            await LessonsService.update(lesson.id, lesson, session)

        for student_attendance in attendance_data.students:

            lesson_student_obj = next(
                (
                    ls
                    for ls in lesson.lesson_students
                    if ls.student_id == student_attendance.student_id
                    and ls.lesson_id == attendance_data.lesson_id
                ),
                None,
            )

            if not lesson_student_obj:
                raise ResourceNotFound("Lesson Student")

            if attendance_data.bonus == True:
                lesson_student_obj.amount = 0
                lesson_student_obj.paid = True
                lesson_student_obj.gived_teacher = True

            lesson_student_obj.here = student_attendance.here
            await LessonStudentService.update(
                lesson_student_obj.id, lesson_student_obj, session
            )

        await session.commit()

    @classmethod
    async def get_attendance_table(
        cls,
        group_id: str,
        start_date: date | None,
        end_date: date | None,
        session: SessionDependency,
    ) -> dict:

        lessons = await LessonsService.get_lessons_by_group(
            group_id=group_id,
            session=session,
            start_date=start_date,
            end_date=end_date
        )

        attendance_table = {
            "days": lessons,  # list[Lesson],
            "students": {},  # dict[str, list[int | None]]
            "teachers": [],  # dict[str, list[int | None]]
            "lesson_count": len(lessons),
        }

        counter = 0
        for lesson in lessons:
            lesson_students = lesson.lesson_students

            if len(lesson_students) == 0:
                # Get active students from the group when no lesson_students exist
                student_groups = await StudentGroupService.get_group_students_active(
                    group_id=lesson.group_id, session=session, commons=None
                )

                for student_group in student_groups:
                    student_name = f"{student_group.student.first_name} {student_group.student.last_name}"

                    if student_name not in attendance_table["students"]:
                        attendance_table["students"][student_name] = []

                    attendance_table["students"][student_name].append(
                        {"here": None, "id": None}
                    )  # null

            attendance_table["teachers"].append(
                {
                    "lesson_id": lesson.id if len(lesson_students) == 0 else None,
                    "id": lesson.teacher.id,
                    "full_name": f"{lesson.teacher.first_name} {lesson.teacher.last_name}",
                }
            )

            for lesson_student in lesson_students:
                student_name = f"{lesson_student.student.first_name} {lesson_student.student.last_name}"
                if student_name not in attendance_table["students"]:
                    attendance_table["students"][student_name] = []

                    # current_date = lesson.lesson_date
                    # lessons_before = [l for l in lessons if l.lesson_date < current_date]
                    # attendance_table["students"][student_name]  = [{"here": None, "id": None}] * len(lessons_before)

                    attendance_table["students"][student_name] = [
                        {"here": None, "id": None}
                    ] * counter

                if lesson_student.here == AttendanceType.HERE:
                    attendance_table["students"][student_name].append(
                        {"here": 1, "id": lesson_student.id}
                    )  # here
                elif lesson_student.here == AttendanceType.ABSENT:
                    attendance_table["students"][student_name].append(
                        {"here": 0, "id": lesson_student.id}
                    )  # absent
                elif lesson_student.here == AttendanceType.LATE:
                    attendance_table["students"][student_name].append(
                        {"here": -1, "id": None}
                    )  # late
                else:
                    attendance_table["students"][student_name].append(
                        {"here": None, "id": None}
                    )  # null

            counter += 1

        # for student_name, attendance_list in attendance_table["students"].items():
        #     print(
        #         f"Student: {student_name}, Attendance: {[entry['here'] for entry in attendance_list]}"
        #     )

        return attendance_table



    @classmethod
    async def get_student_attendance_table(
        cls,
        student_id: str,
        session: SessionDependency,
        start_date: date | None,
        end_date: date | None,
    ) -> dict:

        statement = (
            select(LessonStudents)
            .join(LessonStudents.lesson)
            .options(selectinload(LessonStudents.lesson).selectinload(Lessons.group))
            .where(LessonStudents.student_id == student_id)
            .where(LessonStudents.deleted_at == None)
        )

        # Apply date filters if provided
        if start_date and end_date:
            statement = statement.where(
                and_(
                    Lessons.lesson_date >= start_date,
                    Lessons.lesson_date <= end_date
                )
            )
        elif start_date:
            statement = statement.where(Lessons.lesson_date >= start_date)
        elif end_date:
            statement = statement.where(Lessons.lesson_date <= end_date)
        else:
            statement = statement.order_by(desc(Lessons.lesson_date)).limit(12)

        results = await session.exec(statement)
        lesson_students = results.all()

        if not start_date and not end_date:
            lesson_students = sorted(lesson_students, key=lambda x: x.lesson.lesson_date)

        attendance_table = {
            "days": [],
            "attendance": {},  # dict[str, list[dict | None]]
        }

        # Collect unique lesson dates
        dates_set = {ls.lesson.lesson_date for ls in lesson_students}
        attendance_table["days"] = sorted(list(dates_set))

        # Collect unique group names
        groups_set = {ls.lesson.group.name for ls in lesson_students if ls.lesson.group}
        for group_name in groups_set:
            attendance_table["attendance"][group_name] = [
                {"here": None, "id": None, "paid": None} for _ in attendance_table["days"]
            ]

        for ls in lesson_students:
            if not ls.lesson.group:
                continue
            group_name = ls.lesson.group.name
            lesson_date = ls.lesson.lesson_date

            try:
                date_index = attendance_table["days"].index(lesson_date)
            except ValueError:
                continue

            if ls.here == AttendanceType.HERE:
                attendance_value = {"here": 1, "id": ls.id, "paid": ls.paid}
            elif ls.here == AttendanceType.ABSENT:
                attendance_value = {"here": 0, "id": ls.id, "paid": ls.paid}
            elif ls.here == AttendanceType.LATE:
                attendance_value = {"here": -1, "id": None, "paid": ls.paid}
            else:
                attendance_value = {"here": None, "id": None, "paid": None}

            attendance_table["attendance"][group_name][date_index] = attendance_value

        return attendance_table
