from fastapi import APIRouter, status

from apps.auth.dependencies import CASHIERS, OFFICE, OFFICE_AND_TEACHERS
from apps.auth.tenancy import OwnedStudent, OwnedStudentInfo, TenantDependency
from apps.branch.models import Branch
from apps.dependencies import CommonParametersDependency, SessionDependency
from apps.group.groups.schemas import GroupReadSchema
from apps.group.studentgroup.service import StudentGroupService
from apps.lessons.schemas import LessonStudentsReadSchema
from apps.lessons.service import LessonStudentService
from apps.payments.payment.schemas import PaymentReadSchema
from apps.payments.payment.service import PaymentService

from .models import Student
from .schemas import (
    StudentCreateSchema,
    StudentDetailSchema,
    StudentInfoCreateSchema,
    StudentInfoReadSchema,
    StudentInfoUpdateSchema,
    StudentReadSchema,
    StudentUpdateSchema,
)
from .service import StudentInfoService, StudentService

studentrouter = APIRouter()


@studentrouter.post(
    "/",
    response_model=StudentReadSchema,
    status_code=status.HTTP_201_CREATED,
    dependencies=[OFFICE],
)
async def create_student(
    student_data: StudentCreateSchema,
    session: SessionDependency,
    tenant: TenantDependency,
):
    await tenant.check((Branch, student_data.branch_id))
    return await StudentService.create(student_data, session)


@studentrouter.put(
    "/{student_id}", response_model=StudentReadSchema, dependencies=[OFFICE]
)
async def update_student(
    student: OwnedStudent,
    student_data: StudentUpdateSchema,
    session: SessionDependency,
    tenant: TenantDependency,
):
    await tenant.check((Branch, student_data.branch_id))
    return await StudentService.update(student.id, student_data, session)


@studentrouter.delete(
    "/{student_id}", status_code=status.HTTP_204_NO_CONTENT, dependencies=[OFFICE]
)
async def delete_student(student: OwnedStudent, session: SessionDependency) -> None:
    await StudentService.delete(student.id, session)


@studentrouter.get(
    "/{student_id}",
    response_model=StudentDetailSchema,
    dependencies=[OFFICE_AND_TEACHERS],
)
async def get_student_by_id(student: OwnedStudent):
    return student


@studentrouter.get(
    "/{student_id}/payments",
    response_model=list[PaymentReadSchema],
    dependencies=[CASHIERS],
)
async def get_student_payments(
    student: OwnedStudent,
    session: SessionDependency,
    commons: CommonParametersDependency,
):
    return await PaymentService.get_payments_by_student(student.id, session, commons)


@studentrouter.get(
    "/{student_id}/groups",
    response_model=list[GroupReadSchema],
    dependencies=[OFFICE_AND_TEACHERS],
)
async def get_student_groups(
    student: OwnedStudent,
    session: SessionDependency,
    commons: CommonParametersDependency,
):
    studentgroups = await StudentGroupService.get_student_groups(
        student.id, session, commons
    )
    return [studentgroup.group for studentgroup in studentgroups]


@studentrouter.get(
    "/{student_id}/attendances",
    response_model=list[LessonStudentsReadSchema],
    dependencies=[OFFICE_AND_TEACHERS],
)
async def get_student_attendances(
    student: OwnedStudent,
    session: SessionDependency,
    commons: CommonParametersDependency,
):
    return await LessonStudentService.get_student_attendances(
        student.id, session, commons
    )


@studentrouter.post(
    "/info/",
    response_model=StudentInfoReadSchema,
    status_code=status.HTTP_201_CREATED,
    dependencies=[OFFICE],
)
async def create_student_info(
    student_info_data: StudentInfoCreateSchema,
    session: SessionDependency,
    tenant: TenantDependency,
):
    await tenant.check((Student, student_info_data.student_id))
    return await StudentInfoService.create(student_info_data, session)


@studentrouter.put(
    "/info/{student_info_id}",
    response_model=StudentInfoReadSchema,
    dependencies=[OFFICE],
)
async def update_student_info(
    student_info: OwnedStudentInfo,
    student_info_data: StudentInfoUpdateSchema,
    session: SessionDependency,
):
    return await StudentInfoService.update(student_info.id, student_info_data, session)
