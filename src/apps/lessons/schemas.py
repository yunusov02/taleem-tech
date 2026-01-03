import uuid
from datetime import date
from decimal import Decimal
from typing import Optional

from pydantic import BaseModel, ConfigDict

from src.apps.group.groups.schemas import GroupReadSchema
from src.apps.student.schemas import StudentReadSchema
from src.apps.users.schemas import UserReadOnlySchema
from src.core.types import AttendanceType


class LessonBaseSchema(BaseModel):
    group_id: uuid.UUID
    teacher_id: uuid.UUID
    author_id: uuid.UUID
    # gived_teacher: bool = False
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
    here: AttendanceType
    amount: str
    paid: bool


class LessonStudentsCreateSchema(LessonStudentBaseSchema):
    pass


class LessonStudentsUpdateSchema(BaseModel):
    here: AttendanceType
    amount: str
    paid: bool
    gived_teacher: bool


class LessonStudentsReadSchema(LessonStudentBaseSchema):
    id: uuid.UUID


class LessonStudentDetailSchema(BaseModel):

    id: uuid.UUID
    student: StudentReadSchema
    here: AttendanceType
    amount: Decimal
    paid: bool

    model_config = ConfigDict(from_attributes=True)


class LessonDetailSchema(BaseModel):
    id: uuid.UUID
    group: GroupReadSchema
    teacher: UserReadOnlySchema
    author: UserReadOnlySchema
    lesson_date: Optional[date]
    bonus: bool
    lesson_students: list[LessonStudentDetailSchema] = []

    model_config = ConfigDict(from_attributes=True)


class AttendanceStudentSchema(BaseModel):
    student_id: uuid.UUID
    here: AttendanceType


class AttendanceCreateSchema(BaseModel):
    lesson_id: uuid.UUID
    teacher_id: uuid.UUID
    bonus: bool
    students: list[AttendanceStudentSchema]


class AttendanceUpdateSchema(BaseModel):
    lesson_id: uuid.UUID
    teacher_id: uuid.UUID
    bonus: bool
    students: list[AttendanceStudentSchema]
