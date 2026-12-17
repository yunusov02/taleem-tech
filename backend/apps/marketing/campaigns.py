"""Where leads come from: advertisements, their links, and people who follow them."""

import secrets
import uuid
from dataclasses import dataclass
from typing import Any

from sqlalchemy.orm import joinedload
from sqlmodel import func, select
from sqlmodel.ext.asyncio.session import AsyncSession

from apps.auth.tenancy import Tenant
from apps.branch.models import Branch
from apps.centre.models import Centre
from apps.course.models import Course
from apps.crud import PageParameters, apply, matches, one_at_a_time, paginate, save
from apps.errors import ApiError, ErrorCode
from apps.marketing.models import Campaign, Lead, LeadStage, LeadStageChange
from apps.marketing.schemas import CampaignInput, CampaignRead, CampaignUpdate
from apps.payments.referral import find_friend
from apps.settings import settings
from apps.site.models import Site
from apps.site.service import find_site, link_of
from apps.student.models import Student
from apps.types import LeadSource, LeadStageKind

# Easy to read aloud: without 0 and o, 1 and l.
ALPHABET = "abcdefghijkmnpqrstuvwxyz23456789"
LONGEST_NOTES = 5000


def new_code() -> str:
    return "".join(secrets.choice(ALPHABET) for _ in range(8))


def _with_numbers(tenant: Tenant) -> Any:
    came = (
        select(func.count())
        .select_from(Lead)
        .where(Lead.campaign_id == Campaign.id, Lead.deleted_at.is_(None))
        .correlate(Campaign)
    )
    stayed = came.join(LeadStage, LeadStage.id == Lead.stage_id).where(
        LeadStage.kind == LeadStageKind.WON
    )
    return tenant.select(
        Campaign,
        came.scalar_subquery().label("leads"),
        stayed.scalar_subquery().label("students"),
    ).options(joinedload(Campaign.branch), joinedload(Campaign.course))


def _read(
    centre: Centre, site: Site | None, campaign: Campaign, leads: int, students: int
) -> CampaignRead:
    code, bot = campaign.code, settings.TELEGRAM_BOT_NAME
    return CampaignRead.model_validate(
        {
            **campaign.model_dump(),
            "branch": campaign.branch,
            "course": campaign.course,
            "leads": leads,
            "students": students,
            "form_link": f"{centre.public_url}/a/{code}",
            "telegram_link": f"https://t.me/{bot}?start={code}" if bot else None,
            "site_link": f"{link_of(site, centre)}?from={code}" if site else None,
        }
    )


async def _published(tenant: Tenant) -> Site | None:
    site = await find_site(tenant.session)
    return site if site and site.is_published else None


async def list_campaigns(
    tenant: Tenant, page: PageParameters, branch_id: uuid.UUID | None
) -> dict[str, Any]:
    statement = _with_numbers(tenant).where(*matches(page.q, Campaign.name))
    if branch_id is not None:
        statement = statement.where(Campaign.branch_id == branch_id)
    result = await paginate(
        tenant.session, statement, page, Campaign.created_at.desc(), Campaign.id
    )
    site = await _published(tenant)
    return {
        **result,
        "items": [_read(tenant.centre, site, *row) for row in result["items"]],
    }


async def describe(tenant: Tenant, campaign_id: uuid.UUID) -> CampaignRead:
    statement = _with_numbers(tenant).where(Campaign.id == campaign_id)
    statement = statement.execution_options(populate_existing=True)
    found = (await tenant.session.exec(statement)).one()
    return _read(tenant.centre, await _published(tenant), *found)


def _check_days(campaign: Campaign) -> None:
    first, last = campaign.starts_on, campaign.ends_on
    if first and last and last < first:
        raise ApiError(ErrorCode.WRONG_DATES)


async def create_campaign(tenant: Tenant, data: CampaignInput) -> Campaign:
    await tenant.check((Branch, data.branch_id), (Course, data.course_id))
    campaign = Campaign(**data.model_dump(), code=new_code())
    _check_days(campaign)
    await save(tenant.session, campaign)
    return campaign


async def update_campaign(
    tenant: Tenant, campaign: Campaign, data: CampaignUpdate
) -> None:
    await tenant.check((Branch, data.branch_id), (Course, data.course_id))
    apply(campaign, data)
    _check_days(campaign)
    await save(tenant.session, campaign)


# --- people who follow a link ---------------------------------------------


@dataclass(frozen=True)
class Invitation:
    """What a link says: whose it is, and who has brought the person."""

    code: str
    centre: Centre
    campaign: Campaign | None = None
    friend: Student | None = None  # who learns here already

    @property
    def course(self) -> Course | None:
        return self.campaign.course if self.campaign else None


async def find_by_code(session: AsyncSession, code: str) -> Invitation | None:
    """The session is not bound to a centre: the code says which one it is."""
    if found := await find_friend(session, code):
        return Invitation(code, centre=found[1], friend=found[0])
    statement = (
        select(Campaign, Centre)
        .join(Centre, Centre.id == Campaign.centre_id)
        .where(Campaign.code == code, Centre.is_active)
        .options(joinedload(Campaign.course))
    )
    if found := (await session.exec(statement)).first():
        return Invitation(code, centre=found[1], campaign=found[0])
    return None


async def receive(
    session: AsyncSession,
    *,
    name: str | None,
    phone_number: str,
    notes: str | None = None,
    campaign: Campaign | None = None,
    friend: Student | None = None,
    branch_id: uuid.UUID | None = None,
    course_id: uuid.UUID | None = None,
    source: LeadSource = LeadSource.WEBSITE,
) -> Lead:
    """Somebody has left a phone number. The session is bound to the centre.

    If the office is already talking to this person, they stay one lead.
    """
    await one_at_a_time(session, f"lead {phone_number}")
    statement = (
        select(Lead)
        .join(LeadStage, LeadStage.id == Lead.stage_id)
        .where(Lead.phone_number == phone_number, LeadStage.kind == LeadStageKind.OPEN)
        .order_by(Lead.created_at)
    )
    known = (await session.exec(statement.limit(1))).first()
    if known is not None:
        old = known.notes or ""
        if notes and notes not in old and len(old) < LONGEST_NOTES:
            known.notes = "\n".join(filter(None, [old, notes]))
        await save(session, known)
        return known

    stages = select(LeadStage.id).order_by(LeadStage.position)
    stage_id = (await session.exec(stages.limit(1))).first()
    # What the person has chosen says more than where the advertisement belongs.
    if campaign is not None:
        source = campaign.source
        branch_id = branch_id or campaign.branch_id
        course_id = course_id or campaign.course_id
    elif friend is not None:
        source = LeadSource.REFERRAL
        branch_id = branch_id or friend.branch_id
    if branch_id is None:
        branches = select(Branch.id).order_by(Branch.created_at)
        branch_id = (await session.exec(branches.limit(1))).first()
    if branch_id is None or stage_id is None:
        raise ApiError(ErrorCode.APPLICATIONS_CLOSED)
    lead = Lead(
        name=name,
        phone_number=phone_number,
        notes=notes,
        source=source,
        campaign_id=campaign.id if campaign else None,
        course_id=course_id,
        referred_by_id=friend.id if friend else None,
        branch_id=branch_id,
        stage_id=stage_id,
    )
    await save(session, lead, commit=False)
    await save(session, LeadStageChange(lead_id=lead.id, to_stage_id=stage_id))
    return lead
