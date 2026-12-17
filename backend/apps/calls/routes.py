import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Request, Response, status
from sqlmodel import or_

from apps import clock
from apps.auth.permissions import Permission
from apps.auth.tenancy import TenantDependency, can, owned
from apps.calls import onlinepbx, people, service
from apps.calls.exchange import is_on
from apps.calls.models import PhoneCall
from apps.calls.schemas import (
    CallRead,
    CallUpdate,
    DialInput,
    Extension,
    LineInput,
    LineRead,
    LiveCall,
    Seat,
)
from apps.crud import PageParameters, apply, paginate, save
from apps.db.session import SessionDependency
from apps.errors import not_found
from apps.marketing.models import Lead
from apps.schemas import Page
from apps.types import CallDirection, CallState, PhoneService

# What the telephone service calls. The key in the address is its proof.
phone_hook = APIRouter(include_in_schema=False)


@phone_hook.post("/{hook_key}")
async def hear(hook_key: str, request: Request, session: SessionDependency) -> Response:
    """Also answers to what we do not need: after ten silences they stop calling."""
    line = await service.find_line(session, hook_key)
    if line is None:
        raise not_found("PhoneLine")
    form = {
        key: value
        for key, value in (await request.form()).items()
        if isinstance(value, str)
    }
    event = onlinepbx.read(form)
    if event is not None:
        await service.hear(session, line, event)
    return Response("ok", media_type="text/plain")


@phone_hook.get("/{hook_key}/who")
async def who(hook_key: str, session: SessionDependency) -> Response:
    """Our own exchange asks whom it has to ring."""
    line = await service.find_line(session, hook_key)
    if line is None:
        raise not_found("PhoneLine")
    names = await service.who_rings(session, line)
    return Response(names, media_type="text/plain")


# --- calls ----------------------------------------------------------------

calls = APIRouter(dependencies=[can(Permission.CALLS_READ)])
OwnedCall = Annotated[PhoneCall, owned(PhoneCall, "call_id", service.WITH_MEMBER)]


@calls.get("", response_model=Page[CallRead])
async def list_calls(
    tenant: TenantDependency,
    page: PageParameters,
    direction: CallDirection | None = None,
    state: CallState | None = None,
    needs_call_back: bool | None = None,
    membership_id: uuid.UUID | None = None,
    branch_id: uuid.UUID | None = None,
    student_id: uuid.UUID | None = None,
    lead_id: uuid.UUID | None = None,
    day_from: date | None = None,
    day_to: date | None = None,
):
    """The newest first. `q` is a part of the number or of a name.

    With `student_id` the calls of the parents are there too.
    """
    statement = tenant.select(PhoneCall).options(service.WITH_MEMBER)
    for column, value in (
        (PhoneCall.direction, direction),
        (PhoneCall.state, state),
        (PhoneCall.needs_call_back, needs_call_back),
        (PhoneCall.membership_id, membership_id),
    ):
        if value is not None:
            statement = statement.where(column == value)
    if branch_id is not None:
        # With those of people whom we do not know: anybody may call back.
        statement = statement.where(
            or_(PhoneCall.branch_id.is_(None), PhoneCall.branch_id == branch_id)
        )
    if student_id is not None:
        theirs = await people.numbers_of_student(tenant, student_id)
        statement = statement.where(theirs)
    if lead_id is not None:
        lead = await tenant.get(Lead, lead_id)
        statement = statement.where(PhoneCall.phone_number == lead.phone_number)
    if day_from is not None:
        statement = statement.where(PhoneCall.started_at >= clock.at(day_from))
    if day_to is not None:
        end = clock.at(day_to + clock.DAY)
        statement = statement.where(PhoneCall.started_at < end)
    if page.q:
        statement = statement.where(people.matches(tenant, page.q))
    result = await paginate(
        tenant.session, statement, page, PhoneCall.started_at.desc(), PhoneCall.id
    )
    return {**result, "items": await people.describe(tenant, result["items"])}


@calls.get("/live", response_model=list[LiveCall])
async def list_live_calls(tenant: TenantDependency):
    """On the telephone of this person right now. Asked every few seconds."""
    return await people.describe_live(tenant, await service.get_live(tenant))


@calls.get("/seat", response_model=Seat | None)
async def get_seat(tenant: TenantDependency, response: Response):
    """Nothing: the calls do not go through our own exchange, or not to this person."""
    response.headers["Cache-Control"] = "no-store"
    return await service.get_seat(tenant)


@calls.post("", status_code=status.HTTP_204_NO_CONTENT)
async def dial(data: DialInput, tenant: TenantDependency) -> None:
    """Their own telephone rings first. Then it calls the number."""
    await service.dial(tenant, data.phone_number)


@calls.patch("/{call_id}", response_model=CallRead)
async def update_call(call: OwnedCall, data: CallUpdate, tenant: TenantDependency):
    """`needs_call_back: false`: there is no need to call back any more."""
    apply(call, data)
    await save(tenant.session, call)
    return (await people.describe(tenant, [call]))[0]


@calls.get(
    "/{call_id}/recording",
    response_class=Response,
    responses={200: {"content": {"audio/mpeg": {}}}},
    dependencies=[can(Permission.CALLS_LISTEN)],
)
async def get_recording(call: OwnedCall, tenant: TenantDependency) -> Response:
    """It stays with the telephone service: here it only passes through."""
    content = await service.get_recording(tenant, call)
    headers = {"Cache-Control": "private, no-store"}
    return Response(content, media_type="audio/mpeg", headers=headers)


# --- the contract ---------------------------------------------------------

phone_line = APIRouter(dependencies=[can(Permission.SETTINGS_MANAGE)])


@phone_line.get("", response_model=LineRead | None)
async def get_line(tenant: TenantDependency):
    """Nothing: the centre has not connected its telephone."""
    return await service.describe_line(tenant)


@phone_line.get("/services", response_model=list[PhoneService])
async def get_services():
    """What can be connected on this server: our own exchange is not everywhere."""
    return [item for item in PhoneService if item is not PhoneService.OWN or is_on()]


@phone_line.put("", response_model=LineRead)
async def connect_line(data: LineInput, tenant: TenantDependency):
    """The key is tried at once. Afterwards enter `hook_url` in the cabinet."""
    await service.connect(tenant, data)
    return await service.describe_line(tenant)


@phone_line.delete("", status_code=status.HTTP_204_NO_CONTENT)
async def disconnect_line(tenant: TenantDependency) -> None:
    await service.disconnect(tenant)


@phone_line.put("/extensions", response_model=LineRead)
async def set_extensions(data: list[Extension], tenant: TenantDependency):
    """All of them: whoever is not in the list has none."""
    await service.set_extensions(tenant, data)
    return await service.describe_line(tenant)
