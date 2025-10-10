from apps.service import BaseService

from .schemas import (
    LessonCreateSchema,
    LessonReadSchema,
    LessonUpdateSchema,

    LessonStudentsCreateSchema,
    LessonStudentsUpdateSchema,
    LessonStudentsReadSchema
)


from .models import LessonStudents, Lessons


class LessonsService(
    BaseService[
        Lessons, 
        LessonCreateSchema, 
        LessonUpdateSchema
    ]
):
    model = Lessons


class AttendanceService(
    BaseService[
        LessonStudents, 
        LessonStudentsCreateSchema, 
        LessonStudentsUpdateSchema
    ]
):
    model = LessonStudents

