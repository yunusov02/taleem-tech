from apps.service import BaseService

from .schemas import (
    LessonCreateSchema,
    LessonReadSchema,
    LessonUpdateSchema,
    AttendanceCreateSchema,
    AttendanceReadSchema,
    AttendanceUpdateSchema,
)


from .models import Attendance, Lessons


class LessonsService(BaseService[Lessons, LessonCreateSchema, LessonUpdateSchema]):
    model = Lessons


class AttendanceService(
    BaseService[Attendance, AttendanceCreateSchema, AttendanceUpdateSchema]
):
    model = Attendance
