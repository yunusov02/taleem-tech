"""One call from the first ring to the note about it.

The service tells about a call in pieces, repeats a piece when our answer is lost, and
the pieces may come in any order. So each of them only adds what it knows, and a call
that is over stays over.
"""

import logging
import uuid
from collections.abc import Awaitable
from datetime import timedelta
from secrets import token_urlsafe

from sqlalchemy.orm import joinedload
from sqlmodel import func, or_, select, update
from sqlmodel.ext.asyncio.session import AsyncSession

from apps import clock
from apps.auth.models import Membership
from apps.auth.tenancy import Tenant
from apps.calls import exchange, onlinepbx
from apps.calls.models import PhoneCall, PhoneLine
from apps.calls.onlinepbx import Event, Refused, Silent, Step
from apps.calls.people import is_known
from apps.calls.schemas import Extension, LineInput
from apps.crud import one_at_a_time, save
from apps.db.session import Scope, enter_centre
from apps.errors import ApiError, ErrorCode
from apps.marketing.campaigns import receive
from apps.settings import settings
from apps.types import CallDirection, CallState, LeadSource, PhoneService

log = logging.getLogger(__name__)

OVER = (CallState.DONE, CallState.MISSED)
WITH_MEMBER = joinedload(PhoneCall.member).joinedload(Membership.user)
# The last word about a call can be lost. Then it does not ring for ever.
RINGS_FOR = timedelta(minutes=3)
TALKS_FOR = timedelta(hours=2)
STAYS_FOR = timedelta(minutes=2)  # on the screen, to write down what was said


# --- what the telephone service tells -------------------------------------


async def find_line(session: AsyncSession, hook_key: str) -> PhoneLine | None:
    """Whoever knows the key is the service."""
    statement = select(PhoneLine).where(PhoneLine.hook_key == hook_key)
    return (await session.exec(statement)).first()


async def hear(session: AsyncSession, line: PhoneLine, event: Event) -> None:
    await enter_centre(session, Scope(line.centre_id))
    await one_at_a_time(session, f"call {event.call_id}")
    statement = select(PhoneCall).where(PhoneCall.external_id == event.call_id)
    call = (await session.exec(statement)).first()
    is_new = call is None
    if call is None:
        call = PhoneCall(
            external_id=event.call_id,
            direction=event.direction,
            phone_number=event.phone_number,
            started_at=clock.now() - timedelta(seconds=event.whole_seconds),
        )
    was_over = call.state in OVER
    await _add(session, call, event)
    is_lead = False
    if is_new and call.phone_number is not None:
        known, call.branch_id = await is_known(session, call.phone_number)
        # Not for a number of a service such as 1170, and not for those whom we call.
        is_whole = call.phone_number.startswith("+")
        is_theirs = call.direction is CallDirection.IN
        is_lead = not known and is_whole and is_theirs and line.makes_leads
    await save(session, call, commit=False)
    if call.state in OVER and not was_over:
        await _settle(session, call)
    if is_lead:
        await _make_lead(session, call)
    await save(session, call)


async def _add(session: AsyncSession, call: PhoneCall, event: Event) -> None:
    now = clock.now()
    call.phone_number = call.phone_number or event.phone_number
    if event.extension and event.step is Step.RINGING:
        # A new list: a change inside of the old one is not noticed.
        call.extensions = sorted({*call.extensions, event.extension})
    # Whoever has picked it up last: it may be given to a colleague. Who was only
    # called and did not answer has not talked.
    is_ours = event.direction is CallDirection.OUT
    is_first = call.membership_id is None and (event.talk_seconds > 0 or is_ours)
    if event.extension and (event.step is Step.ANSWERED or is_first):
        call.membership_id = await _whose(session, event.extension)

    if event.step is Step.ANSWERED and call.state is CallState.RINGING:
        call.state, call.answered_at = CallState.TALKING, now
    elif event.step is Step.ENDED and call.state is not CallState.DONE:
        call.ended_at = call.ended_at or now
        call.talk_seconds = event.talk_seconds
        call.is_recorded = event.is_recorded
        call.state = CallState.DONE if event.talk_seconds else CallState.MISSED
    elif event.step is Step.MISSED and call.state not in OVER:
        call.ended_at, call.state = now, CallState.MISSED


async def _whose(session: AsyncSession, extension: str) -> uuid.UUID | None:
    statement = select(Membership.id).where(Membership.extension == extension)
    return (await session.exec(statement)).first()


async def _settle(session: AsyncSession, call: PhoneCall) -> None:
    """One number waits for one call, however often it has tried."""
    if call.phone_number is None:
        return
    is_missed = call.state is CallState.MISSED
    if is_missed and call.direction is CallDirection.OUT:
        return  # they did not answer, so they still wait
    others = (
        update(PhoneCall)
        .where(PhoneCall.phone_number == call.phone_number, PhoneCall.needs_call_back)
        .values(needs_call_back=False)
    )
    await session.exec(others)
    call.needs_call_back = is_missed


async def _make_lead(session: AsyncSession, call: PhoneCall) -> None:
    try:
        lead = await receive(
            session,
            name=None,
            phone_number=call.phone_number,
            source=LeadSource.PHONE_CALL,
        )
    except ApiError as error:  # no branch or no stage yet: the call is kept anyway
        log.warning("No lead for a call: %s", error.code.name)
    else:
        call.branch_id = lead.branch_id


# --- our own exchange -----------------------------------------------------


async def _seated(session: AsyncSession) -> list[Membership]:
    """Who has an inner number and works here."""
    statement = (
        select(Membership)
        .where(Membership.extension.is_not(None), Membership.is_active)
        .order_by(Membership.extension)
    )
    return list((await session.exec(statement)).all())


async def who_rings(session: AsyncSession, line: PhoneLine) -> str:
    await enter_centre(session, Scope(line.centre_id))
    if line.service is not PhoneService.OWN:
        return ""
    return exchange.who_rings(line, await _seated(session))


async def get_seat(tenant: Tenant) -> dict | None:
    line = await get_line(tenant.session)
    member = tenant.membership
    if line is None or line.service is not PhoneService.OWN or not exchange.is_on():
        return None
    if member.extension is None:
        return None

    def place(place: exchange.Place) -> dict[str, str]:
        return {
            "login": exchange.login_of(line, member, place),
            "password": exchange.password_of(line, member, place),
        }

    address = settings.PHONE_ADDRESS
    return {
        "web": place(exchange.Place.WEB),
        "desk": place(exchange.Place.DESK) if address else None,
        "address": address,
    }


async def retell(session: AsyncSession) -> None:
    """From time to time: somebody has left, or the exchange has lost its memory."""
    line = await get_line(session)
    if line is None or line.service is not PhoneService.OWN:
        return
    members = await _seated(session)
    try:
        await exchange.tell(line, members)
    except (Refused, Silent) as error:
        log.warning("The exchange does not listen: %s", error)


# --- the contract ---------------------------------------------------------


async def get_line(session: AsyncSession) -> PhoneLine | None:
    """Of the centre that the session is bound to."""
    return (await session.exec(select(PhoneLine))).first()


async def describe_line(tenant: Tenant) -> dict | None:
    line = await get_line(tenant.session)
    if line is None:
        return None
    members = (
        select(Membership)
        .where(Membership.extension.is_not(None))
        .options(joinedload(Membership.user))
        .order_by(Membership.extension)
    )
    last = await tenant.session.scalar(select(func.max(PhoneCall.created_at)))
    is_own, hook = line.service is PhoneService.OWN, f"phone-hook/{line.hook_key}"
    return {
        **line.model_dump(),
        "hook_url": None if is_own else f"{settings.PUBLIC_URL}/api/v1/{hook}",
        "is_working": await _is_working(line) if is_own else None,
        "last_call_at": last,
        "extensions": [
            {"member": member, "extension": member.extension}
            for member in await tenant.session.exec(members)
        ],
    }


async def _is_working(line: PhoneLine) -> bool | None:
    try:
        return await exchange.state_of(line) == "Registered"
    except Silent:
        return None


async def connect(tenant: Tenant, data: LineInput) -> None:
    """The key is tried at once: later nobody would know why nothing works."""
    if data.service is PhoneService.OWN:
        await _connect_own(tenant, data)
        return
    line = await get_line(tenant.session)
    was_own = line is not None and line.service is PhoneService.OWN
    is_same = line is not None and line.domain == data.domain and not was_own
    if data.secret is None and not is_same:
        raise ApiError(ErrorCode.PHONE_LINE_REFUSED)
    if data.secret is not None:
        await _ask(tenant, onlinepbx.sign_in(data.domain, data.secret))
    if line is None:
        line = PhoneLine(
            domain=data.domain, secret=data.secret, hook_key=token_urlsafe(32)
        )
    if was_own:
        await _ask(tenant, exchange.forget(line))
    line.service, line.login, line.phone_number = data.service, None, None
    line.domain, line.makes_leads = data.domain, data.makes_leads
    line.secret = data.secret or line.secret
    await save(tenant.session, line)
    await onlinepbx.forget_key(line)


async def _connect_own(tenant: Tenant, data: LineInput) -> None:
    if not exchange.is_on():
        raise ApiError(ErrorCode.PHONE_LINE_OFF)
    line = await get_line(tenant.session)
    was_own = line is not None and line.service is PhoneService.OWN
    is_same = was_own and (line.domain, line.login) == (data.domain, data.login)
    if data.secret is None and not is_same:
        raise ApiError(ErrorCode.PHONE_LINE_REFUSED)
    members = await _seated(tenant.session)
    # A line of its own to try with: what works now is not touched if this does not.
    tried = PhoneLine(
        centre_id=tenant.membership.centre_id,
        service=PhoneService.OWN,
        domain=data.domain,
        login=data.login,
        phone_number=data.phone_number,
        secret=data.secret or line.secret,
        hook_key=line.hook_key if was_own else token_urlsafe(32),
        makes_leads=data.makes_leads,
    )
    if data.secret is not None:
        await _ask(tenant, _try(tried))
    if line is None:
        line = tried
    for name in (*LineInput.model_fields, "hook_key"):
        setattr(line, name, getattr(tried, name))
    await save(tenant.session, line)
    await _ask(tenant, exchange.tell(line, members))


async def _try(line: PhoneLine) -> None:
    await exchange.must_be_outside(line.domain)
    await exchange.tell(line, [])
    try:
        await exchange.check(line)
    finally:
        await exchange.forget(line)


async def disconnect(tenant: Tenant) -> None:
    """The history stays. A new contract gets a new address."""
    line = await get_line(tenant.session)
    if line is None:
        return
    if line.service is PhoneService.OWN:
        await _ask(tenant, exchange.forget(line))
    await onlinepbx.forget_key(line)
    await _take_extensions(tenant)
    await tenant.session.delete(line)
    await tenant.session.commit()


async def _take_extensions(tenant: Tenant) -> dict[uuid.UUID, Membership]:
    statement = select(Membership).where(Membership.extension.is_not(None))
    members = (await tenant.session.exec(statement)).all()
    for member in members:
        member.extension = None
    # Two people may change places: first everybody gives theirs back.
    await save(tenant.session, *members, commit=False)
    return {member.id: member for member in members}


async def set_extensions(tenant: Tenant, data: list[Extension]) -> None:
    line = await get_line(tenant.session)
    if line is None:
        raise ApiError(ErrorCode.PHONE_LINE_OFF)
    known = await _take_extensions(tenant)
    members = []
    for row in data:
        member = known.get(row.membership_id) or await tenant.get(
            Membership, row.membership_id
        )
        member.extension = row.extension
        members.append(member)
    await save(tenant.session, *members)
    if line.service is PhoneService.OWN:
        await _ask(tenant, exchange.tell(line, await _seated(tenant.session)))


# --- what we ask the telephone service ------------------------------------


async def _ask[T](tenant: Tenant, request: Awaitable[T]) -> T:
    """It may take seconds: meanwhile the connection to the database is for others."""
    await tenant.session.commit()
    try:
        return await request
    except Refused as error:
        log.warning("The telephone service has refused: %s", error)
        raise ApiError(ErrorCode.PHONE_LINE_REFUSED) from None
    except Silent as error:
        log.warning("The telephone service is silent: %s", error)
        raise ApiError(ErrorCode.PHONE_LINE_SILENT) from None


async def dial(tenant: Tenant, phone_number: str) -> None:
    """The call itself comes back as an event."""
    line = await get_line(tenant.session)
    if line is None:
        raise ApiError(ErrorCode.PHONE_LINE_OFF)
    extension = tenant.membership.extension
    if extension is None:
        raise ApiError(ErrorCode.NO_EXTENSION)
    if line.service is PhoneService.OWN:
        raise ApiError(ErrorCode.CALLS_FROM_BROWSER)
    await _ask(tenant, onlinepbx.call(line, extension, phone_number))


async def get_recording(tenant: Tenant, call: PhoneCall) -> bytes:
    line = await get_line(tenant.session)
    if line is None:
        raise ApiError(ErrorCode.PHONE_LINE_OFF)
    if not call.is_recorded:
        raise ApiError(ErrorCode.NO_RECORDING)
    content = await _ask(tenant, onlinepbx.record(line, call.external_id))
    if not content:
        raise ApiError(ErrorCode.NO_RECORDING)
    return content


async def get_live(tenant: Tenant) -> list[PhoneCall]:
    """Calls on the telephone of this person, and the one that has just ended."""
    extension = tenant.membership.extension
    if extension is None:
        return []
    now = clock.now()
    is_on = or_(
        (PhoneCall.state == CallState.RINGING)
        & (PhoneCall.started_at > now - RINGS_FOR),
        PhoneCall.state == CallState.TALKING,
        (PhoneCall.state == CallState.DONE)
        & (PhoneCall.ended_at > now - STAYS_FOR)
        & PhoneCall.note.is_(None),  # written down: there is nothing left to do
    )
    # While it rings nobody has it yet. Without a list of telephones: everybody's.
    for_me = or_(
        PhoneCall.membership_id == tenant.id,
        PhoneCall.membership_id.is_(None)
        & (PhoneCall.state == CallState.RINGING)
        & or_(
            PhoneCall.extensions.contains([extension]),
            PhoneCall.extensions == [],
        ),
    )
    statement = (
        tenant.select(PhoneCall)
        .where(PhoneCall.started_at > now - TALKS_FOR, is_on, for_me)
        .options(WITH_MEMBER)
        .order_by(PhoneCall.started_at.desc())
        .limit(3)
    )
    return list((await tenant.session.exec(statement)).all())
