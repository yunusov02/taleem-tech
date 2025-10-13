from datetime import datetime
import uuid
from pydantic import BaseModel

from apps.types import AttendanceType, SalaryTypes, WeekDays


class BranchEmployeeBaseSchema(BaseModel):
    salary_type: SalaryTypes
    base_salary: int = 0
    percentage: int = 0


class BranchEmployeeCreateSchema(BranchEmployeeBaseSchema):
    employee_id: uuid.UUID


class BranchEmployeeUpdateSchema(BranchEmployeeBaseSchema):
    pass


class BranchEmployeeReadSchema(BranchEmployeeBaseSchema):
    id: uuid.UUID
    employee_id: uuid.UUID
    branch_id: uuid.UUID



class WorkDaysBaseSchema(BaseModel):
    day: WeekDays
    start_time: datetime
    end_time: datetime


class WorkDaysCreateSchema(WorkDaysBaseSchema):
    branchemployee_id: uuid.UUID


class WorkDaysUpdateSchema(WorkDaysBaseSchema):
    pass


class WorkDaysReadSchema(WorkDaysBaseSchema):
    id: uuid.UUID


class AttendanceBaseSchema(BaseModel):
    here: AttendanceType

    day: WeekDays
    start_time: datetime
    end_time: datetime



class AttendanceCreateSchema(BaseModel):
    pass

class AttendanceUpdateSchema(BaseModel):
    pass


class AttendanceReadSchema(BaseModel):
    id: uuid.UUID
    branchemployee_id: uuid.UUID
