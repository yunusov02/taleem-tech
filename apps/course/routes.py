import uuid
from typing import Annotated

from fastapi import APIRouter, status
from sqlmodel import select

from apps.auth.permissions import Permission
from apps.auth.tenancy import EVERYBODY, TenantDependency, can, owned
from apps.course.models import Course
from apps.course.schemas import CourseInput, CourseRead, CourseUpdate
from apps.crud import PageParameters, apply, matches, paginate, save, soft_delete
from apps.errors import bad_request, conflict
from apps.group.models import Group
from apps.schemas import Page

router = APIRouter()

MANAGE = can(Permission.COURSES_MANAGE)
OwnedCourse = Annotated[Course, owned(Course, "course_id")]


@router.get("", response_model=Page[CourseRead], dependencies=[EVERYBODY])
async def list_courses(
    tenant: TenantDependency,
    page: PageParameters,
    parent_id: uuid.UUID | None = None,
    is_active: bool | None = None,
):
    statement = tenant.select(Course).where(*matches(page.q, Course.name))
    if parent_id is not None:
        statement = statement.where(Course.parent_id == parent_id)
    if is_active is not None:
        statement = statement.where(Course.is_active == is_active)
    return await paginate(tenant.session, statement, page, Course.name, Course.id)


@router.get("/{course_id}", response_model=CourseRead, dependencies=[EVERYBODY])
async def get_course(course: OwnedCourse):
    return course


@router.post(
    "",
    response_model=CourseRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[MANAGE],
)
async def create_course(data: CourseInput, tenant: TenantDependency):
    await tenant.check((Course, data.parent_id))
    course = Course(**data.model_dump())
    await save(tenant.session, course)
    return course


@router.patch("/{course_id}", response_model=CourseRead, dependencies=[MANAGE])
async def update_course(
    course: OwnedCourse, data: CourseUpdate, tenant: TenantDependency
):
    """Existing groups keep their price."""
    ancestor_id = data.parent_id
    while ancestor_id is not None:
        if ancestor_id == course.id:
            raise bad_request("A course cannot be inside itself")
        ancestor_id = (await tenant.get(Course, ancestor_id)).parent_id
    apply(course, data)
    await save(tenant.session, course)
    return course


@router.delete(
    "/{course_id}", status_code=status.HTTP_204_NO_CONTENT, dependencies=[MANAGE]
)
async def delete_course(course: OwnedCourse, tenant: TenantDependency) -> None:
    for statement, message in (
        (select(Group.id).where(Group.course_id == course.id), "groups"),
        (select(Course.id).where(Course.parent_id == course.id), "courses inside it"),
    ):
        if (await tenant.session.exec(statement.limit(1))).first():
            raise conflict(f"The course still has {message}")
    await soft_delete(tenant.session, course)
