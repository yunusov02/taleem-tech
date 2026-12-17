import uuid
from collections.abc import Awaitable, Callable
from datetime import date, timedelta
from typing import Annotated, Any

from fastapi import APIRouter, File, Request, UploadFile, status
from fastapi.responses import JSONResponse
from sqlmodel import select

from apps import clock
from apps.auth.permissions import Permission
from apps.auth.tenancy import TenantDependency, can, owned
from apps.crud import PageParameters, paginate
from apps.db.session import SessionDependency
from apps.errors import not_found
from apps.imports.workbook import MAX_BYTES
from apps.online import click, payme, service, uzum
from apps.online.models import OnlinePayment, PaymentProvider
from apps.online.schemas import (
    Comparison,
    OnlineDay,
    OnlinePaymentRead,
    ProviderInput,
    ProviderName,
    ProviderRead,
    ProviderUpdate,
)
from apps.schemas import Page
from apps.types import OnlineProvider, OnlineState

# --- what the payment systems call ----------------------------------------

# Without a token of ours: each of them proves itself in its own way.
webhooks = APIRouter(include_in_schema=False)


@webhooks.post("/payme/{provider_id}")
async def payme_webhook(
    provider_id: uuid.UUID, request: Request, session: SessionDependency
) -> JSONResponse:
    provider = await _called(session, OnlineProvider.PAYME, provider_id)
    header = request.headers.get("Authorization", "")
    return JSONResponse(
        await payme.answer(session, provider, header, await request.body())
    )


@webhooks.post("/click/{provider_id}")
async def click_webhook(
    provider_id: uuid.UUID, request: Request, session: SessionDependency
) -> JSONResponse:
    """The same address for "prepare" and for "complete"."""
    provider = await _called(session, OnlineProvider.CLICK, provider_id)
    form = {
        key: value
        for key, value in (await request.form()).items()
        if isinstance(value, str)
    }
    return JSONResponse(await click.answer(session, provider, form))


def _uzum_webhook(action: str) -> Callable[..., Awaitable[JSONResponse]]:
    async def webhook(
        provider_id: uuid.UUID, request: Request, session: SessionDependency
    ) -> JSONResponse:
        provider = await _called(session, OnlineProvider.UZUM, provider_id)
        header = request.headers.get("Authorization", "")
        code, answer = await uzum.answer(
            session, provider, action, header, await request.body()
        )
        return JSONResponse(answer, status_code=code)

    return webhook


for action in uzum.ACTIONS:
    path = f"/uzum/{{provider_id}}/{action}"
    webhooks.add_api_route(path, _uzum_webhook(action), methods=["POST"])


async def _called(
    session: Any, kind: OnlineProvider, provider_id: uuid.UUID
) -> PaymentProvider:
    provider = await service.get_provider(session, kind, provider_id)
    if provider is None:
        raise not_found("PaymentProvider")
    return provider


# --- for the centre -------------------------------------------------------

payment_providers = APIRouter(dependencies=[can(Permission.SETTINGS_MANAGE)])
online_payments = APIRouter(dependencies=[can(Permission.FINANCE_READ)])
OwnedProvider = Annotated[PaymentProvider, owned(PaymentProvider, "provider_id")]


@payment_providers.get("", response_model=list[ProviderRead])
async def list_providers(tenant: TenantDependency):
    statement = select(PaymentProvider).order_by(PaymentProvider.kind)
    return [service.describe(row) for row in await tenant.session.exec(statement)]


@payment_providers.post(
    "", response_model=ProviderRead, status_code=status.HTTP_201_CREATED
)
async def connect_provider(data: ProviderInput, tenant: TenantDependency):
    """One contract of each kind. Afterwards enter `callback_url` in its cabinet."""
    return service.describe(await service.connect(tenant, data))


@payment_providers.patch("/{provider_id}", response_model=ProviderRead)
async def change_provider(
    provider: OwnedProvider, data: ProviderUpdate, tenant: TenantDependency
):
    """`is_active: false` takes no new payments. Those on their way are finished."""
    await service.change(tenant, provider, data)
    return service.describe(provider)


@online_payments.get("", response_model=Page[OnlinePaymentRead])
async def list_online_payments(
    tenant: TenantDependency,
    page: PageParameters,
    provider: OnlineProvider | None = None,
    state: OnlineState | None = None,
    day_from: date | None = None,
    day_to: date | None = None,
):
    """Also those that were begun and never finished."""
    statement = (
        tenant.select(OnlinePayment)
        .where(*service.in_days(OnlinePayment.created_at, day_from, day_to))
        .options(*service.WITH_DETAILS)
    )
    if provider is not None:
        ids = select(PaymentProvider.id).where(PaymentProvider.kind == provider)
        statement = statement.where(OnlinePayment.provider_id.in_(ids))
    if state is not None:
        statement = statement.where(OnlinePayment.state == state)
    result = await paginate(
        tenant.session,
        statement,
        page,
        OnlinePayment.created_at.desc(),
        OnlinePayment.id,
    )
    return {**result, "items": [service.read(row) for row in result["items"]]}


@online_payments.get("/providers", response_model=list[ProviderName])
async def list_provider_names(tenant: TenantDependency):
    """Which payment systems there are to compare with."""
    statement = select(PaymentProvider).order_by(PaymentProvider.kind)
    return (await tenant.session.exec(statement)).all()


@online_payments.get("/days", response_model=list[OnlineDay])
async def list_days(
    tenant: TenantDependency, day_from: date | None = None, day_to: date | None = None
):
    """Sums by day, the newest first. Without dates: the last thirty days."""
    last = day_to or clock.today()
    return await service.by_day(tenant, day_from or last - timedelta(days=29), last)


@online_payments.post("/compare", response_model=Comparison)
async def compare_with_file(
    provider_id: uuid.UUID,
    day_from: date,
    day_to: date,
    tenant: TenantDependency,
    file: Annotated[UploadFile, File()],
):
    """The list of payments from the cabinet of the payment system (.xlsx)."""
    provider = await tenant.get(PaymentProvider, provider_id)
    content = await file.read(MAX_BYTES + 1)
    return await service.compare(tenant, provider, day_from, day_to, content)
