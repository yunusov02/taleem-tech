from fastapi import APIRouter, HTTPException, status

from src.apps.group.groups.schemas import GroupReadSchema
from src.apps.group.studentgroup.service import StudentGroupService
from src.apps.lessons.models import LessonStudents
from src.apps.lessons.schemas import LessonStudentsReadSchema
from src.apps.lessons.service import LessonStudentService
from src.apps.payments.payment.schemas import PaymentReadSchema
from src.apps.payments.payment.service import PaymentService
from src.core.dependencies import CommonParametersDependency, SessionDependency
from src.core.errors import ResourceNotFound

from .schemas import *
from .service import StudentInfoService, StudentService

studentrouter = APIRouter()


@studentrouter.post(
    "/", response_model=StudentReadSchema, status_code=status.HTTP_201_CREATED
)
async def create_student(
    student_data: StudentCreateSchema, session: SessionDependency
) -> StudentReadSchema | None:

    new_student = await StudentService.create(student_data, session)
    return new_student


@studentrouter.put("/{student_id}", response_model=StudentReadSchema)
async def update_student(
    student_id: str, student_data: StudentUpdateSchema, session: SessionDependency
) -> StudentReadSchema | None:

    student_to_update = await StudentService.update(student_id, student_data, session)

    if student_to_update is None:
        raise ResourceNotFound("Student")

    return student_to_update


@studentrouter.delete("/{student_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_student(student_id, session: SessionDependency) -> None:

    student_to_delete = await StudentService.delete(student_id, session)

    if student_to_delete is None:
        raise ResourceNotFound("Student")


@studentrouter.get("/{student_id}", response_model=StudentDetailSchema)
async def get_student_by_id(
    student_id: str, session: SessionDependency
) -> StudentDetailSchema | None:

    student = await StudentService.get_by_id(student_id, session)

    if student is None:
        raise ResourceNotFound("Student")

    response = StudentDetailSchema(
        **StudentReadSchema.model_dump(student),
        branch=student.branch,
        info=StudentInfoReadSchema.model_dump(student.info)
    )

    return response


@studentrouter.get("/{student_id}/payments", response_model=list[PaymentReadSchema])
async def get_student_payments(
    student_id: str, session: SessionDependency, commons: CommonParametersDependency
):

    payments = await PaymentService.get_payments_by_student(
        student_id, session, commons
    )

    return payments


@studentrouter.get("{student_id}/groups", response_model=list[GroupReadSchema])
async def get_student_groups(
    student_id: str, session: SessionDependency, commons: CommonParametersDependency
) -> list[GroupReadSchema] | None:

    studentgroups = await StudentGroupService.get_student_groups(
        student_id, session, commons
    )

    if studentgroups is None:
        raise ResourceNotFound("StudentGroups")

    return [GroupReadSchema.model_dump(st.group) for st in studentgroups]


@studentrouter.get(
    "{student_id}/attendances", response_model=list[LessonStudentsReadSchema]
)
async def get_student_attendances(
    student_id: str, session: SessionDependency, commons: CommonParametersDependency
) -> list[LessonStudentsReadSchema] | None:

    attendances = await LessonStudentService.get_student_attendances(
        student_id, session, commons
    )

    return attendances


@studentrouter.post(
    "/info/", response_model=StudentInfoReadSchema, status_code=status.HTTP_201_CREATED
)
async def create_student_info(
    student_info_data: StudentInfoCreateSchema, session: SessionDependency
) -> StudentInfoReadSchema | None:

    return await StudentInfoService.create(student_info_data, session)


@studentrouter.put("/info/{student_info_id}", response_model=StudentInfoReadSchema)
async def update_student_info(
    student_info_id: str,
    student_info_data: StudentInfoUpdateSchema,
    session: SessionDependency,
) -> StudentInfoReadSchema | None:

    updated = await StudentInfoService.update(
        student_info_id, student_info_data, session
    )

    if not updated:
        raise ResourceNotFound("Student")

    return updated
