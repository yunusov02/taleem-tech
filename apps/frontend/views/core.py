from fastapi import APIRouter, Depends, Request, HTTPException, status
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi import Query

from apps.auth.utils import get_current_user_jinja
from apps.branch.schemas import BranchCreateSchema
from apps.branch.service import BranchService
from apps.course.schemas import CourseCreateSchema
from apps.course.service import CourseService
from apps.dependencies import SessionDependency, CommonParametersDependency
from apps.errors import ResourceNotFound
from apps.frontend.forms.core import BranchCreateForm, CourseCreateForm, RoomCreateForm
from apps.frontend.utils import require_login, set_flash_message, get_flashed_messages
from apps.room.schemas import RoomCreateSchema
from apps.room.service import RoomService
from apps.types import UserTypes
from apps.users.service import UserService

from ..config import templates


core = APIRouter()

@core.get("/branchs", response_class=HTMLResponse, name="branch:branch-list")
@require_login
async def get_branchs(
    request: Request,
    session: SessionDependency,
    commons: CommonParametersDependency,
    user: dict = None
):

    branchs = await BranchService.get_all_branchs_by_centre(
        centre_id=user['centre_id'],
        session=session,
        commons=commons
    )

    form = await BranchCreateForm.create(user["centre_id"], session)


    return templates.TemplateResponse(
        request=request,
        name="core/branch_list.html",
        context={
            "branchs": branchs,
            "user": user,
            "form": form,
            "item": "Branch",
            "messages": get_flashed_messages(request)
        }
    )


@core.post("/branchs/create", response_class=HTMLResponse, name="branch:branch-create")
async def create_branch(
    request: Request,
    session: SessionDependency,
    user: dict = Depends(get_current_user_jinja)
):
    if isinstance(user, RedirectResponse):
        return user
    
    if user.get("title") != "ceo":
        set_flash_message(request, "You can't create a branch", "error")
        return RedirectResponse(
            url=request.url_for("branch:branch-list"),
            status_code=status.HTTP_303_SEE_OTHER
        )
    
    form = BranchCreateForm(await request.form())
    managers = await UserService.get_users_by_centre(
        user["centre_id"], session, None, title=UserTypes.MANAGER
    )
    form.manager.choices = [(m.id, f"{m.first_name} {m.last_name}") for m in managers]
    
    
    if form.validate():
        branch_data = BranchCreateSchema.model_validate({
            "name": form.name.data,
            "location": form.location.data,
            "manager_id": form.manager.data,
            "centre_id": user["centre_id"]
        })

        new_branch = await BranchService.create(branch_data, session)
        set_flash_message(request, "Branch created successfully", "info")
    else:
        set_flash_message(request, "We can't validate branch data", "error")

    return RedirectResponse(
        url=request.url_for("branch:branch-list"),
        status_code=status.HTTP_303_SEE_OTHER
    )




@core.get("/rooms", response_class=HTMLResponse, name="room:room-list")
@require_login
async def get_rooms(
    request: Request,
    session: SessionDependency,
    commons: CommonParametersDependency,
    user: dict = None
):

    if user.get('branch_id') is None:
        set_flash_message(request, "You should be employee some branch", 'error')
        return RedirectResponse(url=request.url_for("settings"),
                                status_code=status.HTTP_303_SEE_OTHER)
    
    rooms = await RoomService.get_rooms_by_branch(user['branch_id'], session, commons)

    form = RoomCreateForm()

    return templates.TemplateResponse(
        request=request,
        name="core/room_list.html",
        context={
            "rooms": rooms,
            "user": user,
            "form": form,
            "item": "Room",
            "messages": get_flashed_messages(request)
        }
    )


@core.post("/rooms/create", response_class=HTMLResponse, name="room:room-create")
async def create_room(
    request: Request,
    session: SessionDependency,
    user: dict = Depends(get_current_user_jinja)
):
    if isinstance(user, RedirectResponse):
        return user
    

    if user.get('branch_id') is None:
        set_flash_message(request, "You should be employee some branch", 'error')
        return RedirectResponse(url=request.url_for("settings"),
                                status_code=status.HTTP_303_SEE_OTHER)

    
    form = RoomCreateForm(await request.form())

    if form.validate():
        
        room_data = RoomCreateSchema.model_validate({
            "name": form.name.data,
            "capacity": form.capacity.data,
            "branch_id": user['branch_id']
        })

        new_room = await RoomService.create(room_data, session)

        set_flash_message(request, "New Room created", "info")
    else:
        set_flash_message(request, "We can't validate room data", "error")
    
    return RedirectResponse(
        url=request.url_for("room:room-list"),
        status_code=status.HTTP_303_SEE_OTHER
    )




@core.get('/courses', response_class=HTMLResponse, name="course:course-list")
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




@core.post('/courses/create', response_class=HTMLResponse, name="course:course-create")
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

