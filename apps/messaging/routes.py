import uuid

from fastapi import APIRouter

from apps.auth.permissions import Permission
from apps.auth.tenancy import TenantDependency, can
from apps.crud import PageParameters, matches, paginate
from apps.messaging import service
from apps.messaging.models import Message
from apps.messaging.schemas import MessageRead, RulesInput, RulesRead
from apps.schemas import Page
from apps.types import MessageKind, MessageStatus

messages = APIRouter()
message_rules = APIRouter()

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
