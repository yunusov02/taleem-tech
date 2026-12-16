from typing import Optional

from fastapi import APIRouter, status

from apps.auth.dependencies import ACCOUNT_READERS, CEO_ONLY, OFFICE, SALES, allow
from apps.auth.tenancy import OwnedCentre, TenantDependency
from apps.branch.schemas import BranchReadSchema
from apps.branch.service import BranchService
from apps.course.schemas import CentreCourses
from apps.course.service import CourseService
from apps.dependencies import CommonParametersDependency, SessionDependency
from apps.errors import ResourceNotFound
from apps.finance.schemas import InvoiceReadSchema
from apps.finance.service import InvoiceService
from apps.group.groups.schemas import GroupReadSchema
from apps.group.groups.service import GroupService
from apps.marketing.schemas import LeadReadSchema
from apps.marketing.service import LeadService
from apps.payments.payment.schemas import PaymentReadSchema
from apps.payments.payment.service import PaymentService
from apps.student.schemas import StudentReadSchema
from apps.student.service import StudentService
from apps.types import (
    InvoiceTypes,
    LeadStatus,
    PaymentTypes,
    StudentType,
    UserTypes,
    WeekDays,
)
from apps.users.schemas import UserReadSchema
from apps.users.service import UserService

from .models import Centre
from .schemas import CentreReadSchema, CentreUpdateSchema
from .service import CentreService

# New centres are created by the platform owner in /admin, not through the API.
router = APIRouter()

CENTRE_FINANCE = allow(UserTypes.CEO, UserTypes.FINANCE)


@router.get("/", response_model=list[CentreReadSchema])
async def get_my_centres(
    session: SessionDependency,
    commons: CommonParametersDependency,
    tenant: TenantDependency,
):
    """The centres the current user works in: always one until stage 1."""
    return await CentreService.get_all(session, commons, tenant.owns(Centre))


@router.get("/{centre_id}", response_model=CentreReadSchema)
async def get_centre_by_id(centre: OwnedCentre):
    return centre


@router.put("/{centre_id}", response_model=CentreReadSchema, dependencies=[CEO_ONLY])
async def update_centre(
    centre: OwnedCentre, centre_data: CentreUpdateSchema, session: SessionDependency
):
    return await CentreService.update(centre.id, centre_data, session)


@router.delete(
    "/{centre_id}", status_code=status.HTTP_204_NO_CONTENT, dependencies=[CEO_ONLY]
)
async def delete_centre(centre: OwnedCentre, session: SessionDependency) -> None:
    await CentreService.delete(centre.id, session)


@router.get("/{centre_id}/branchs", response_model=list[BranchReadSchema])
async def get_centre_branchs(
    centre: OwnedCentre,
    session: SessionDependency,
    commons: CommonParametersDependency,
):
    return await BranchService.get_all_branchs_by_centre(centre.id, session, commons)


@router.get("/{centre_id}/courses", response_model=list[CentreCourses])
async def get_centre_courses(
    centre: OwnedCentre,
    session: SessionDependency,
    commons: CommonParametersDependency,
):
    return await CourseService.get_courses_by_centre(centre.id, session, commons)


@router.get(
    "/{centre_id}/students",
    response_model=list[StudentReadSchema],
    dependencies=[OFFICE],
)
async def get_centre_students(
    centre: OwnedCentre,
    session: SessionDependency,
    commons: CommonParametersDependency,
    status: Optional[StudentType] = None,
):
    return await StudentService.get_students_by_centre(
        centre.id, session, commons, status
    )


@router.get(
    "/{centre_id}/groups", response_model=list[GroupReadSchema], dependencies=[OFFICE]
)
async def get_centre_groups(
    centre: OwnedCentre,
    session: SessionDependency,
    commons: CommonParametersDependency,
    week_days: Optional[WeekDays] = None,
):
    return await GroupService.get_groups_by_centre(
        centre.id, session, commons, week_days
    )


@router.get(
    "/{centre_id}/payments",
    response_model=list[PaymentReadSchema],
    dependencies=[CENTRE_FINANCE],
)
async def get_centre_payments(
    centre: OwnedCentre,
    session: SessionDependency,
    commons: CommonParametersDependency,
    payment_type: Optional[PaymentTypes] = None,
):
    return await PaymentService.get_payments_by_centre(
        centre.id, session, commons, payment_type
    )


@router.get(
    "/{centre_id}/invoices",
    response_model=list[InvoiceReadSchema],
    dependencies=[CENTRE_FINANCE],
)
async def get_centre_invoices(
    centre: OwnedCentre,
    session: SessionDependency,
    commons: CommonParametersDependency,
    invoice_type: Optional[InvoiceTypes] = None,
):
    return await InvoiceService.get_centre_invocies(
        centre.id, session, commons, invoice_type
    )


@router.get(
    "/{centre_id}/leads", response_model=list[LeadReadSchema], dependencies=[SALES]
)
async def get_centre_leads(
    centre: OwnedCentre,
    session: SessionDependency,
    commons: CommonParametersDependency,
    lead_status: Optional[LeadStatus] = None,
):
    return await LeadService.get_centre_leads(centre.id, session, commons, lead_status)


@router.get(
    "/{centre_id}/users",
    response_model=list[UserReadSchema],
    dependencies=[ACCOUNT_READERS],
)
async def get_centre_users(
    centre: OwnedCentre,
    session: SessionDependency,
    commons: CommonParametersDependency,
    user_title: Optional[UserTypes] = None,
):
    return await UserService.get_users_by_centre(
        centre.id, session, commons, user_title
    )


@router.get("/{centre_id}/ceo", response_model=UserReadSchema)
async def get_centre_ceo(centre: OwnedCentre, session: SessionDependency):
    ceo = await UserService.get_ceo_by_centre(centre.id, session)

    if ceo is None:
        raise ResourceNotFound("CEO")

    return ceo
