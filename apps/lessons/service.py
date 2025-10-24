from apps.db.commands import custom_select
from apps.dependencies import CommonParametersDependency, SessionDependency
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
    
    
