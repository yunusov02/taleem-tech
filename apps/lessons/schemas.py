from datetime import date
from decimal import Decimal
import uuid
from pydantic import BaseModel, ConfigDict, Field

from apps.group.groups.schemas import GroupReadSchema
from apps.student.schemas import StudentReadSchema
from apps.types import AttendanceType
from apps.users.schemas import UserReadOnlySchema


class LessonBaseSchema(BaseModel):
    group_id: uuid.UUID
    teacher_id: uuid.UUID
    author_id: uuid.UUID | None = None  # set by the server to the current user
    bonus: bool = False


class LessonCreateSchema(LessonBaseSchema):
    pass


class LessonUpdateSchema(LessonBaseSchema):
    pass


class LessonReadSchema(LessonBaseSchema):
    id: uuid.UUID
    # Nullable in the database.
    group_id: uuid.UUID | None
    teacher_id: uuid.UUID | None
    lesson_date: date | None


class LessonStudentBaseSchema(BaseModel):
    lesson_id: uuid.UUID
    student_id: uuid.UUID
    here: AttendanceType
    amount: Decimal
    paid: bool


class LessonStudentsCreateSchema(LessonStudentBaseSchema):
    pass


class LessonStudentsUpdateSchema(BaseModel):
    here: AttendanceType
    amount: Decimal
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
    teacher: UserReadOnlySchema | None
    author: UserReadOnlySchema | None
    lesson_date: date | None
    bonus: bool
    lesson_students: list[LessonStudentDetailSchema] = []

    model_config = ConfigDict(from_attributes=True)


class LessonAttendanceStudentSchema(BaseModel):
    student_id: uuid.UUID
    here: AttendanceType
    paid: bool

    model_config = ConfigDict(from_attributes=True)


class GroupLessonAttendanceSchema(BaseModel):
    """One lesson of a group with everybody who was marked in it."""

    id: uuid.UUID
    lesson_date: date | None
    teacher_id: uuid.UUID | None
    made: bool
    students: list[LessonAttendanceStudentSchema] = Field(
        validation_alias="lesson_students"
    )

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
