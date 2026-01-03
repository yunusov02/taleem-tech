import uuid
from datetime import datetime, time
from typing import List

from pydantic import BaseModel, ConfigDict

from src.apps.branch.schemas import BranchOnlyReadSchema
from src.apps.users.schemas import UserReadOnlySchema
from src.core.types import AttendanceType, SalaryTypes, WeekDays


class BranchEmployeeBaseSchema(BaseModel):
    salary_type: SalaryTypes = SalaryTypes.FIXED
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
    start_time: time
    end_time: time


class AttendanceCreateSchema(BaseModel):
    pass


class AttendanceUpdateSchema(BaseModel):
    pass


class AttendanceReadSchema(AttendanceBaseSchema):
    id: uuid.UUID
    branchemployee_id: uuid.UUID
