import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import joinedload

from apps import clock
from apps.analytics import risk
from apps.analytics.compare import get_comparison
from apps.analytics.forecast import get_forecast
from apps.analytics.lists import Period, make_list
from apps.analytics.marketing import get_marketing
from apps.analytics.models import StudentContact
from apps.analytics.month_report import draw_month
from apps.analytics.schemas import (
    CentresCompared,
    ContactInput,
    ContactRead,
    Forecast,
    Marketing,
    Risks,
    StudentAnalysis,
)
from apps.analytics.students import get_students
from apps.analytics.table import XLSX
from apps.auth.models import Membership
from apps.auth.permissions import Permission
from apps.auth.tenancy import EVERYBODY, TenantDependency, can, owned
from apps.documents.paper import FILE, answer
from apps.documents.words import Language
from apps.errors import ApiError, ErrorCode
from apps.student.models import Student
from apps.types import ListKind

analytics = APIRouter()
reports = APIRouter()

FINANCE = can(Permission.FINANCE_READ)
STUDENTS = can(Permission.STUDENTS_READ)
OwnedStudent = Annotated[Student, owned(Student, "student_id")]
Branch = uuid.UUID | None


def get_period(day_from: date | None = None, day_to: date | None = None) -> Period:
    """Without days: this month."""
    last = day_to or clock.today()
    first = day_from or clock.month_of(last)
    if not 0 <= (last - first).days <= 5 * 366:
        raise ApiError(ErrorCode.WRONG_PERIOD)
    return Period(first, last)


PeriodDependency = Annotated[Period, Depends(get_period)]


@analytics.get("/marketing", response_model=Marketing, dependencies=[FINANCE])
async def marketing(
    tenant: TenantDependency, period: PeriodDependency, branch_id: Branch = None
):
    """What advertising has cost and what it has brought."""
    return await get_marketing(tenant, period.first, period.last, branch_id)


@analytics.get("/students", response_model=StudentAnalysis, dependencies=[FINANCE])
async def students(tenant: TenantDependency, branch_id: Branch = None):
    """Who came, who left, how long they stay and what one of them brings."""
    return await get_students(tenant, branch_id)


@analytics.get("/forecast", response_model=Forecast, dependencies=[FINANCE])
async def forecast(tenant: TenantDependency, branch_id: Branch = None):
    return await get_forecast(tenant, branch_id)


@analytics.get("/comparison", response_model=CentresCompared, dependencies=[FINANCE])
async def comparison(tenant: TenantDependency):
    """Next to other centres. Only for those who let their own numbers be counted."""
    return await get_comparison(tenant)


@analytics.get("/risks", response_model=Risks, dependencies=[STUDENTS])
async def risks(
    tenant: TenantDependency, branch_id: Branch = None, with_quiet: bool = False
):
    """Who may leave soon, and why. Without those somebody has just spoken with."""
    return await risk.get_risks(tenant, branch_id, with_quiet=with_quiet)


@analytics.get(
    "/risks/{student_id}/contacts",
    response_model=list[ContactRead],
    dependencies=[STUDENTS],
)
async def list_contacts(student: OwnedStudent, tenant: TenantDependency):
    statement = (
        tenant.select(StudentContact)
        .where(StudentContact.student_id == student.id)
        .options(joinedload(StudentContact.created_by).joinedload(Membership.user))
        .order_by(StudentContact.created_at.desc())
        .limit(50)
    )
    return (await tenant.session.exec(statement)).all()


@analytics.post(
    "/risks/{student_id}/contacts",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[STUDENTS],
)
async def add_contact(
    student: OwnedStudent, data: ContactInput, tenant: TenantDependency
) -> None:
    """The student is not shown among those to call for some days."""
    until = clock.today() + data.quiet_days * clock.DAY
    await risk.add_contact(tenant, student, data.note, until)


# --- files ----------------------------------------------------------------


@reports.get(
    "/list",
    response_class=Response,
    responses={200: {"content": {XLSX: {}}}},
    dependencies=[EVERYBODY],
)
async def get_list(
    kind: ListKind,
    tenant: TenantDependency,
    period: PeriodDependency,
    branch_id: Branch = None,
    language: Language = "uz",
) -> Response:
    """An Excel file. Every list asks for a permission of its own: lists.py."""
    content = await make_list(tenant, kind, period, branch_id, language)
    name = f"{kind.value}-{period.first}-{period.last}.xlsx"
    return Response(
        content,
        media_type=XLSX,
        headers={
            "Content-Disposition": f'attachment; filename="{name}"',
            "Cache-Control": "private, no-store",
        },
    )


@reports.get("/month", dependencies=[FINANCE], **FILE)
async def get_month(
    tenant: TenantDependency,
    month: date | None = None,
    branch_id: Branch = None,
    language: Language = "uz",
):
    first = clock.month_of(month or clock.today())
    paper = await draw_month(tenant, first, branch_id, language)
    return answer(paper, f"hisobot-{first:%Y-%m}")
