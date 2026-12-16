"""The form on the landing page: a centre that wants to work in Tizm."""

from fastapi import APIRouter, Request, status
from sqlmodel import select

from apps.branch.models import Branch
from apps.crud import save
from apps.db.redis import RedisError, attempts, count_attempt
from apps.db.session import Scope, SessionDependency, enter_centre
from apps.errors import ApiError, ErrorCode
from apps.marketing.models import Lead, LeadStage, LeadStageChange
from apps.marketing.schemas import ApplicationInput
from apps.settings import settings
from apps.types import LeadSource

router = APIRouter()

PER_HOUR = 5  # from one address


@router.post("", status_code=status.HTTP_204_NO_CONTENT)
async def apply(
    data: ApplicationInput, request: Request, session: SessionDependency
) -> None:
    """Becomes a lead of our own centre. The answer is the same for a known number."""
    if settings.APPLICATIONS_CENTRE_ID is None:
        raise ApiError(ErrorCode.APPLICATIONS_CLOSED)
    name = f"application:{request.client.host if request.client else ''}"
    try:
        if await attempts(name) >= PER_HOUR:
            raise ApiError(ErrorCode.TOO_MANY_ATTEMPTS)
        await count_attempt(name, 60 * 60)
    except RedisError as error:
        raise ApiError(ErrorCode.SESSION_STORE_DOWN) from error
    if data.website:
        return  # a robot: let it think that it has succeeded

    await enter_centre(session, Scope(settings.APPLICATIONS_CENTRE_ID))
    branches = select(Branch.id).order_by(Branch.created_at)
    stages = select(LeadStage.id).order_by(LeadStage.position)
    branch_id = (await session.exec(branches.limit(1))).first()
    stage_id = (await session.exec(stages.limit(1))).first()
    if branch_id is None or stage_id is None:
        raise ApiError(ErrorCode.APPLICATIONS_CLOSED)
    lead = Lead(
        name=data.name,
        phone_number=data.phone_number,
        notes="\n".join(filter(None, [data.centre_name, data.comment])),
        source=LeadSource.WEBSITE,
        branch_id=branch_id,
        stage_id=stage_id,
    )
    await save(session, lead, commit=False)
    await save(session, LeadStageChange(lead_id=lead.id, to_stage_id=stage_id))
