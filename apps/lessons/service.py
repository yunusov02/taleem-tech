from ast import List
from apps.db.commands import custom_select
from apps.dependencies import CommonParametersDependency, SessionDependency
from apps.group.groups.service import GroupService
from apps.service import BaseService

from .schemas import (
    LessonCreateSchema,
    LessonReadSchema,
    LessonUpdateSchema,
    LessonStudentsCreateSchema,
    LessonStudentsUpdateSchema,
    LessonStudentsReadSchema,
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
    
    
