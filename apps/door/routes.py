"""The screen at the entrance, and its link."""

from typing import Annotated

from fastapi import APIRouter, Path, status
from sqlmodel import select

from apps.auth.permissions import Permission
from apps.auth.tenancy import TenantDependency, can, owned
from apps.branch.models import Branch
from apps.centre.models import Centre
from apps.db.redis import RedisError, attempts, count_attempt
from apps.db.session import Scope, SessionDependency, enter_centre
from apps.documents.paper import FILE, answer
from apps.door import service
from apps.door.cards import draw_cards
from apps.door.code import STEP, new_code
from apps.door.models import Door
from apps.door.schemas import CardInput, DoorLink, DoorRead, Welcome
from apps.enrollment.models import Enrollment
from apps.errors import ApiError, ErrorCode
from apps.group.models import Group
from apps.group.service import TAKES_PLACE
from apps.settings import settings
from apps.student.models import Student

screen = APIRouter()
links = APIRouter(dependencies=[can(Permission.BRANCHES_MANAGE)])
cards = APIRouter(dependencies=[can(Permission.STUDENTS_MANAGE)])

Key = Annotated[str, Path(max_length=32)]
OwnedBranch = Annotated[Branch, owned(Branch, "branch_id")]
# Somebody who tries codes one after another must not find a student.
WRONG_PER_HOUR = 40


async def _open(session: SessionDependency, key: str) -> tuple[Branch, Centre]:
    found = await service.find_branch(session, key=key)
    if found is None:
        raise ApiError(ErrorCode.LINK_CLOSED)
    return found


@screen.get("/{key}")
async def get_screen(key: Key, session: SessionDependency) -> DoorRead:
    """Asked for again whenever the code becomes old."""
    branch, centre = await _open(session, key)
    bot = settings.TELEGRAM_BOT_NAME
    return DoorRead(
        centre=centre.name,
        branch=branch.name,
        logo_url=centre.logo_url,
        code=f"https://t.me/{bot}?start={new_code(branch.id)}" if bot else None,
        seconds=STEP,
    )


@screen.post("/{key}/arrivals")
async def read_card(key: Key, data: CardInput, session: SessionDependency) -> Welcome:
    """A card, or the code of a student typed by hand."""
    _, centre = await _open(session, key)
    name = f"door:{key}"
    try:
        if await attempts(name) >= WRONG_PER_HOUR:
            raise ApiError(ErrorCode.TOO_MANY_ATTEMPTS)
        await enter_centre(session, Scope(centre.id))
        student = await service.student_with(session, data.code)
        if student is None:
            await count_attempt(name, 60 * 60)
            raise ApiError(ErrorCode.CARD_UNKNOWN)
    except RedisError as error:
        raise ApiError(ErrorCode.SESSION_STORE_DOWN) from error
    (came,) = await service.let_in(session, [student])
    await session.commit()
    lesson = came.lesson
    return Welcome(
        name=student.first_name,
        group=lesson.group.name if lesson else None,
        starts_at=lesson.starts_at if lesson else None,
    )


def _link(door: Door | None) -> DoorLink:
    link = f"{settings.PUBLIC_URL}/door/{door.secret}" if door else None
    return DoorLink(link=link)


@links.get("/{branch_id}/door", response_model=DoorLink)
async def get_link(branch: OwnedBranch, tenant: TenantDependency):
    return _link(await service.get_door(tenant, branch))


@links.post("/{branch_id}/door", response_model=DoorLink)
async def open_door(branch: OwnedBranch, tenant: TenantDependency):
    """A new link: the old one stops working."""
    return _link(await service.open_door(tenant, branch))


@links.delete("/{branch_id}/door", status_code=status.HTTP_204_NO_CONTENT)
async def close_door(branch: OwnedBranch, tenant: TenantDependency) -> None:
    await service.close_door(tenant, branch)


@cards.get("/students/{student_id}/card", **FILE)
async def get_card(
    student: Annotated[Student, owned(Student, "student_id")], tenant: TenantDependency
):
    return answer(draw_cards(tenant.centre, [student]), f"karta-{student.code}")


@cards.get("/groups/{group_id}/cards", **FILE)
async def get_cards(
    group: Annotated[Group, owned(Group, "group_id")], tenant: TenantDependency
):
    """Ten on a page."""
    statement = (
        select(Student)
        .join(Enrollment, Enrollment.student_id == Student.id)
        .where(Enrollment.group_id == group.id, Enrollment.status.in_(TAKES_PLACE))
        .order_by(Student.last_name, Student.first_name, Student.id)
    )
    students = (await tenant.session.exec(statement)).all()
    return answer(draw_cards(tenant.centre, students), "kartalar")
