from ast import List
from datetime import date
from decimal import Decimal
import random
from sqlmodel import func, select
from sqlalchemy.orm import selectinload
from apps.db.commands import custom_select
from apps.dependencies import CommonParametersDependency, SessionDependency
from apps.group.groups.models import Group
from apps.group.groups.service import GroupService
from apps.group.studentgroup.service import DiscountStudentGroupService, StudentGroupService
from apps.hr.service import BranchEmployeesService
from apps.service import BaseService
from apps.types import AttendanceType, SalaryTypes
from apps.errors import ResourceNotFound
from apps.users.service import UserService

from .schemas import (
    AttendanceCreateSchema,
    AttendanceUpdateSchema,
    LessonCreateSchema,
    LessonUpdateSchema,
    LessonStudentsCreateSchema,
    LessonStudentsUpdateSchema,
)


from .models import LessonStudents, Lessons


class LessonsService(BaseService[Lessons, LessonCreateSchema, LessonUpdateSchema]):
    model = Lessons

    @classmethod
    async def generate_lesson_day(
        cls,
        session: SessionDependency,
    ) -> None:
        """
        Every day at 01:00 generate lessons for groups that have lessons on that day of the week.
        Returns:
            True if lessons were generated, False otherwise.
        """

        groups = await GroupService.get_groups_by_current_day(session=session)
        
        created: list[Lessons] = []

        for group in groups:
            lesson_obj = cls.model(
                group_id=group.id,
                teacher_id=group.teacher_id,
                author_id=group.author_id,
                curriculum_id=None,
                bonus=False,
            )

            session.add(lesson_obj)
            created.append(lesson_obj)

        await session.commit()

        for lesson in created:
            await session.refresh(lesson)

    @classmethod
    async def get_unmade_lessons(
        cls,
        session: SessionDependency,
        commons: CommonParametersDependency,
    ) -> list[Lessons] | None:
        
        statement = custom_select(cls.model, commons, cls.model.made == False).order_by(cls.model.lesson_date)

        results = await session.exec(statement)
        return results.all()
    
    @classmethod
    async def get_today_lesson(
        cls,
        group_id: str,
        session: SessionDependency,
    ):
        today = date.today()

        statement =  (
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
    ) -> list[Lessons] | None:
        
        statement =  (
            select(cls.model)
            .options(selectinload(cls.model.lesson_students))
            .where(cls.model.group_id == group_id)
            .where(cls.model.deleted_at == None)
            .order_by(cls.model.lesson_date)
        )

        results = await session.exec(statement)
        return results.all()
    

class LessonStudentService(
    BaseService[LessonStudents, LessonStudentsCreateSchema, LessonStudentsUpdateSchema]
):
    model = LessonStudents

    @classmethod
    async def late_lesson_student(
        cls,
        lesson_student_id: str,
        session: SessionDependency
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

        statement = (
            custom_select(cls.model, commons, cls.model.lesson_id == lesson_id)
            .options(selectinload(cls.model.student))
        )

        results = await session.exec(statement)
        return results.all()
    

    @classmethod
    async def get_student_attendances(
        cls,
        student_id: str,
        session: SessionDependency,
        commons: CommonParametersDependency
    ) -> list[LessonStudents] | None:
        
        statement = custom_select(cls.model, commons, cls.model.student_id == student_id)

        results = await session.exec(statement)
        return results.all()
    
    
    @classmethod
    async def create_lesson_students_for_lesson(
        cls,
        session: SessionDependency
    ) -> None:
        
        lessons = await LessonsService.get_unmade_lessons(session, None)
        for lesson in lessons:

            studentgroups = await StudentGroupService.get_group_students(lesson.group_id, session, None)

            for studentgroup in studentgroups:
                attendance_status = random.choices(
                    [AttendanceType.HERE, AttendanceType.ABSENT, AttendanceType.LATE],
                    weights=[0.7, 0.2, 0.1],
                    k=1
                )[0]

                amount = Decimal(studentgroup.group.amount / 12)
                amount = amount.quantize(Decimal('0.01'))

                lesson_student_obj = cls.model(
                    lesson_id=lesson.id,
                    student_id=studentgroup.student_id,
                    here=attendance_status,
                    amount=amount,
                    paid=True,
                    gived_teacher=False
                )

                session.add(lesson_student_obj)

            lesson.made = True
        await session.commit()

    
    @classmethod
    async def calculate_salary_by_type(
        cls,
        user_id: str,
        branch_id: str,
        paid: bool,
        session: SessionDependency
    ) -> int:
        
        statement = (
            select(func.coalesce(func.sum(LessonStudents.amount), 0))
            .select_from(LessonStudents)
            .join(Lessons, Lessons.id == LessonStudents.lesson_id)
            .join(Group, Lessons.group_id == Group.id)
            .where(Group.branch_id == branch_id)
            .where(Lessons.teacher_id == user_id)
            .where(Lessons.bonus == False)
            .where(LessonStudents.gived_teacher == False)
            .where(LessonStudents.paid == paid)
        )

        total = await session.exec(statement)
        total = total.one()
        return int(total)

    @classmethod
    async def calculate_available_salary(
        cls,
        user_id: str,
        branch_id: str,
        session: SessionDependency
    ) -> dict[str, int]:
        
        students_paid = await cls.calculate_salary_by_type(user_id, branch_id, True, session)
        students_unpaid = await cls.calculate_salary_by_type(user_id, branch_id, False, session)
        available_salary = 0

        branch_employee = await BranchEmployeesService.get_branch_employee_by_user_and_branch(user_id, branch_id, session)
        
        if branch_employee.salary_type == SalaryTypes.FIXED:
            available_salary = int(branch_employee.base_salary)
        elif branch_employee.salary_type == SalaryTypes.PERCENTAGE and branch_employee.percentage >= 0:
            available_salary = int((students_paid or 0) * (branch_employee.percentage / 100)) + int(branch_employee.base_salary)
        
        return {
            "students_paid": students_paid,
            "students_unpaid": students_unpaid,
            "available_salary": available_salary
        }

class AttendanceService:

    @classmethod
    async def make_attendance(
        cls,
        attendance_data: AttendanceCreateSchema,
        session: SessionDependency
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
                await LessonStudentService.update(lesson_student_obj.id, lesson_student_obj, session)
            else:
                
                amount = 0
                if not lesson.bonus:
            
                    discount = await DiscountStudentGroupService.get_discount_student_and_group(
                        student_id=student_attendance.student_id,
                        group_id=lesson.group_id,
                        session=session
                    )

                    if discount:
                        amount = Decimal((discount.amount / 12)).quantize(Decimal('0.01'))
                    else:
                        amount = Decimal(group.amount / 12).quantize(Decimal('0.01'))

                new_lesson_student = LessonStudents(
                    lesson_id=lesson.id,
                    student_id=student_attendance.student_id,
                    here=student_attendance.here,
                    amount=amount,
                    paid=False,
                    gived_teacher=False
                )

                session.add(new_lesson_student)
        
        lesson.made = True
        await session.commit()


    @classmethod
    async def update_attendance(
        cls,
        attendance_data: AttendanceUpdateSchema,
        session: SessionDependency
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

            changeble = any(ls.gived_teacher == True or ls.paid == True for ls in lesson.lesson_students)
            if changeble:
                raise Exception("Cannot change teacher after payments have been made to the teacher.")

            teacher = await UserService.get_by_id(attendance_data.teacher_id, session)
            if not teacher:
                raise ResourceNotFound("Teacher")
            lesson.teacher_id = teacher.id
            await LessonsService.update(lesson.id, lesson, session)


        for student_attendance in attendance_data.students:

            lesson_student_obj = next(
                (ls for ls in lesson.lesson_students 
                if ls.student_id == student_attendance.student_id \
                and ls.lesson_id == attendance_data.lesson_id),
                None
            )

            if not lesson_student_obj:
                raise ResourceNotFound("Lesson Student")            
            
            if attendance_data.bonus == True:
                lesson_student_obj.amount = 0
                lesson_student_obj.paid = True
                lesson_student_obj.gived_teacher = True
            
            lesson_student_obj.here = student_attendance.here
            await LessonStudentService.update(lesson_student_obj.id, lesson_student_obj, session)

        await session.commit()


    @classmethod
    async def get_attendance_table(
        cls,
        group_id: str,
        start_date: date | None,
        end_date: date | None,
        session: SessionDependency
    ) -> dict:
        
        lessons = await LessonsService.get_lessons_by_group(
            group_id=group_id,
            session=session,
            # add date filtering later
        )

        attendance_table = {
            "days": lessons, # list[Lesson],
            "students": {}, # dict[str, list[int | None]]
            "teachers": [], # dict[str, list[int | None]]
            "lesson_count": len(lessons)
        }
        
        counter = 0
        for lesson in lessons:
            lesson_students = lesson.lesson_students

            if len(lesson_students) == 0:
                # Get active students from the group when no lesson_students exist
                student_groups = await StudentGroupService.get_group_students_active(
                    group_id=lesson.group_id,
                    session=session,
                    commons=None
                )
                
                for student_group in student_groups:
                    student_name = f"{student_group.student.first_name} {student_group.student.last_name}"
                    
                    if student_name not in attendance_table["students"]:
                        attendance_table["students"][student_name] = []
                    
                    attendance_table["students"][student_name].append({"here": None, "id": None}) # null

            attendance_table["teachers"].append({
                "lesson_id": lesson.id if len(lesson_students) == 0 else None,
                "id" : lesson.teacher.id,
                "full_name": f"{lesson.teacher.first_name} {lesson.teacher.last_name}"
            })

            for lesson_student in lesson_students:
                student_name = f"{lesson_student.student.first_name} {lesson_student.student.last_name}"
                if student_name not in attendance_table["students"]:
                    attendance_table["students"][student_name] = []

                    # current_date = lesson.lesson_date
                    # lessons_before = [l for l in lessons if l.lesson_date < current_date]
                    # attendance_table["students"][student_name]  = [{"here": None, "id": None}] * len(lessons_before)
 
                    attendance_table["students"][student_name]  = [{"here": None, "id": None}] * counter

                if lesson_student.here == AttendanceType.HERE:
                    attendance_table["students"][student_name].append({"here": 1, "id": lesson_student.id}) # here
                elif lesson_student.here == AttendanceType.ABSENT:
                    attendance_table["students"][student_name].append({"here": 0, "id": lesson_student.id}) # absent
                elif lesson_student.here == AttendanceType.LATE:
                    attendance_table["students"][student_name].append({"here": -1, "id": None}) # late
                else:
                    attendance_table["students"][student_name].append({"here": None, "id": None}) # null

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
            .options(selectinload(LessonStudents.lesson).selectinload(Lessons.group))
            .where(LessonStudents.student_id == student_id)
            .where(LessonStudents.deleted_at == None)
        )

        # Apply date filters if provided
        if start_date:
            statement = statement.where(LessonStudents.lesson.lesson_date >= start_date)
        if end_date:
            statement = statement.where(LessonStudents.lesson.lesson_date <= end_date)

        results = await session.exec(statement)
        lesson_students = results.all()
    
        attendance_table = {
            "days": [], 
            "attendance": {} # dict[str, list[dict | None]]
        }

        dates_set = set()
        for ls in lesson_students:
            dates_set.add(ls.lesson.lesson_date)
        
        attendance_table["days"] = sorted(list(dates_set))

        groups_set = set()
        for ls in lesson_students:
            groups_set.add(ls.lesson.group.name)
        
        for group_name in groups_set:
            attendance_table["attendance"][group_name] = [{"here": None, "id": None} for _ in attendance_table["days"]]

        for ls in lesson_students:
            group_name = ls.lesson.group.name
            lesson_date = ls.lesson.lesson_date
            
            try:
                date_index = attendance_table["days"].index(lesson_date)
            except ValueError:
                continue  # Skip if date not found (shouldn't happen)
            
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
