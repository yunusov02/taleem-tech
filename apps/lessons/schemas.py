import uuid
from pydantic import BaseModel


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


class LessonStudentBaseSchema(BaseModel):
    lesson_id: uuid.UUID
    student_id: uuid.UUID
    here: str
    amount: str
    paid: bool


class LessonStudentsCreateSchema(LessonStudentBaseSchema):
    pass


class LessonStudentsUpdateSchema(LessonStudentBaseSchema):
    pass


class LessonStudentsReadSchema(LessonStudentBaseSchema):
    id: uuid.UUID
