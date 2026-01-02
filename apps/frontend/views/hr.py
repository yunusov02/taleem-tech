from fastapi import APIRouter, Depends, Query, Request, status, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse
from wtforms import BooleanField

from apps.auth.utils import get_current_user_jinja
from apps.dependencies import CommonParametersDependency, SessionDependency
from apps.frontend.forms.users import BranchEmployeeForm
from apps.frontend.utils import require_login, set_flash_message, get_flashed_messages

from apps.hr.schemas import BranchEmployeeCreateSchema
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
    
    # Check if user has a branch assigned
    if not user.get('branch_id'):
        set_flash_message(request, "You are not assigned to any branch", "error")
        return RedirectResponse(
            url=request.url_for("home"),
            status_code=status.HTTP_303_SEE_OTHER
        )

    branch_employees = await BranchEmployeesService.get_employees_by_branch(
        branch_id=user['branch_id'],
        session = session,
        commons = commons,
        title=title
    )

    form = await BranchEmployeeForm.create(
        branch_id=user['branch_id'],
        centre_id=user['centre_id'],
        session=session,
    )


    return templates.TemplateResponse(
        request=request,
        name="hr/branch_employees.html",
        context = {
            "branch_employees": branch_employees,
            "user": user,
            "messages": get_flashed_messages(request),
            "titles": [(ut.value, ut.value.replace('_', ' ').title()) for ut in UserTypes],
            "form": form,
            "item": "Branch Employee",
            "commons": commons
        }
    )
    

@hr_router.post("/branchemployees/create", response_class=HTMLResponse, name="hr:branch-employees-create")
async def create_branch_employee(
    request: Request,
    session: SessionDependency,
    user: dict = Depends(get_current_user_jinja)
):
    
    # Check if user has a branch assigned
    if not user.get('branch_id'):
        set_flash_message(request, "You are not assigned to any branch", "error")
        return RedirectResponse(
            url=request.url_for("home"),
            status_code=status.HTTP_303_SEE_OTHER
        )
    
    form = await BranchEmployeeForm.create(
        branch_id=user['branch_id'], 
        centre_id=user['centre_id'], 
        session=session, 
        formdata=await request.form()
    )

    if form.validate():
        try:
            for field_name, field in form._fields.items():
                # Skip non-checkbox fields (like csrf_token)
                if not isinstance(field, BooleanField):
                    continue
                
                # If checkbox is checked, create branch employee
                if field.data:
                    await BranchEmployeesService.create(
                        BranchEmployeeCreateSchema(
                            branch_id=user['branch_id'], 
                            employee_id=str(field_name)
                        ), 
                        session=session
                    )
                    
            set_flash_message(request, "Branch employees added successfully", "success")
            
        except Exception as e:
            print(f"Error creating branch employees: {e}")
            set_flash_message(request, f"Failed to add branch employees: {str(e)}", "error")
            return RedirectResponse(
                url=request.url_for("hr:branch-employees"),
                status_code=status.HTTP_303_SEE_OTHER
            )

    else:
        set_flash_message(request, "Form validation failed", "error")

    return RedirectResponse(
        url=request.url_for("hr:branch-employees"),
        status_code=status.HTTP_303_SEE_OTHER
    )



@hr_router.get("/branchemployees/delete/{bre_id}", response_class=HTMLResponse, name="hr:branch-employees-delete")
async def delete_branch_employee(
    request: Request,
    session: SessionDependency,
    bre_id: str,
    user: dict = Depends(get_current_user_jinja)
):
    
    try:
        await BranchEmployeesService.delete(bre_id, session=session)
        set_flash_message(request, "Branch employee deleted successfully", "success")
        
    except Exception as e:
        set_flash_message(request, f"{str(e)}", "error")
        
    return RedirectResponse(
        url=request.url_for("hr:branch-employees"),
        status_code=status.HTTP_303_SEE_OTHER
    )


