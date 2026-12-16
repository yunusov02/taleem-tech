from datetime import datetime, time
from typing import List
import uuid
from pydantic import BaseModel, ConfigDict

from apps.branch.schemas import BranchOnlyReadSchema
from apps.types import AttendanceType, SalaryTypes, WeekDays
from apps.users.schemas import UserReadOnlySchema


class BranchEmployeeBaseSchema(BaseModel):
    salary_type: SalaryTypes
    base_salary: int = 0
    percentage: int = 0


class BranchEmployeeCreateSchema(BranchEmployeeBaseSchema):
    employee_id: uuid.UUID
    branch_id: uuid.UUID


class BranchEmployeeUpdateSchema(BranchEmployeeBaseSchema):
    pass


class BranchEmployeeReadSchema(BranchEmployeeBaseSchema):
    id: uuid.UUID
    employee: UserReadOnlySchema

    model_config = ConfigDict(from_attributes=True)


class BranchEmployeeDetailSchema(BaseModel):
    id: uuid.UUID
    employee: UserReadOnlySchema
    salary_type: SalaryTypes
    base_salary: int
    percentage: int
    branch: BranchOnlyReadSchema
    # workdays: List["WorkDaysReadSchema"]

    model_config = ConfigDict(from_attributes=True)


class WorkDaysBaseSchema(BaseModel):
    day: WeekDays
    start_time: time
    end_time: time


class WorkDaysCreateSchema(WorkDaysBaseSchema):
    branchemployee_id: uuid.UUID


class WorkDaysUpdateSchema(WorkDaysBaseSchema):
    pass


class WorkDaysReadSchema(WorkDaysBaseSchema):
    id: uuid.UUID

    model_config = ConfigDict(from_attributes=True)


class AttendanceBaseSchema(BaseModel):
    here: AttendanceType

    day: WeekDays
    start_time: time | None = None
    end_time: time | None = None


class AttendanceCreateSchema(AttendanceBaseSchema):
    branchemployee_id: uuid.UUID


class AttendanceUpdateSchema(AttendanceBaseSchema):
    pass


class AttendanceReadSchema(AttendanceBaseSchema):
    id: uuid.UUID
    branchemployee_id: uuid.UUID

    model_config = ConfigDict(from_attributes=True)
