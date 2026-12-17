"""Forms that anybody can fill in: our landing page, and the pages of campaigns."""

from typing import Annotated

from fastapi import APIRouter, Path, Request, status

from apps.centre.models import Centre
from apps.db.redis import RedisError, attempts, count_attempt
from apps.db.session import Scope, SessionDependency, enter_centre
from apps.errors import ApiError, ErrorCode
from apps.marketing.campaigns import find_by_code, receive
from apps.marketing.models import Campaign
from apps.marketing.schemas import ApplicationInput, FormInput, FormRead
from apps.settings import settings

router = APIRouter()

# From one address. Phones of one mobile operator share an address, and an
# advertisement brings many of them at once.
PER_HOUR = 5
PER_HOUR_IN_CAMPAIGN = 30
Code = Annotated[str, Path(max_length=20)]


async def _slow_down(request: Request, form: str, limit: int) -> None:
    name = f"application:{form}:{request.client.host if request.client else ''}"
    try:
        if await attempts(name) >= limit:
            raise ApiError(ErrorCode.TOO_MANY_ATTEMPTS)
        await count_attempt(name, 60 * 60)
    except RedisError as error:
        raise ApiError(ErrorCode.SESSION_STORE_DOWN) from error


@router.post("", status_code=status.HTTP_204_NO_CONTENT)
async def apply_for_tizm(
    data: ApplicationInput, request: Request, session: SessionDependency
) -> None:
    """A centre that wants to work in Tizm: becomes a lead of our own centre.

    The answer is the same for a known number.
    """
    centre_id = settings.APPLICATIONS_CENTRE_ID
    if centre_id is None:
        raise ApiError(ErrorCode.APPLICATIONS_CLOSED)
    await _slow_down(request, "tizm", PER_HOUR)
    if data.website:
        return  # a robot: let it think that it has succeeded
    found = await find_by_code(session, data.campaign) if data.campaign else None
    await enter_centre(session, Scope(centre_id))
    await receive(
        session,
        name=data.name,
        phone_number=data.phone_number,
        notes="\n".join(filter(None, [data.centre_name, data.comment])),
        # A mark of somebody else's campaign says nothing here.
        campaign=found[0] if found and found[0].centre_id == centre_id else None,
    )


async def _open_form(session: SessionDependency, code: str) -> tuple[Campaign, Centre]:
    found = await find_by_code(session, code)
    if found is None:
        raise ApiError(ErrorCode.LINK_CLOSED)
    return found


@router.get("/{code}")
async def get_form(code: Code, session: SessionDependency) -> FormRead:
    """Whose form it is."""
    campaign, centre = await _open_form(session, code)
    return FormRead(
        centre=centre.name,
        phone=centre.phone,
        course=campaign.course.name if campaign.course else None,
    )


@router.post("/{code}", status_code=status.HTTP_204_NO_CONTENT)
async def apply_to_centre(
    code: Code, data: FormInput, request: Request, session: SessionDependency
) -> None:
    """Somebody who has followed the link of a campaign wants to study."""
    campaign, centre = await _open_form(session, code)
    await _slow_down(request, code, PER_HOUR_IN_CAMPAIGN)
    if data.website:
        return
    await enter_centre(session, Scope(centre.id))
    await receive(
        session,
        name=data.name,
        phone_number=data.phone_number,
        notes=data.comment,
        campaign=campaign,
    )
