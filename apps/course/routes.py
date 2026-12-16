from fastapi import APIRouter, status

from apps.auth.dependencies import MANAGEMENT
from apps.auth.tenancy import OwnedCourse, TenantDependency
from apps.centre.models import Centre
from apps.dependencies import CommonParametersDependency, SessionDependency

from .models import Course
from .schemas import CourseCreateSchema, CourseReadSchema, CourseUpdateSchema
from .service import CourseService

router = APIRouter(dependencies=[MANAGEMENT])


@router.get("/childs/{course_id}", response_model=list[CourseReadSchema])
async def get_course_childs(
    course: OwnedCourse,
    session: SessionDependency,
    commons: CommonParametersDependency,
):
    return await CourseService.get_courses_by_parent(course.id, session, commons)


@router.post("/", response_model=CourseReadSchema, status_code=status.HTTP_201_CREATED)
async def create_course(
    course_data: CourseCreateSchema,
    session: SessionDependency,
    tenant: TenantDependency,
):
    await tenant.check((Centre, course_data.centre_id), (Course, course_data.parent_id))
    return await CourseService.create(course_data, session)


@router.put("/{course_id}", response_model=CourseReadSchema)
async def update_course(
    course: OwnedCourse,
    course_data: CourseUpdateSchema,
    session: SessionDependency,
    tenant: TenantDependency,
):
    await tenant.check((Course, course_data.parent_id))
    return await CourseService.update(course.id, course_data, session)


@router.delete("/{course_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_course(course: OwnedCourse, session: SessionDependency) -> None:
    await CourseService.delete(course.id, session)
