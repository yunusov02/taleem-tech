from typing import Annotated, List, Optional

from fastapi import APIRouter, Depends, Form, HTTPException, status

from src.apps.branch.service import BranchService
from src.apps.auth.dependencies import RoleChecker
from src.apps.branch.schemas import BranchReadSchema
from src.apps.course.schemas import CentreCourses, CourseReadSchema
from src.apps.course.service import CourseService
from src.apps.finance.schemas import InvoiceReadSchema
from src.apps.finance.service import InvoiceService
from src.apps.group.groups.schemas import GroupReadSchema
from src.apps.group.groups.service import GroupService
from src.apps.marketing.schemas import LeadReadSchema
from src.apps.marketing.service import LeadService
from src.apps.payments.payment.schemas import PaymentReadSchema
from src.apps.payments.payment.service import PaymentService
from src.apps.student.schemas import StudentReadSchema
from src.apps.student.service import StudentService
from src.apps.users.models import Users
from src.apps.users.schemas import UserReadSchema
from src.apps.users.service import UserService
from src.core.dependencies import CommonParametersDependency, SessionDependency
from src.core.errors import ResourceNotFound
from src.core.types import (
    InvoiceTypes,
    LeadStatus,
    PaymentTypes,
    StudentType,
    UserTypes,
    WeekDays,
)

from .models import Centre
from .schemas import CentreCreateSchema, CentreReadSchema, CentreUpdateSchema
from .service import CentreService
from .utils import verify_centre

router = APIRouter()


# Will be removed in production Mode
@router.get("/", response_model=List[CentreReadSchema])
async def get_all_centres(
    session: SessionDependency, commons: CommonParametersDependency
) -> List[CentreReadSchema]:

    centres = await CentreService.get_all(session, commons)

    return centres


# Will be removed in Production Mode
@router.post("/", response_model=CentreReadSchema, status_code=status.HTTP_201_CREATED)
async def create_centre(
    centre_data: Annotated[CentreCreateSchema, Form()], session: SessionDependency
) -> CentreReadSchema:

    created_centre = await CentreService.create(centre_data, session)

    return created_centre


@router.get("/{centre_id}", response_model=CentreReadSchema)
async def get_centre_by_id(
    centre_id: Annotated[str, Depends(verify_centre)],
    session: SessionDependency,
    # get_current_user: Annotated[Users, Depends(RoleChecker())]
) -> CentreReadSchema | None:

    centre = await CentreService.get_by_id(centre_id, session)

    if not centre:
        raise ResourceNotFound("Centre")

    return centre


@router.put(
    "/{centre_id}",
    response_model=CentreReadSchema,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(RoleChecker([UserTypes.CEO]))],
)
async def update_centre(
    centre_id: Annotated[str, Depends(verify_centre)],
    centre_data: CentreUpdateSchema,
    session: SessionDependency,
) -> CentreReadSchema | None:

    updated_centre = await CentreService.update(centre_id, centre_data, session)

    if not updated_centre:
        raise ResourceNotFound("Centre")

    return updated_centre


@router.delete(
    "/{centre_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(RoleChecker([UserTypes.CEO]))],
)
async def delete_centre(centre_id: str, session: SessionDependency):

    res = await CentreService.delete(centre_id, session)

    if res is None:
        raise ResourceNotFound("Centre")

    # return res # because it returns an empty dict


@router.get(
    "/{centre_id}/branchs", response_model=List[BranchReadSchema], dependencies=[]
)
async def get_centre_branchs(
    centre_id: Annotated[str, Depends(verify_centre)],
    session: SessionDependency,
    commons: CommonParametersDependency,
) -> List[BranchReadSchema]:

    branchs = await BranchService.get_all_branchs_by_centre(centre_id, session, commons)
    if branchs is None:
        raise ResourceNotFound("Centre")

    return branchs


@router.get("/{centre_id}/courses", response_model=List[CentreCourses])
async def get_centre_courses(
    # centre_id: str,
    centre_id: Annotated[str, Depends(verify_centre)],
    session: SessionDependency,
    commons: CommonParametersDependency,
) -> List[CentreCourses]:

    courses = await CourseService.get_courses_by_centre(centre_id, session, commons)

    if courses is None:
        raise ResourceNotFound("Centre")

    return courses


@router.get(
    "/{centre_id}/students",
    response_model=List[StudentReadSchema],
    dependencies=[
        Depends(RoleChecker([UserTypes.ADMIN, UserTypes.MANAGER, UserTypes.CEO]))
    ],
)
async def get_centre_students(
    centre_id: Annotated[str, Depends(verify_centre)],
    session: SessionDependency,
    commons: CommonParametersDependency,
    status: Optional[StudentType] = None,
) -> List[StudentReadSchema]:

    students = await StudentService.get_students_by_centre(
        centre_id, session, commons, status
    )

    if students is None:
        raise ResourceNotFound("Centre")

    return students


@router.get(
    "/{centre_id}/groups",
    response_model=List[GroupReadSchema],
    dependencies=[
        Depends(RoleChecker([UserTypes.ADMIN, UserTypes.MANAGER, UserTypes.CEO]))
    ],
)
async def get_centre_groups(
    centre_id: Annotated[str, Depends(verify_centre)],
    session: SessionDependency,
    commons: CommonParametersDependency,
    week_days: Optional[WeekDays] = None,
) -> List[GroupReadSchema]:

    groups = await GroupService.get_groups_by_centre(
        centre_id, session, commons, week_days
    )

    if groups is None:
        raise ResourceNotFound("Centre")

    return groups


@router.get(
    "/{centre_id}/payments",
    response_model=List[PaymentReadSchema],
    dependencies=[Depends(RoleChecker([UserTypes.CEO, UserTypes.FINANCE]))],
)
async def get_centre_payments(
    centre_id: Annotated[str, Depends(verify_centre)],
    session: SessionDependency,
    commons: CommonParametersDependency,
    payment_type: Optional[PaymentTypes] = None,
) -> List[PaymentReadSchema]:

    payments = await PaymentService.get_payments_by_centre(
        centre_id, session, commons, payment_type
    )

    if payments is None:
        ResourceNotFound("Payment")

    return payments


@router.get(
    "/{centre_id}/invoices",
    response_model=List[InvoiceReadSchema],
    dependencies=[Depends(RoleChecker([UserTypes.CEO, UserTypes.FINANCE]))],
)
async def get_centre_invoices(
    centre_id: Annotated[str, Depends(verify_centre)],
    session: SessionDependency,
    commons: CommonParametersDependency,
    invoice_type: Optional[InvoiceTypes] = None,
) -> List[InvoiceReadSchema]:

    invoices = await InvoiceService.get_centre_invocies(
        centre_id, session, commons, invoice_type
    )

    if invoices is None:
        ResourceNotFound("Invoice")

    return invoices


@router.get(
    "/{centre_id}/leads",
    response_model=List[LeadReadSchema],
    dependencies=[
        Depends(
            RoleChecker(
                [UserTypes.ADMIN, UserTypes.MANAGER, UserTypes.CEO, UserTypes.MARKETING]
            )
        )
    ],
)
async def get_centre_leads(
    centre_id: Annotated[str, Depends(verify_centre)],
    session: SessionDependency,
    commons: CommonParametersDependency,
    lead_status: Optional[LeadStatus] = None,
) -> List[LeadReadSchema]:

    leads = await LeadService.get_centre_leads(centre_id, session, commons, lead_status)

    if leads is None:
        ResourceNotFound("Leads")

    return leads


@router.get(
    "/{centre_id}/users",
    response_model=List[UserReadSchema],
    dependencies=[
        Depends(RoleChecker([UserTypes.CEO, UserTypes.HR, UserTypes.FINANCE]))
    ],
)
async def get_centre_users(
    centre_id: Annotated[str, Depends(verify_centre)],
    session: SessionDependency,
    commons: CommonParametersDependency,
    user_title: Optional[UserTypes] = None,
) -> List[UserReadSchema]:

    users = await UserService.get_users_by_centre(
        centre_id, session, commons, user_title
    )

    if users is None:
        raise ResourceNotFound("Users")

    return users


@router.get("/{centre_id}/ceo", response_model=UserReadSchema)
async def get_centre_ceo(
    centre_id: Annotated[str, Depends(verify_centre)],
    session: SessionDependency,
) -> UserReadSchema | None:

    ceo = await UserService.get_ceo_by_centre(centre_id, session)

    if ceo is None:
        raise ResourceNotFound("Centre")

    return ceo
