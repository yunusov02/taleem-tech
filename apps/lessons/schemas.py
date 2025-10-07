import uuid
from pydantic import BaseModel, Field


class LessonBaseSchema(BaseModel):
    group_id: uuid.UUID
    teacher_id: uuid.UUID
    author_id: uuid.UUID
    gived_teacher: bool = False
    bonus: bool


class LessonCreateSchema(LessonBaseSchema):
    pass


class LessonUpdateSchema(LessonBaseSchema):
    pass


class LessonReadSchema(LessonBaseSchema):
    id: uuid.UUID


class AttendanceBaseSchema(BaseModel):
    lesson_id: uuid.UUID
    student_id: uuid.UUID
    here: str
    amount: str
    paid: bool


class AttendanceCreateSchema(AttendanceBaseSchema):
    pass


class AttendanceUpdateSchema(AttendanceBaseSchema):
    pass


class AttendanceReadSchema(AttendanceBaseSchema):
    id: uuid.UUID
