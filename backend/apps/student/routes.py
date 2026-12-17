import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, status
from sqlalchemy.orm import joinedload
from sqlmodel import select

from apps.auth.permissions import Permission
from apps.auth.tenancy import TenantDependency, can, owned
from apps.crud import PageParameters, matches, paginate
from apps.enrollment.models import Enrollment
from apps.instalments.schemas import PlanBrief
from apps.instalments.service import brief
from apps.instalments.state import PlanState, read_plans
from apps.lessons.models import Lesson, LessonAttendance
from apps.lessons.schemas import StudentAttendanceRead
from apps.payments import prepayment
from apps.payments.billing import balance_of
from apps.payments.routes import get_statement
from apps.payments.schemas import (
    CorrectionInput,
    PrepaymentOffer,
    RefundRead,
    Statement,
)
from apps.payments.service import correct
from apps.schemas import Page
from apps.student import service
from apps.student.models import Student
from apps.student.schemas import (
    GuardianInput,
    GuardianRead,
    GuardianUpdate,
    StudentDetail,
    StudentInput,
    StudentRead,
    StudentUpdate,
)
from apps.types import InstalmentState, StudentStatus

router = APIRouter()

READ = can(Permission.STUDENTS_READ)
MANAGE = can(Permission.STUDENTS_MANAGE)
OwnedStudent = Annotated[Student, owned(Student, "student_id")]


@router.get("", response_model=Page[StudentRead], dependencies=[READ])
async def list_students(
    tenant: TenantDependency,
    page: PageParameters,
    branch_id: uuid.UUID | None = None,
    group_id: uuid.UUID | None = None,
    status: StudentStatus | None = None,
    debtors: bool = False,
    instalments: InstalmentState | Literal["none"] | None = None,
):
    """`debtors=true`: only students who owe money, the largest debt first.
    `instalments` then chooses those who pay in parts (in time or late), or the rest."""
    sees_money = tenant.can(Permission.PAYMENTS_READ)
    if debtors:
        tenant.require(Permission.PAYMENTS_READ)

    balance = balance_of(Student.id)
    statement = (
        tenant.select(Student, balance.label("balance"))
        .where(
            *matches(
                page.q,
                Student.first_name + " " + Student.last_name,
                Student.last_name + " " + Student.first_name,
                Student.phone_number,
                Student.code,
            )
        )
        .options(joinedload(Student.branch))
    )
    order = (Student.created_at.desc(), Student.id)
    plans: dict[uuid.UUID, PlanState] = {}
    if branch_id is not None:
        statement = statement.where(Student.branch_id == branch_id)
    if group_id is not None:
        members = select(Enrollment.student_id).where(
            Enrollment.group_id == group_id, Enrollment.deleted_at.is_(None)
        )
        statement = statement.where(Student.id.in_(members))
    if status is not None:
        statement = statement.where(Student.status == status)
    if debtors:
        statement = statement.where(balance < 0)
        order = (balance, Student.id)
        plans = await read_plans(tenant.session)
        if instalments == "none":
            statement = statement.where(Student.id.not_in(plans))
        elif instalments is not None:
            chosen = [key for key, plan in plans.items() if plan.state is instalments]
            statement = statement.where(Student.id.in_(chosen))

    result = await paginate(tenant.session, statement, page, *order)
    items = []
    for student, amount in result["items"]:
        item = StudentRead.model_validate(student)
        item.balance = amount if sees_money else None
        if plan := plans.get(student.id):
            item.instalments = PlanBrief.model_validate(brief(plan))
        items.append(item)
    return {"items": items, "total": result["total"]}


@router.post(
    "",
    response_model=StudentDetail,
    status_code=status.HTTP_201_CREATED,
    dependencies=[MANAGE],
)
async def create_student(data: StudentInput, tenant: TenantDependency):
    student = await service.create_student(tenant, data)
    return await service.get_detail(tenant, student.id)


@router.get("/{student_id}", response_model=StudentDetail, dependencies=[READ])
async def get_student(student: OwnedStudent, tenant: TenantDependency):
    return await service.get_detail(tenant, student.id)


@router.patch("/{student_id}", response_model=StudentDetail, dependencies=[MANAGE])
async def update_student(
    student: OwnedStudent, data: StudentUpdate, tenant: TenantDependency
):
    await service.update_student(tenant, student, data)
    return await service.get_detail(tenant, student.id)


@router.delete(
    "/{student_id}", status_code=status.HTTP_204_NO_CONTENT, dependencies=[MANAGE]
)
async def delete_student(student: OwnedStudent, tenant: TenantDependency) -> None:
    await service.delete_student(tenant, student)


@router.post(
    "/{student_id}/guardians",
    response_model=list[GuardianRead],
    status_code=status.HTTP_201_CREATED,
    dependencies=[MANAGE],
)
async def add_guardian(
    student: OwnedStudent, data: GuardianInput, tenant: TenantDependency
):
    await service.add_guardian(tenant, student, data)
    return await service.get_guardians(tenant, student.id)


@router.patch(
    "/{student_id}/guardians/{guardian_id}",
    response_model=list[GuardianRead],
    dependencies=[MANAGE],
)
async def update_guardian(
    student: OwnedStudent,
    guardian_id: uuid.UUID,
    data: GuardianUpdate,
    tenant: TenantDependency,
):
    await service.update_guardian(tenant, student, guardian_id, data)
    return await service.get_guardians(tenant, student.id)


@router.delete(
    "/{student_id}/guardians/{guardian_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[MANAGE],
)
async def remove_guardian(
    student: OwnedStudent, guardian_id: uuid.UUID, tenant: TenantDependency
) -> None:
    await service.remove_guardian(tenant, student, guardian_id)


@router.get(
    "/{student_id}/attendance",
    response_model=Page[StudentAttendanceRead],
    dependencies=[READ],
)
async def get_attendance(
    student: OwnedStudent,
    tenant: TenantDependency,
    page: PageParameters,
    group_id: uuid.UUID | None = None,
):
    statement = (
        select(LessonAttendance)
        .join(Lesson, Lesson.id == LessonAttendance.lesson_id)
        .where(LessonAttendance.student_id == student.id, *tenant.visible(Lesson))
        .options(joinedload(LessonAttendance.lesson).joinedload(Lesson.group))
    )
    if group_id is not None:
        statement = statement.where(Lesson.group_id == group_id)
    result = await paginate(
        tenant.session, statement, page, Lesson.starts_at.desc(), Lesson.id
    )
    items = [
        {
            "lesson_id": row.lesson_id,
            "group": row.lesson.group,
            "starts_at": row.lesson.starts_at,
            "status": row.status,
            "note": row.note,
            "grade": row.grade,
        }
        for row in result["items"]
    ]
    return {"items": items, "total": result["total"]}


@router.get(
    "/{student_id}/prepayment",
    response_model=list[PrepaymentOffer],
    dependencies=[can(Permission.PAYMENTS_CREATE)],
)
async def get_prepayment(student: OwnedStudent, tenant: TenantDependency):
    """The discounts for paying ahead, with the sum that has to be paid now."""
    return await prepayment.get_offers(tenant, student.id)


@router.get(
    "/{student_id}/refund",
    response_model=RefundRead,
    dependencies=[can(Permission.PAYMENTS_CANCEL)],
)
async def get_refund(student: OwnedStudent, tenant: TenantDependency):
    """How much may be given back."""
    return await prepayment.get_refund(tenant, student.id)


@router.get(
    "/{student_id}/ledger",
    response_model=Statement,
    dependencies=[can(Permission.PAYMENTS_READ)],
)
async def get_ledger(
    student: OwnedStudent, tenant: TenantDependency, page: PageParameters
):
    """Every change of the balance, the newest first."""
    return await get_statement(tenant, student, page)


@router.post(
    "/{student_id}/ledger",
    response_model=Statement,
    status_code=status.HTTP_201_CREATED,
    dependencies=[can(Permission.PRICES_MANAGE)],
)
async def correct_balance(
    student: OwnedStudent,
    data: CorrectionInput,
    tenant: TenantDependency,
    page: PageParameters,
):
    await correct(tenant, student, data)
    return await get_statement(tenant, student, page)
