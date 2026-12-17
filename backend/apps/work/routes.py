import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, status
from sqlmodel import select

from apps import clock
from apps.auth.models import Membership
from apps.auth.permissions import Permission
from apps.auth.tenancy import EVERYBODY, TenantDependency, can, owned
from apps.crud import PageParameters, apply, paginate, save, soft_delete
from apps.errors import ApiError, ErrorCode, not_found
from apps.schemas import Page
from apps.types import LeaveStatus
from apps.work import service
from apps.work.kpi import read_kpi, set_goals
from apps.work.models import Observation, StaffDocument, StaffLeave
from apps.work.schemas import (
    DocumentInput,
    DocumentRead,
    DocumentUpdate,
    GoalsInput,
    KpiRead,
    LeaveAnswer,
    LeaveFields,
    LeaveInput,
    LeaveRead,
    MyWork,
    ObservationInput,
    ObservationRead,
    ObservationUpdate,
    SubstituteInput,
    SubstituteResult,
)

READ = can(Permission.STAFF_READ)
MANAGE = can(Permission.STAFF_MANAGE)

documents = APIRouter(dependencies=[MANAGE])
leaves = APIRouter()
observations = APIRouter()
kpi = APIRouter()
my_work = APIRouter(dependencies=[EVERYBODY])

OwnedDocument = Annotated[StaffDocument, owned(StaffDocument, "document_id")]
OwnedLeave = Annotated[StaffLeave, owned(StaffLeave, "leave_id")]
OwnedObservation = Annotated[Observation, owned(Observation, "observation_id")]


# --- papers ---------------------------------------------------------------


@documents.get("", response_model=Page[DocumentRead])
async def list_documents(
    tenant: TenantDependency,
    page: PageParameters,
    staff_id: uuid.UUID | None = None,
    ends_before: date | None = None,
):
    """Those that end first come first."""
    statement = tenant.select(StaffDocument).options(service.WITH_MEMBER[StaffDocument])
    if staff_id is not None:
        statement = statement.where(StaffDocument.membership_id == staff_id)
    if ends_before is not None:
        statement = statement.where(StaffDocument.expires_on < ends_before)
    return await paginate(
        tenant.session,
        statement,
        page,
        StaffDocument.expires_on.asc().nulls_last(),
        StaffDocument.created_at,
        StaffDocument.id,
    )


async def _document(tenant: TenantDependency, document: StaffDocument):
    loaded = service.WITH_MEMBER[StaffDocument]
    return await tenant.get(StaffDocument, document.id, loaded, fresh=True)


@documents.post("", response_model=DocumentRead, status_code=status.HTTP_201_CREATED)
async def create_document(data: DocumentInput, tenant: TenantDependency):
    return await _document(tenant, await service.create_document(tenant, data))


@documents.patch("/{document_id}", response_model=DocumentRead)
async def update_document(
    document: OwnedDocument, data: DocumentUpdate, tenant: TenantDependency
):
    apply(document, data)
    await save(tenant.session, document)
    return await _document(tenant, document)


@documents.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_document(document: OwnedDocument, tenant: TenantDependency) -> None:
    await soft_delete(tenant.session, document)


# --- days off -------------------------------------------------------------


@leaves.get("", response_model=Page[LeaveRead], dependencies=[READ])
async def list_leaves(
    tenant: TenantDependency,
    page: PageParameters,
    staff_id: uuid.UUID | None = None,
    status: LeaveStatus | None = None,
    day_from: date | None = None,
):
    statement = tenant.select(StaffLeave).options(service.WITH_MEMBER[StaffLeave])
    if staff_id is not None:
        statement = statement.where(StaffLeave.membership_id == staff_id)
    if status is not None:
        statement = statement.where(StaffLeave.status == status)
    if day_from is not None:
        statement = statement.where(StaffLeave.ends_on >= day_from)
    result = await paginate(
        tenant.session,
        statement,
        page,
        (StaffLeave.status == LeaveStatus.ASKED).desc(),
        StaffLeave.starts_on.desc(),
        StaffLeave.id,
    )
    return {**result, "items": await service.read_leaves(tenant, result["items"])}


async def _leave(tenant: TenantDependency, leave: StaffLeave):
    loaded = service.WITH_MEMBER[StaffLeave]
    fresh = await tenant.get(StaffLeave, leave.id, loaded, fresh=True)
    return (await service.read_leaves(tenant, [fresh]))[0]


@leaves.post(
    "",
    response_model=LeaveRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[MANAGE],
)
async def create_leave(data: LeaveInput, tenant: TenantDependency):
    """Written by the office, so it is agreed already."""
    await tenant.check((Membership, data.staff_id))
    leave = await service.ask_for_leave(tenant, data.staff_id, data, is_approved=True)
    return await _leave(tenant, leave)


@leaves.post("/{leave_id}/answer", response_model=LeaveRead, dependencies=[MANAGE])
async def answer_leave(leave: OwnedLeave, data: LeaveAnswer, tenant: TenantDependency):
    await service.answer_leave(tenant, leave, data)
    return await _leave(tenant, leave)


@leaves.post("/{leave_id}/substitute", dependencies=[can(Permission.GROUPS_MANAGE)])
async def substitute(
    leave: OwnedLeave, data: SubstituteInput, tenant: TenantDependency
) -> SubstituteResult:
    """One colleague for all lessons of these days that have nobody yet."""
    taken = await service.substitute(tenant, leave, data.staff_id)
    left = (await _leave(tenant, leave)).lessons
    return SubstituteResult(taken=taken, left=left)


@leaves.delete(
    "/{leave_id}", status_code=status.HTTP_204_NO_CONTENT, dependencies=[MANAGE]
)
async def delete_leave(leave: OwnedLeave, tenant: TenantDependency) -> None:
    await soft_delete(tenant.session, leave)


# --- visits to lessons ----------------------------------------------------


@observations.get("", response_model=Page[ObservationRead], dependencies=[READ])
async def list_observations(
    tenant: TenantDependency,
    page: PageParameters,
    staff_id: uuid.UUID | None = None,
    lesson_id: uuid.UUID | None = None,
):
    statement = tenant.select(Observation).options(*service.WITH_LESSON)
    if staff_id is not None:
        statement = statement.where(Observation.membership_id == staff_id)
    if lesson_id is not None:
        statement = statement.where(Observation.lesson_id == lesson_id)
    return await paginate(
        tenant.session, statement, page, Observation.created_at.desc(), Observation.id
    )


async def _observation(tenant: TenantDependency, observation: Observation):
    return await tenant.get(
        Observation, observation.id, *service.WITH_LESSON, fresh=True
    )


@observations.post(
    "",
    response_model=ObservationRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[MANAGE],
)
async def create_observation(data: ObservationInput, tenant: TenantDependency):
    """The teacher sees it on their own page."""
    return await _observation(tenant, await service.create_observation(tenant, data))


@observations.patch(
    "/{observation_id}", response_model=ObservationRead, dependencies=[MANAGE]
)
async def update_observation(
    observation: OwnedObservation, data: ObservationUpdate, tenant: TenantDependency
):
    await service.update_observation(tenant, observation, data)
    return await _observation(tenant, observation)


@observations.delete(
    "/{observation_id}", status_code=status.HTTP_204_NO_CONTENT, dependencies=[MANAGE]
)
async def delete_observation(
    observation: OwnedObservation, tenant: TenantDependency
) -> None:
    if observation.observer_id != tenant.id:
        tenant.require(Permission.SETTINGS_MANAGE)
    await soft_delete(tenant.session, observation)


# --- what has come of the work --------------------------------------------


@kpi.get("", dependencies=[READ])
async def get_kpi(
    tenant: TenantDependency,
    month: date | None = None,
    staff_id: uuid.UUID | None = None,
) -> KpiRead:
    if staff_id is not None:
        await tenant.get(Membership, staff_id)
    return await read_kpi(tenant, clock.month_of(month or clock.today()), staff_id)


@kpi.put("/goals", status_code=status.HTTP_204_NO_CONTENT, dependencies=[MANAGE])
async def change_goals(data: GoalsInput, tenant: TenantDependency) -> None:
    await set_goals(tenant, data.goals)


# --- the own page of everybody --------------------------------------------


@my_work.get("")
async def get_my_work(tenant: TenantDependency, month: date | None = None) -> MyWork:
    def mine(model, *options):
        return (
            select(model).where(model.membership_id == tenant.id).options(*options)
        ).limit(50)

    session = tenant.session
    leaves = await session.exec(
        mine(StaffLeave, service.WITH_MEMBER[StaffLeave]).order_by(
            StaffLeave.starts_on.desc()
        )
    )
    documents = await session.exec(
        mine(StaffDocument, service.WITH_MEMBER[StaffDocument]).order_by(
            StaffDocument.expires_on.asc().nulls_last(), StaffDocument.created_at
        )
    )
    observations = await session.exec(
        mine(Observation, *service.WITH_LESSON).order_by(Observation.created_at.desc())
    )
    return MyWork(
        kpi=await read_kpi(tenant, clock.month_of(month or clock.today()), tenant.id),
        leaves=await service.read_leaves(tenant, leaves.all()),
        documents=[DocumentRead.model_validate(row) for row in documents],
        observations=[ObservationRead.model_validate(row) for row in observations],
    )


@my_work.post("/leaves", response_model=LeaveRead, status_code=status.HTTP_201_CREATED)
async def ask_for_leave(data: LeaveFields, tenant: TenantDependency):
    if data.ends_on < clock.today():
        raise ApiError(ErrorCode.IN_THE_PAST)
    leave = await service.ask_for_leave(tenant, tenant.id, data, is_approved=False)
    return await _leave(tenant, leave)


@my_work.delete("/leaves/{leave_id}", status_code=status.HTTP_204_NO_CONTENT)
async def take_back_leave(leave: OwnedLeave, tenant: TenantDependency) -> None:
    """Only a question that nobody has answered yet."""
    if leave.membership_id != tenant.id:
        raise not_found("StaffLeave")
    if leave.status is not LeaveStatus.ASKED:
        raise ApiError(ErrorCode.LEAVE_ANSWERED)
    await soft_delete(tenant.session, leave)
