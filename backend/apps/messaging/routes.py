import uuid

from fastapi import APIRouter
from fastapi import status as http

from apps.auth.permissions import Permission
from apps.auth.tenancy import EVERYBODY, TenantDependency, can
from apps.crud import PageParameters, matches, paginate
from apps.messaging import devices, service
from apps.messaging.models import Message
from apps.messaging.schemas import (
    MessageRead,
    PushAddress,
    PushDeviceInput,
    PushKey,
    RulesInput,
    RulesRead,
)
from apps.messaging.webpush import public_key
from apps.schemas import Page
from apps.types import MessageKind, MessageStatus

messages = APIRouter()
message_rules = APIRouter()
push_devices = APIRouter(dependencies=[EVERYBODY])

READ = can(Permission.STUDENTS_MANAGE, Permission.LEADS_READ)
MANAGE = can(Permission.SETTINGS_MANAGE)


@messages.get("", response_model=Page[MessageRead], dependencies=[READ])
async def list_messages(
    tenant: TenantDependency,
    page: PageParameters,
    student_id: uuid.UUID | None = None,
    lead_id: uuid.UUID | None = None,
    kind: MessageKind | None = None,
    status: MessageStatus | None = None,
):
    """What has been sent and what is going to be. `q` is a phone number."""
    statement = (
        tenant.select(Message)
        .where(*service.readable(tenant), *matches(page.q, Message.phone_number))
        .options(*service.WITH_STUDENT)
    )
    for column, value in (
        (Message.student_id, student_id),
        (Message.lead_id, lead_id),
        (Message.kind, kind),
        (Message.status, status),
    ):
        if value is not None:
            statement = statement.where(column == value)
    return await paginate(
        tenant.session, statement, page, Message.created_at.desc(), Message.id
    )


@message_rules.get("", response_model=RulesRead, dependencies=[MANAGE])
async def list_rules(tenant: TenantDependency):
    return await service.describe_rules(tenant.session)


@message_rules.put("", response_model=RulesRead, dependencies=[MANAGE])
async def change_rules(data: RulesInput, tenant: TenantDependency):
    """Applies to messages that are not in the queue yet."""
    await service.change_rules(tenant, data.rules)
    return await service.describe_rules(tenant.session)


# --- notifications of this browser ----------------------------------------


@push_devices.get("")
async def get_push_key() -> PushKey:
    return PushKey(key=public_key())


@push_devices.put("", status_code=http.HTTP_204_NO_CONTENT)
async def allow_push(data: PushDeviceInput, tenant: TenantDependency) -> None:
    """From now on it shows what is meant for the person who is logged in."""
    await devices.allow(tenant.user, data)


@push_devices.delete("", status_code=http.HTTP_204_NO_CONTENT)
async def forbid_push(data: PushAddress, tenant: TenantDependency) -> None:
    await devices.forget(tenant.user, data.endpoint)
