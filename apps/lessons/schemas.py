from datetime import date
from decimal import Decimal
from typing import Optional
import uuid
from pydantic import BaseModel, ConfigDict

from apps.group.groups.schemas import GroupReadSchema
from apps.student.schemas import StudentReadSchema
from apps.types import AttendanceType
from apps.users.schemas import UserReadOnlySchema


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
    here: str
    amount: str
    paid: bool


class LessonStudentsCreateSchema(LessonStudentBaseSchema):
    pass


class LessonStudentsUpdateSchema(LessonStudentBaseSchema):
    pass


class LessonStudentsReadSchema(LessonStudentBaseSchema):
    id: uuid.UUID


class LessonStudentDetailSchema(BaseModel):

    id: uuid.UUID
    student: StudentReadSchema
    here: str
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
    id: uuid.UUID # student id
    here: AttendanceType


class AttendanceSchema(BaseModel):
    lesson_id: uuid.UUID
    teacher_id: uuid.UUID
    students: list[AttendanceStudentSchema]

