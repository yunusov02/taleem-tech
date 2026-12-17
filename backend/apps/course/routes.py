import uuid
from typing import Annotated

from fastapi import APIRouter, status
from sqlmodel import select

from apps import clock
from apps.auth.permissions import Permission
from apps.auth.tenancy import EVERYBODY, TenantDependency, can, owned
from apps.course.models import Course, Curriculum
from apps.course.schemas import (
    CourseInput,
    CourseRead,
    CourseUpdate,
    TopicRead,
    TopicsInput,
)
from apps.crud import PageParameters, apply, matches, paginate, save, soft_delete
from apps.errors import ApiError, ErrorCode, not_found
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
            raise ApiError(ErrorCode.COURSE_INSIDE_ITSELF)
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
            raise ApiError(ErrorCode.COURSE_IN_USE, what=message)
    await soft_delete(tenant.session, course)


# --- curriculum -----------------------------------------------------------


async def _topics(tenant: TenantDependency, course: Course) -> list[Curriculum]:
    statement = (
        select(Curriculum)
        .where(Curriculum.course_id == course.id)
        .order_by(Curriculum.position)
    )
    return (await tenant.session.exec(statement)).all()


@router.get(
    "/{course_id}/topics", response_model=list[TopicRead], dependencies=[EVERYBODY]
)
async def list_topics(course: OwnedCourse, tenant: TenantDependency):
    return await _topics(tenant, course)


@router.put(
    "/{course_id}/topics", response_model=list[TopicRead], dependencies=[MANAGE]
)
async def set_topics(course: OwnedCourse, data: TopicsInput, tenant: TenantDependency):
    """The whole plan in the right order. Topics that are not listed are removed."""
    old = {topic.id: topic for topic in await _topics(tenant, course)}
    for position, item in enumerate(data.topics, start=1):
        if item.id is None:
            topic = Curriculum(course_id=course.id, name=item.name, position=position)
            tenant.session.add(topic)
        elif (topic := old.pop(item.id, None)) is None:
            raise not_found("Topic")
        topic.name, topic.description = item.name, item.description
        topic.position = position
    for topic in old.values():  # lessons that were about it still show its name
        topic.deleted_at = clock.now()
    await save(tenant.session)
    return await _topics(tenant, course)
