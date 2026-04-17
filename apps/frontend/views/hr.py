from fastapi import APIRouter, Query, Request, status, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse

from apps.dependencies import CommonParametersDependency, SessionDependency
from apps.frontend.utils import require_login, set_flash_message, get_flashed_messages

from apps.hr.service import BranchEmployeesService
from apps.types import UserTypes

from ..config import templates


hr_router = APIRouter()

@hr_router.get("/branchemployees", response_class=HTMLResponse, name="hr:branch-employees")
@require_login
async def get_branch_employees(
    request: Request,
    session: SessionDependency,
    commons: CommonParametersDependency,
    user: dict = None,
    title: str | None = Query(None),
):
    
    if user.get('title') and user.get('title') != UserTypes.MANAGER:
        RedirectResponse(
            url=request.url_for("home"),
            status_code=status.HTTP_303_SEE_OTHER
        )

    branch_employees = await BranchEmployeesService.get_employees_by_branch(
        branch_id=user['branch_id'],
        session = session,
        commons = commons,
        title=title
    )


    return templates.TemplateResponse(
        request=request,
        name="hr/branch_employees.html",
        context = {
            "branch_employees": branch_employees,
            "user": user,
            "messages": get_flashed_messages(request),
            "titles": [(ut.value, ut.value.replace('_', ' ').title()) for ut in UserTypes],
        }
    )
    

@hr_router.post("/branchemployees/create", response_class=HTMLResponse, name="hr:branch-employees-create")
async def create_branch_employee(
    request: Request,
    session: SessionDependency,
    commons: CommonParametersDependency
):
    pass


