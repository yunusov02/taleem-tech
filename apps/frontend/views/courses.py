from fastapi import APIRouter, Depends, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse

from apps.auth.utils import get_current_user_jinja
from apps.course.schemas import CourseCreateSchema
from apps.course.service import CourseService
from apps.dependencies import SessionDependency, CommonParametersDependency
from apps.frontend.forms.core import CourseCreateForm
from apps.frontend.utils import require_login, set_flash_message, get_flashed_messages

from ..config import templates



course_router = APIRouter()


@course_router.get('/courses', response_class=HTMLResponse, name="course:course-list")
@require_login
async def get_courses(
    request: Request,
    session: SessionDependency,
    commons: CommonParametersDependency,
    user: dict = None
):
        
    courses = await CourseService.get_course_by_centre_mixed(user['centre_id'], session)

    form = await CourseCreateForm.create(user['centre_id'], session)

    return templates.TemplateResponse(
        request=request,
        name="core/course_list.html",
        context={
            "user": user,
            "courses": courses,
            "item": "Course",
            "form": form,
            "messages": get_flashed_messages(request)
        }
    )




@course_router.post('/courses/create', response_class=HTMLResponse, name="course:course-create")
async def create_course(
    request: Request,
    session: SessionDependency,
    user: dict = Depends(get_current_user_jinja)
):
    
    if isinstance(user, RedirectResponse):
        return user
    
    form = CourseCreateForm(await request.form())
    courses = await CourseService.get_course_by_centre_mixed(user['centre_id'], session)

    form.parent.choices = [(c.id, c.name) for c in courses]
 
    if form.validate():

        course_data = CourseCreateSchema.model_validate({
            "name": form.name.data,
            "parent_id": form.parent.data,
            "centre_id": user['centre_id']
        })

        new_course = await CourseService.create(course_data, session)

        set_flash_message(request, "New Course created", "info")
    else:
        set_flash_message(request, "We can't validate course data", "error")
    

    return RedirectResponse(
        url=request.url_for("course:course-list"),
        status_code=status.HTTP_303_SEE_OTHER
    )

