from fastapi import APIRouter, Depends, Request, HTTPException, status
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi import Query

from apps.auth.utils import get_current_user_jinja
from apps.group.studentgroup.schemas import StudentGroupOnlyReadSchema
from apps.group.studentgroup.service import StudentGroupService
from apps.payments.payment.schemas import PaymentReadSchema
from apps.payments.payment.service import PaymentService
from apps.student.schemas import StudentCreateSchema, StudentDetailSchema, StudentInfoCreateSchema, StudentInfoReadSchema, StudentReadSchema
from apps.student.service import StudentInfoService, StudentService
from apps.dependencies import SessionDependency, CommonParametersDependency

from ..config import templates
from ..forms.students import StudentCreateForm
from ..utils import require_login, set_flash_message, get_flashed_messages


debtors_router = APIRouter()


@debtors_router.get("/debtors", response_class=HTMLResponse, name="debtor:debtor-list")
@require_login
async def get_all_debtors(
    request: Request,
    session: SessionDependency,
    commons: CommonParametersDependency,
    user: dict = None
):
    
    if user.get('branch_id') is not None:
        debtors = await StudentService.get_debtor_students_by_branch(
            branch_id=user['branch_id'],
            session=session,
            commons=commons
        )
    else:
        debtors = await StudentService.get_debtor_students_by_centre(
            centre_id=user['centre_id'],
            session=session,
            commons=commons
        )

    return templates.TemplateResponse(
        request=request,
        name="debtors/debtor_list.html",
        context= {
            "messages": get_flashed_messages(request),
            "debtors": debtors,
            "user": user,
            "commons": commons
        }
    )
