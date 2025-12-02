from ast import List
from datetime import date
from decimal import Decimal
import random
from apps.db.commands import custom_select
from apps.dependencies import CommonParametersDependency, SessionDependency
from apps.group.groups.service import GroupService
from apps.group.studentgroup.service import StudentGroupService
from apps.service import BaseService
from apps.types import AttendanceType

from .schemas import (
    LessonCreateSchema,
    LessonReadSchema,
    LessonUpdateSchema,
    LessonStudentsCreateSchema,
    LessonStudentsUpdateSchema,
    LessonStudentsReadSchema,
    LessonDetailSchema,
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
    async def get_lessons_by_group(
        cls,
        group_id: str,
        session: SessionDependency,
        commons: CommonParametersDependency,
    ) -> list[Lessons] | None:
        
        statement = custom_select(cls.model, commons, cls.model.group_id == group_id)

        results = await session.exec(statement)
        return results.all()
    

class LessonStudentService(
    BaseService[LessonStudents, LessonStudentsCreateSchema, LessonStudentsUpdateSchema]
):
    model = LessonStudents

    @classmethod
    async def get_lesson_students(
        cls,
        lesson_id: str,
        session: SessionDependency,
        commons: CommonParametersDependency,
    ) -> list[LessonStudents] | None:

        statement = custom_select(cls.model, commons, cls.model.lesson_id == lesson_id)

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
        
        lessons = await LessonsService.get_all(session, None)
        for lesson in lessons:
            
            lesson = await LessonsService.get_by_id(lesson.id, session)
            
            studentgroups = await StudentGroupService.get_group_students(lesson.group_id, session, None)

            for studentgroup in studentgroups:
                attendance_status = random.choices(
                    [AttendanceType.HERE, AttendanceType.ABSENT, AttendanceType.LATE],
                    weights=[0.7, 0.2, 0.1],
                    k=1
                )[0]

                lesson_student_obj = cls.model(
                    lesson_id=lesson.id,
                    student_id=studentgroup.student_id,
                    here=attendance_status,
                    amount=Decimal(studentgroup.group.amount / 12),
                    paid=True,
                    gived_teacher=False
                )

                session.add(lesson_student_obj)

        await session.commit()



class AttendanceService:
    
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
            commons=None
            # add date filtering later
        )

        attendance_table = {
            "days": lessons, # list[Lesson],
            "skipped_days": [], # list[Lessons],
            "students": {}, # dict[str, list[int | None]]
            "teachers": [] # dict[str, list[int | None]]
        }

        for lesson in lessons:

            lesson_students = await LessonStudentService.get_lesson_students(
                lesson_id=lesson.id,
                session=session,
                commons=None
            )

            if lesson_students == []:
                attendance_table["skipped_days"].append(lesson)
                continue

            attendance_table["teachers"].append({
                "id" : lesson.teacher.id,
                "full_name": f"{lesson.teacher.first_name} {lesson.teacher.last_name}"
            })

            for lesson_student in lesson_students:
                student_name = f"{lesson_student.student.first_name} {lesson_student.student.last_name}"
                
                if student_name not in attendance_table["students"]:
                    attendance_table["students"][student_name] = []
                
                if lesson_student.here == AttendanceType.HERE:
                    attendance_table["students"][student_name].append(1) # here
                elif lesson_student.here == AttendanceType.ABSENT:
                    attendance_table["students"][student_name].append(0) # absent
                elif lesson_student.here == AttendanceType.LATE:
                    attendance_table["students"][student_name].append(0) # late
                else:
                    attendance_table["students"][student_name].append(None) # null


        print("\n\n", attendance_table, "\n\n")

        return attendance_table
    

