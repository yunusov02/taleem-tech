import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from src.apps.group.groups.schemas import GroupReadSchema
from src.apps.student.schemas import StudentReadSchema
from src.apps.users.schemas import UserReadOnlySchema
from src.db.basemodel import SoftDelete


class StudentGroupBaseSchema(BaseModel):
    student_id: uuid.UUID
    group_id: uuid.UUID
    active: bool = True
    author_id: uuid.UUID


class StudentGroupCreateSchema(StudentGroupBaseSchema):
    pass


class StudentGroupReadSchema(StudentGroupBaseSchema):
    id: uuid.UUID


class StudentGroupUpdateSchema(StudentGroupBaseSchema):
    pass


class StudentGroupOnlyReadSchema(BaseModel):
    id: uuid.UUID
    group: GroupReadSchema
    active: bool
    created_at: datetime
    discount: "DiscountStudentGroupReadSchema | None" = None

    model_config = ConfigDict(from_attributes=True)


class GroupStudentsOnlyReadSchema(BaseModel):
    id: uuid.UUID
    student: StudentReadSchema
    active: bool
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class DiscountStudentGroupBaseSchema(BaseModel):
    amount: int = 0

    start_time: datetime | None
    end_time: datetime | None


class DiscountStudentGroupCreateSchema(DiscountStudentGroupBaseSchema):
    studentgroup_id: uuid.UUID


class DiscountStudentGroupReadSchema(DiscountStudentGroupBaseSchema):
    id: uuid.UUID
    studentgroup_id: uuid.UUID

    model_config = ConfigDict(from_attributes=True)


class DiscountStudentGroupUpdateSchema(DiscountStudentGroupBaseSchema):
    pass
