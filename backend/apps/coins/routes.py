import uuid
from typing import Annotated

from fastapi import APIRouter, File, Response, UploadFile, status
from sqlalchemy.orm import contains_eager, joinedload

from apps.auth.permissions import Permission
from apps.auth.tenancy import EVERYBODY, Tenant, TenantDependency, can, owned
from apps.coins import service
from apps.coins.models import Prize, PrizeOrder
from apps.coins.schemas import (
    CoinsRead,
    DeskOrderInput,
    DeskOrderRead,
    GiveInput,
    PrizeInput,
    PrizeRead,
    PrizeUpdate,
    RatingRow,
)
from apps.crud import PageParameters, apply, matches, paginate, save, soft_delete
from apps.db.session import SessionDependency
from apps.errors import not_found
from apps.group.models import Group
from apps.pictures import MAX_BYTES, show
from apps.schemas import Page
from apps.student.models import Student
from apps.types import OrderStatus

coins = APIRouter()
prizes = APIRouter()
orders = APIRouter(dependencies=[can(Permission.STUDENTS_MANAGE)])
pictures = APIRouter()

MANAGE = can(Permission.SETTINGS_MANAGE)
OwnedPrize = Annotated[Prize, owned(Prize, "prize_id")]
WITH_STUDENT = joinedload(PrizeOrder.student)
OwnedOrder = Annotated[PrizeOrder, owned(PrizeOrder, "order_id")]


# --- coins ----------------------------------------------------------------


@coins.post(
    "/coins",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[can(Permission.ATTENDANCE_MARK, Permission.STUDENTS_MANAGE)],
)
async def give_coins(data: GiveInput, tenant: TenantDependency) -> None:
    """The same number to each of them. Minus takes them back (students.manage)."""
    await service.give(tenant, data)


@coins.get(
    "/students/{student_id}/coins",
    response_model=CoinsRead,
    dependencies=[can(Permission.STUDENTS_READ)],
)
async def get_coins(
    student: Annotated[Student, owned(Student, "student_id")], tenant: TenantDependency
):
    session = tenant.session
    return {
        "balance": await service.get_balance(session, student.id),
        "entries": await service.get_entries(session, student.id),
        "orders": await service.get_orders(session, student.id),
    }


@coins.get(
    "/groups/{group_id}/coins",
    response_model=list[RatingRow],
    dependencies=[can(Permission.GROUPS_READ)],
)
async def get_rating(
    group: Annotated[Group, owned(Group, "group_id")], tenant: TenantDependency
):
    return await service.get_rating(tenant.session, group)


# --- prizes ---------------------------------------------------------------


@prizes.get("", response_model=Page[PrizeRead], dependencies=[EVERYBODY])
async def list_prizes(
    tenant: TenantDependency, page: PageParameters, is_active: bool | None = None
):
    statement = tenant.select(Prize).where(*matches(page.q, Prize.name))
    if is_active is not None:
        statement = statement.where(Prize.is_active == is_active)
    return await paginate(tenant.session, statement, page, Prize.price, Prize.name)


@prizes.post(
    "",
    response_model=PrizeRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[MANAGE],
)
async def create_prize(data: PrizeInput, tenant: TenantDependency):
    prize = Prize(**data.model_dump())
    await save(tenant.session, prize)
    return prize


@prizes.patch("/{prize_id}", response_model=PrizeRead, dependencies=[MANAGE])
async def update_prize(prize: OwnedPrize, data: PrizeUpdate, tenant: TenantDependency):
    """Orders that have been made keep their price."""
    apply(prize, data)
    await save(tenant.session, prize)
    return prize


@prizes.delete(
    "/{prize_id}", status_code=status.HTTP_204_NO_CONTENT, dependencies=[MANAGE]
)
async def delete_prize(prize: OwnedPrize, tenant: TenantDependency) -> None:
    await soft_delete(tenant.session, prize)


@prizes.put("/{prize_id}/picture", response_model=PrizeRead, dependencies=[MANAGE])
async def change_picture(
    prize: OwnedPrize, tenant: TenantDependency, file: Annotated[UploadFile, File()]
):
    """PNG, JPEG or WebP. It replaces the one before."""
    await service.set_picture(tenant, prize, await file.read(MAX_BYTES + 1))
    return prize


@prizes.delete("/{prize_id}/picture", response_model=PrizeRead, dependencies=[MANAGE])
async def remove_picture(prize: OwnedPrize, tenant: TenantDependency):
    await service.set_picture(tenant, prize, None)
    return prize


# Without a token: a picture cannot send one, and a prize is not a secret.
@pictures.get("/{picture_id}", response_class=Response, include_in_schema=False)
async def get_picture(picture_id: uuid.UUID, session: SessionDependency) -> Response:
    found = await service.find_picture(session, picture_id)
    if found is None:
        raise not_found("Picture")
    return show(found)


# --- orders ---------------------------------------------------------------


async def _detail(tenant: Tenant, order_id: uuid.UUID) -> PrizeOrder:
    return await tenant.get(PrizeOrder, order_id, WITH_STUDENT, fresh=True)


@orders.get("", response_model=Page[DeskOrderRead])
async def list_orders(
    tenant: TenantDependency,
    page: PageParameters,
    branch_id: uuid.UUID | None = None,
    status: OrderStatus | None = None,
):
    statement = (
        tenant.select(PrizeOrder)
        .join(PrizeOrder.student)
        .options(contains_eager(PrizeOrder.student))
    )
    if branch_id is not None:
        statement = statement.where(Student.branch_id == branch_id)
    if status is not None:
        statement = statement.where(PrizeOrder.status == status)
    return await paginate(
        tenant.session, statement, page, PrizeOrder.created_at.desc(), PrizeOrder.id
    )


@orders.post("", response_model=DeskOrderRead, status_code=status.HTTP_201_CREATED)
async def create_order(data: DeskOrderInput, tenant: TenantDependency):
    """For a student who has come to the desk."""
    student = await tenant.get(Student, data.student_id)
    row = await service.order(tenant.session, student, data.prize_id, tenant.id)
    await save(tenant.session)
    return await _detail(tenant, row.id)


@orders.post("/{order_id}/give", response_model=DeskOrderRead)
async def give_prize(row: OwnedOrder, tenant: TenantDependency):
    await service.close(tenant.session, row.id, OrderStatus.GIVEN, tenant.id)
    await save(tenant.session)
    return await _detail(tenant, row.id)


@orders.post("/{order_id}/cancel", response_model=DeskOrderRead)
async def cancel_order(row: OwnedOrder, tenant: TenantDependency):
    """The coins go back to the student."""
    await service.close(tenant.session, row.id, OrderStatus.CANCELLED, tenant.id)
    await save(tenant.session)
    return await _detail(tenant, row.id)
