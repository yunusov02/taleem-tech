"""Where a director makes keys and says where to send the news."""

import secrets
from typing import Annotated

from fastapi import APIRouter, status
from sqlalchemy.orm import joinedload
from sqlmodel import func, select

from apps import clock
from apps.auth.models import Membership
from apps.auth.permissions import Permission
from apps.auth.tenancy import Tenant, TenantDependency, can, owned
from apps.crud import PageParameters, paginate, save, soft_delete
from apps.errors import ApiError, ErrorCode
from apps.open.access import hash_key, new_key
from apps.open.delivery import permission_for, send_one
from apps.open.models import ApiKey, Webhook, WebhookDelivery
from apps.open.schemas import (
    ApiKeyInput,
    ApiKeyRead,
    DeliveryRead,
    NewApiKey,
    WebhookInput,
    WebhookRead,
    WebhookSecret,
    WebhookUpdate,
)
from apps.schemas import Page
from apps.types import DeliveryState, WebhookEvent

MOST = 20  # keys, and addresses

MANAGE = can(Permission.SETTINGS_MANAGE)


def _whole_centre(tenant: Tenant) -> None:
    """A program sees every branch, so whoever lets it in has to see them too."""
    if tenant.branch_ids is not None or tenant.own_groups_only:
        raise ApiError(ErrorCode.ONLY_OWN_BRANCHES)


async def _room_for_more(tenant: Tenant, model: type, *where) -> None:
    count = select(func.count()).select_from(model).where(*where)
    if (await tenant.session.exec(count)).one() >= MOST:
        raise ApiError(ErrorCode.TOO_MANY_PROGRAMS, limit=MOST)


# --- keys -----------------------------------------------------------------

api_keys = APIRouter(dependencies=[MANAGE])
WITH_AUTHOR = joinedload(ApiKey.created_by).joinedload(Membership.user)
OwnedKey = Annotated[ApiKey, owned(ApiKey, "api_key_id")]


@api_keys.get("", response_model=list[ApiKeyRead])
async def list_keys(tenant: TenantDependency):
    statement = (
        tenant.select(ApiKey)
        .where(ApiKey.ended_at.is_(None))
        .options(WITH_AUTHOR)
        .order_by(ApiKey.created_at)
    )
    return (await tenant.session.exec(statement)).all()


@api_keys.post("", response_model=NewApiKey, status_code=status.HTTP_201_CREATED)
async def make_key(data: ApiKeyInput, tenant: TenantDependency):
    """The key is told once. It can see no more than its author."""
    _whole_centre(tenant)
    for permission in data.permissions:
        if not tenant.can(permission):
            raise ApiError(ErrorCode.PERMISSION_ABOVE_YOURS)
    await _room_for_more(tenant, ApiKey, ApiKey.ended_at.is_(None))
    key = new_key()
    row = ApiKey(
        name=data.name,
        starts_with=key[:10],
        key_hash=hash_key(key),
        permissions=[permission.value for permission in data.permissions],
        created_by_id=tenant.id,
    )
    await save(tenant.session, row)
    return {"id": row.id, "key": key}


@api_keys.delete("/{api_key_id}", status_code=status.HTTP_204_NO_CONTENT)
async def end_key(api_key: OwnedKey, tenant: TenantDependency) -> None:
    """It stops working at once."""
    if api_key.ended_at is None:
        api_key.ended_at = clock.now()
        await save(tenant.session, api_key)


# --- webhooks -------------------------------------------------------------

centre_webhooks = APIRouter(dependencies=[MANAGE])
OwnedWebhook = Annotated[Webhook, owned(Webhook, "hook_id")]
OwnedDelivery = Annotated[WebhookDelivery, owned(WebhookDelivery, "delivery_id")]


def _may_see(tenant: Tenant, events: list[WebhookEvent]) -> None:
    for event in events:
        if not tenant.can(permission_for(event)):
            raise ApiError(ErrorCode.PERMISSION_ABOVE_YOURS)


def _new_secret() -> str:
    return "whsec_" + secrets.token_urlsafe(32)


@centre_webhooks.get("", response_model=list[WebhookRead])
async def list_webhooks(tenant: TenantDependency):
    waiting = (
        select(func.count())
        .where(
            WebhookDelivery.webhook_id == Webhook.id,
            WebhookDelivery.state == DeliveryState.WAITING,
        )
        .correlate(Webhook)
        .scalar_subquery()
    )
    statement = tenant.select(Webhook).add_columns(waiting).order_by(Webhook.created_at)
    return [
        {**hook.model_dump(), "waiting": count}
        for hook, count in (await tenant.session.execute(statement)).all()
    ]


@centre_webhooks.post(
    "", response_model=WebhookSecret, status_code=status.HTTP_201_CREATED
)
async def add_webhook(data: WebhookInput, tenant: TenantDependency):
    """The secret that signs the messages is told once."""
    _whole_centre(tenant)
    _may_see(tenant, data.events)
    await _room_for_more(tenant, Webhook, Webhook.deleted_at.is_(None))
    hook = Webhook(
        url=data.url,
        events=[event.value for event in data.events],
        secret=_new_secret(),
        created_by_id=tenant.id,
    )
    await save(tenant.session, hook)
    return hook


@centre_webhooks.patch("/{hook_id}", status_code=status.HTTP_204_NO_CONTENT)
async def change_webhook(
    hook: OwnedWebhook, data: WebhookUpdate, tenant: TenantDependency
) -> None:
    _whole_centre(tenant)
    if data.events is not None:
        _may_see(tenant, data.events)
        hook.events = [event.value for event in data.events]
    if data.url is not None:
        hook.url = data.url
    if data.is_active is not None:
        hook.is_active = data.is_active
        hook.failing_since = None  # a new beginning
    await save(tenant.session, hook)


@centre_webhooks.delete("/{hook_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_webhook(hook: OwnedWebhook, tenant: TenantDependency) -> None:
    await soft_delete(tenant.session, hook)


@centre_webhooks.post("/{hook_id}/secret", response_model=WebhookSecret)
async def change_secret(hook: OwnedWebhook, tenant: TenantDependency):
    """The old one stops working at once."""
    hook.secret = _new_secret()
    await save(tenant.session, hook)
    return hook


@centre_webhooks.post("/{hook_id}/test", response_model=DeliveryRead)
async def test_webhook(hook: OwnedWebhook, tenant: TenantDependency):
    """Sends an empty message right now and says what the address has answered."""
    delivery = WebhookDelivery(webhook_id=hook.id, event=WebhookEvent.PING)
    await save(tenant.session, delivery)
    await send_one(hook.id, delivery.id)
    await tenant.session.refresh(delivery)
    if delivery.state is DeliveryState.WAITING:  # a test is not repeated by itself
        delivery.state = DeliveryState.FAILED
        await save(tenant.session, delivery)
    return delivery


@centre_webhooks.get("/{hook_id}/deliveries", response_model=Page[DeliveryRead])
async def list_deliveries(
    hook: OwnedWebhook, tenant: TenantDependency, page: PageParameters
):
    """The newest first, of the last thirty days."""
    statement = tenant.select(WebhookDelivery).where(
        WebhookDelivery.webhook_id == hook.id
    )
    order = (WebhookDelivery.created_at.desc(), WebhookDelivery.id)
    return await paginate(tenant.session, statement, page, *order)


@centre_webhooks.post(
    "/deliveries/{delivery_id}/again", status_code=status.HTTP_204_NO_CONTENT
)
async def send_again(delivery: OwnedDelivery, tenant: TenantDependency) -> None:
    """Within a minute, with the same words."""
    delivery.state = DeliveryState.WAITING
    delivery.tries = 0
    delivery.next_try_at = clock.now()
    await save(tenant.session, delivery)
