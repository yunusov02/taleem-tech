from apps.service import BaseService

from .models import BranchEmployees, WorkDays, Attendance

from .schemas import (
    BranchEmployeeCreateSchema,
    BranchEmployeeReadSchema,
    BranchEmployeeUpdateSchema,
    WorkDaysCreateSchema,
    WorkDaysUpdateSchema,
    WorkDaysReadSchema,
    AttendanceCreateSchema,
    AttendanceReadSchema,
    AttendanceUpdateSchema,
)


class BranchEmployeesService(
    BaseService[BranchEmployees, BranchEmployeeCreateSchema, BranchEmployeeUpdateSchema]
):
    model = BranchEmployees


class WorkDaysService(
    BaseService[WorkDays, WorkDaysCreateSchema, WorkDaysUpdateSchema]
):
    model = WorkDays


class AttendancService(
    BaseService[Attendance, AttendanceCreateSchema, AttendanceUpdateSchema]
):
    model = Attendance
