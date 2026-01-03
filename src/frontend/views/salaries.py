from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from src.core.types import UserTypes
from src.apps.auth.utils import get_current_user_jinja
from src.apps.finance.models import Salary
from src.apps.finance.service import SalaryService
from src.apps.hr.schemas import BranchEmployeeUpdateSchema
from src.apps.hr.service import BranchEmployeesService
from src.apps.lessons.service import LessonStudentService
from src.apps.users.service import UserService
from src.core.dependencies import SessionDependency
from src.frontend.config import get_flashed_messages, templates
from src.frontend.forms.finance import SalaryForm, SalaryTypeChangeForm
from src.frontend.utils import require_login, set_flash_message

salary_router = APIRouter()


@salary_router.get(
    "/user/{user_id}/salaries", response_class=HTMLResponse, name="salary:user-salaries"
)
@require_login(roles=[UserTypes.MANAGER, UserTypes.ADMIN])
async def get_user_salaries(
    request: Request,
    session: SessionDependency,
    user_id: str,
    user: dict = None,
):

    user_detail = await UserService.get_by_id(user_id, session)

    salaries = await SalaryService.get_salaries_by_user(
        user_id=user_detail.id, branch_id=user.get("branch_id"), session=session
    )

    branch = await BranchEmployeesService.get_branch_employee_and_branch(
        employee_id=user_detail.id, branch_id=user.get("branch_id"), session=session
    )

    branch_employee = (
        await BranchEmployeesService.get_branch_employee_by_user_and_branch(
            user_id=user_detail.id, branch_id=user.get("branch_id"), session=session
        )
    )

    salary_calculation = await SalaryService.get_available_salary(
        branch_employee.employee.id, branch_employee.branch.id, session
    )

    salary_information = {
        "salary_type": branch_employee.salary_type,
        "base_salary": branch_employee.base_salary,
        "percentage": branch_employee.percentage,
    } | salary_calculation

    return templates.TemplateResponse(
        request=request,
        name="salary/user_salaries.html",
        context={
            "user": user,
            "user_detail": user_detail,
            "salaries": salaries,
            "salary_information": salary_information,
            "branch_employee_id": branch_employee.id,
            "branch_name": branch.name if branch else "N/A",
            "messages": get_flashed_messages(request),
        },
    )


@salary_router.api_route(
    "/edit/{branch_employee_id}",
    methods=["GET", "POST"],
    response_class=HTMLResponse,
    name="salary:edit-salary",
)
@require_login(roles=[UserTypes.MANAGER])
async def edit_salary_type_view(
    request: Request,
    session: SessionDependency,
    branch_employee_id: str,
    user: dict = Depends(get_current_user_jinja),
):

    branch_employee = await BranchEmployeesService.get_by_id(
        branch_employee_id, session
    )
    if not branch_employee:
        set_flash_message(request, "Branch Employee not found.", "error")
        return RedirectResponse(
            url=request.url_for("salary:user-salaries", user_id=user.get("id")),
            status_code=303,
        )

    user_detail = await UserService.get_by_id(branch_employee.employee_id, session)

    if request.method == "GET":
        form = await SalaryTypeChangeForm.create(obj=branch_employee)
    else:
        form = await SalaryTypeChangeForm.create(formdata=await request.form())

    if request.method == "POST" and form.validate():

        try:
            percentage = form.percentage.data if form.percentage.data else 0

            br_em = await BranchEmployeesService.update(
                branch_employee.id,
                BranchEmployeeUpdateSchema(
                    salary_type=form.salary_type.data,
                    base_salary=form.base_salary.data,
                    percentage=percentage,
                ),
                session,
            )
            set_flash_message(
                request, "Salary information updated successfully", "success"
            )
        except Exception as e:
            set_flash_message(request, f"{e}", "error")

        return RedirectResponse(
            url=request.url_for("salary:user-salaries", user_id=user_detail.id),
            status_code=303,
        )

    return templates.TemplateResponse(
        request=request,
        name="salary/edit_salary_type.html",
        context={
            "user": user,
            "user_detail": user_detail,
            "form": form,
            "branch_employee": branch_employee,
            "messages": get_flashed_messages(request),
        },
    )


@salary_router.api_route(
    "/give_salary/{branch_employee_id}",
    methods=["GET", "POST"],
    response_class=HTMLResponse,
    name="salary:give-salary",
)
@require_login(roles=[UserTypes.MANAGER])
async def give_salary_view(
    request: Request,
    session: SessionDependency,
    branch_employee_id: str,
    user: dict = Depends(get_current_user_jinja),
):

    branch_employee = await BranchEmployeesService.get_by_id(
        branch_employee_id, session
    )
    if not branch_employee:
        set_flash_message(request, "Branch Employee not found.", "error")
        return RedirectResponse(
            url=request.url_for("salary:user-salaries", user_id=user.get("id")),
            status_code=303,
        )

    user_detail = await UserService.get_by_id(branch_employee.employee_id, session)

    salary_calculation = await SalaryService.get_available_salary(
        user_id=branch_employee.employee_id,
        branch_id=branch_employee.branch_id,
        session=session,
    )

    if request.method == "GET":
        form = SalaryForm()
        form.amount.data = salary_calculation["available_salary"]
        form.bonus.data = branch_employee.base_salary
    else:
        form = SalaryForm(formdata=await request.form())

    if request.method == "POST" and form.validate():

        try:
            salary = Salary(
                employee_id=branch_employee.employee_id,
                manager_id=user["id"],
                branch_id=user.get("branch_id"),
                amount=form.amount.data,
                bonus=form.bonus.data,
                appr_emp=True,
                appr_man=True,
            )
            new_salary = await SalaryService.create(salary, session)
            set_flash_message(request, "Salary gived successfully", "success")
        except Exception as e:
            set_flash_message(request, f"{e}", "error")

        return RedirectResponse(
            url=request.url_for("salary:user-salaries", user_id=user_detail.id),
            status_code=303,
        )

    return templates.TemplateResponse(
        request=request,
        name="salary/give_salary.html",
        context={
            "user": user,
            "user_detail": user_detail,
            "form": form,
            "branch_employee": branch_employee,
            "messages": get_flashed_messages(request),
        },
    )


@salary_router.api_route(
    "/update/{salary_id}",
    methods=["GET", "POST"],
    response_class=HTMLResponse,
    name="salary:update-salary",
)
@require_login(roles=[UserTypes.MANAGER])
async def update_salary_view(
    request: Request,
    session: SessionDependency,
    salary_id: str,
    user: dict = Depends(get_current_user_jinja),
):

    salary = await SalaryService.get_by_id(salary_id, session)
    if not salary:
        set_flash_message(request, "Salary not found.", "error")
        return RedirectResponse(
            url=request.url_for("salary:user-salaries", user_id=user.get("id")),
            status_code=303,
        )
    branch_employee = await BranchEmployeesService.get_branch_employee_by_user_and_branch(
        user_id=salary.employee_id,
        branch_id=salary.branch_id,
        session=session,
    )

    if not branch_employee:
        set_flash_message(request, "Branch Employee not found.", "error")
        return RedirectResponse(
            url=request.url_for("salary:user-salaries", user_id=user.get("id")),
            status_code=303,
        )
    
    user_detail = await UserService.get_by_id(branch_employee.employee.id, session)

    if request.method == "GET":
        form = SalaryForm(obj=salary)
    else:
        form = SalaryForm(formdata=await request.form())

    if request.method == "POST" and form.validate():

        try:
            salary = Salary(
                employee_id=branch_employee.employee.id,
                manager_id=user["id"],
                branch_id=user.get("branch_id"),
                amount=form.amount.data,
                bonus=form.bonus.data,
                appr_emp=True,
                appr_man=True,
            )

            updated_salary = await SalaryService.update(salary_id, salary, session)
            set_flash_message(request, "Salary updated successfully", "success")
        except Exception as e:
            set_flash_message(request, f"{e}", "error")

        return RedirectResponse(
            url=request.url_for("salary:user-salaries", user_id=user_detail.id),
            status_code=303,
        )

    return templates.TemplateResponse(
        request=request,
        name="salary/update_salary.html",
        context={
            "user": user,
            "user_detail": user_detail,
            "form": form,
            "branch_employee": branch_employee,
            "messages": get_flashed_messages(request),
            "salary_id": salary_id,
        },
    )
