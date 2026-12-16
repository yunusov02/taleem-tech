import uuid
from datetime import date

from sqlalchemy.orm import joinedload
from sqlmodel import func, select

from apps import clock
from apps.auth.models import Membership
from apps.auth.tenancy import Tenant
from apps.branch.models import Branch
from apps.centre.service import check_custom_values
from apps.course.models import Course
from apps.crud import apply, save
from apps.errors import bad_request
from apps.marketing.models import Campaign, Lead, LeadStage, LeadStageChange
from apps.marketing.schemas import LeadInput, LeadUpdate, MoveInput
from apps.types import CustomFieldEntity, LeadStageKind

WITH_DETAILS = (
    joinedload(Lead.branch),
    joinedload(Lead.stage),
    joinedload(Lead.course),
    joinedload(Lead.assigned_to).joinedload(Membership.user),
)


async def get_stages(tenant: Tenant) -> list[LeadStage]:
    statement = select(LeadStage).order_by(LeadStage.position, LeadStage.created_at)
    return (await tenant.session.exec(statement)).all()


async def _check_references(tenant: Tenant, data: LeadInput | LeadUpdate) -> None:
    await tenant.check(
        (Branch, data.branch_id),
        (Course, data.course_id),
        (Campaign, data.campaign_id),
        (Membership, data.assigned_to_id),
    )


async def create_lead(tenant: Tenant, data: LeadInput) -> Lead:
    """A new lead starts in the first stage."""
    await _check_references(tenant, data)
    stages = await get_stages(tenant)
    lead = Lead(**data.model_dump(), stage_id=stages[0].id, created_by_id=tenant.id)
    lead.custom_values = await check_custom_values(
        tenant.session, CustomFieldEntity.LEAD, data.custom_values
    )
    await save(tenant.session, lead, commit=False)
    change = LeadStageChange(
        lead_id=lead.id, to_stage_id=lead.stage_id, created_by_id=tenant.id
    )
    await save(tenant.session, change)
    return lead


async def update_lead(tenant: Tenant, lead: Lead, data: LeadUpdate) -> None:
    await _check_references(tenant, data)
    apply(lead, data)
    if data.custom_values is not None:
        lead.custom_values = await check_custom_values(
            tenant.session, CustomFieldEntity.LEAD, data.custom_values
        )
    await save(tenant.session, lead)


async def move_lead(tenant: Tenant, lead_id: uuid.UUID, data: MoveInput) -> None:
    stage = await tenant.get(LeadStage, data.stage_id)
    is_lost = stage.kind is LeadStageKind.LOST
    if is_lost and data.lost_reason is None:
        raise bad_request("`lost_reason` is required")

    lead = await tenant.get(Lead, lead_id, lock=True)
    lead.lost_reason = data.lost_reason if is_lost else None
    lead.lost_comment = data.lost_comment if is_lost else None
    if lead.stage_id != stage.id:
        tenant.session.add(
            LeadStageChange(
                lead_id=lead.id,
                from_stage_id=lead.stage_id,
                to_stage_id=stage.id,
                created_by_id=tenant.id,
            )
        )
        lead.stage_id = stage.id
    await save(tenant.session, lead)


async def get_history(tenant: Tenant, lead: Lead) -> list[LeadStageChange]:
    statement = (
        select(LeadStageChange)
        .where(LeadStageChange.lead_id == lead.id)
        .order_by(LeadStageChange.created_at)
    )
    return (await tenant.session.exec(statement)).all()


async def get_funnel(
    tenant: Tenant,
    branch_id: uuid.UUID | None,
    day_from: date | None,
    day_to: date | None,
) -> list[dict]:
    """How far the leads that came in this period have got.

    A lead that skipped a stage counts as having passed it. "Lost" is not a step
    towards anything, so it is counted by itself.
    """
    conditions = [Lead.deleted_at.is_(None), *tenant.visible(Lead)]
    if branch_id is not None:
        conditions.append(Lead.branch_id == branch_id)
    if day_from is not None:
        conditions.append(Lead.created_at >= clock.at(day_from))
    if day_to is not None:
        conditions.append(Lead.created_at < clock.at(day_to + clock.DAY))

    furthest = (
        select(func.max(LeadStage.position).label("position"))
        .select_from(LeadStageChange)
        .join(Lead, Lead.id == LeadStageChange.lead_id)
        .join(LeadStage, LeadStage.id == LeadStageChange.to_stage_id)
        .where(LeadStage.kind != LeadStageKind.LOST, *conditions)
        .group_by(LeadStageChange.lead_id)
        .subquery()
    )
    by_position = dict(
        (
            await tenant.session.exec(
                select(furthest.c.position, func.count()).group_by(furthest.c.position)
            )
        ).all()
    )
    now = dict(
        (
            await tenant.session.exec(
                select(Lead.stage_id, func.count())
                .where(*conditions)
                .group_by(Lead.stage_id)
            )
        ).all()
    )
    rows = []
    for stage in await get_stages(tenant):
        here = now.get(stage.id, 0)
        reached = sum(n for pos, n in by_position.items() if pos >= stage.position)
        is_lost = stage.kind is LeadStageKind.LOST
        rows.append(
            {"stage": stage, "reached": here if is_lost else reached, "now": here}
        )
    return rows
