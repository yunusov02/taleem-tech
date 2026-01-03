import uuid
from datetime import datetime, time
from typing import List

from sqlmodel import Field, Relationship

from src.apps.branch.models import Branch
from src.apps.users.models import Users
from src.core.types import AttendanceType, SalaryTypes, WeekDays
from src.db.basemodel import SoftDelete


class BranchEmployees(SoftDelete, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)

    employee_id: uuid.UUID = Field(foreign_key="users.id")
    employee: Users = Relationship(sa_relationship_kwargs={"lazy": "selectin"})

    salary_type: str = Field(default=SalaryTypes.FIXED)
    base_salary: int = Field(default=0)
    percentage: int = Field(default=0)

    branch_id: uuid.UUID = Field(foreign_key="branch.id")
    branch: Branch = Relationship(sa_relationship_kwargs={"lazy": "selectin"})

    workdays: List["WorkDays"] = Relationship(back_populates="branchemployee")


class WorkDays(SoftDelete, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    day: str = Field(default=WeekDays.MONDAY, nullable=False)
    start_time: time
    end_time: time

    branchemployee_id: uuid.UUID = Field(foreign_key="branchemployees.id")
    branchemployee: BranchEmployees = Relationship(back_populates="workdays")


class Attendance(SoftDelete, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    here: str = Field(default=AttendanceType.HERE, nullable=False)

    day: str = Field(default=WeekDays.MONDAY, nullable=False)
    start_time: time | None = None
    end_time: time | None = None

    branchemployee_id: uuid.UUID = Field(foreign_key="branchemployees.id")
    branchemployee: BranchEmployees = Relationship(
        sa_relationship_kwargs={"lazy": "selectin"}
    )
