import uuid
from datetime import date

from sqlalchemy import or_
from sqlalchemy.orm import joinedload
from sqlmodel import func, select

from apps import clock
from apps.auth.models import Membership
from apps.auth.permissions import Permission
from apps.auth.tenancy import Tenant
from apps.branch.models import Branch
from apps.centre.service import check_custom_values
from apps.course.models import Course
from apps.crud import apply, one_at_a_time, save
from apps.enrollment.discounts import give_siblings
from apps.enrollment.schemas import EnrollmentInput
from apps.enrollment.service import enroll
from apps.errors import ApiError, ErrorCode, not_found
from apps.marketing.models import Campaign, Lead, LeadStage, LeadStageChange
from apps.marketing.schemas import (
    ConvertInput,
    LeadInput,
    LeadUpdate,
    MoveInput,
    StagesInput,
)
from apps.student.models import Guardian, Student, StudentGuardian
from apps.student.service import create_student
from apps.types import CustomFieldEntity, LeadStageKind

WITH_DETAILS = (
    joinedload(Lead.branch),
    joinedload(Lead.stage),
    joinedload(Lead.course),
    joinedload(Lead.campaign),
    joinedload(Lead.referred_by),
    joinedload(Lead.assigned_to).joinedload(Membership.user),
)


async def get_stages(tenant: Tenant) -> list[LeadStage]:
    statement = select(LeadStage).order_by(LeadStage.position, LeadStage.created_at)
    return (await tenant.session.exec(statement)).all()


async def set_stages(tenant: Tenant, data: StagesInput) -> None:
    """The whole board from left to right. Stages that are not listed are removed."""
    await one_at_a_time(tenant.session, "lead stages")
    old = {stage.id: stage for stage in await get_stages(tenant)}
    new = []
    for position, item in enumerate(data.stages):
        if item.id is None:
            stage = LeadStage(name=item.name, kind=item.kind, position=position)
            tenant.session.add(stage)
        elif (stage := old.pop(item.id, None)) is None:
            raise not_found("LeadStage")
        stage.name, stage.position = item.name, position
        new.append(stage)
    kinds = [stage.kind for stage in new]
    if kinds[0] is not LeadStageKind.OPEN or set(kinds) != set(LeadStageKind):
        raise ApiError(ErrorCode.STAGES_INCOMPLETE)
    for stage in old.values():
        here = select(Lead.id).where(Lead.stage_id == stage.id)
        if (await tenant.session.exec(here.limit(1))).first():
            raise ApiError(ErrorCode.STAGE_IN_USE, name=stage.name)
        stage.deleted_at = clock.now()
    await save(tenant.session)


async def _check_references(tenant: Tenant, data: LeadInput | LeadUpdate) -> None:
    await tenant.check(
        (Branch, data.branch_id),
        (Course, data.course_id),
        (Campaign, data.campaign_id),
        (Membership, data.assigned_to_id),
        (Student, data.referred_by_id),
    )


async def _check_phone(tenant: Tenant, phone_number: str) -> None:
    """In every branch, also in those this person does not see.

    Somebody who was lost or became a student may ask again.
    """
    statement = (
        select(Lead.id)
        .join(LeadStage, LeadStage.id == Lead.stage_id)
        .where(
            Lead.phone_number == phone_number,
            Lead.deleted_at.is_(None),
            LeadStage.kind == LeadStageKind.OPEN,
        )
        .order_by(Lead.created_at)
    )
    lead_id = (await tenant.session.exec(statement.limit(1))).first()
    if lead_id is not None:
        raise ApiError(ErrorCode.LEAD_EXISTS, lead_id=str(lead_id))


async def find_by_phone(tenant: Tenant, phone_number: str) -> dict:
    """Who has this phone number? For a warning while the form is being filled in."""
    leads = (
        tenant.select(Lead)
        .where(Lead.phone_number == phone_number)
        .options(*WITH_DETAILS)
        .order_by(Lead.created_at.desc())
    )
    found = {"leads": (await tenant.session.exec(leads.limit(10))).all()}
    found["students"] = []
    if tenant.can(Permission.STUDENTS_READ):
        children = (
            select(StudentGuardian.student_id)
            .join(Guardian, Guardian.id == StudentGuardian.guardian_id)
            .where(Guardian.phone_number == phone_number)
        )
        students = (
            tenant.select(Student)
            .where(or_(Student.phone_number == phone_number, Student.id.in_(children)))
            .options(joinedload(Student.branch))
            .order_by(Student.first_name, Student.id)
        )
        found["students"] = (await tenant.session.exec(students.limit(10))).all()
    return found


async def create_lead(tenant: Tenant, data: LeadInput, *, commit: bool = True) -> Lead:
    """A new lead starts in the first stage."""
    await _check_references(tenant, data)
    if not data.allow_duplicate:
        # A double click, or two people who answered the same call.
        await one_at_a_time(tenant.session, f"lead {data.phone_number}")
        await _check_phone(tenant, data.phone_number)
    stages = await get_stages(tenant)
    lead = Lead(
        **data.model_dump(exclude={"allow_duplicate"}),
        stage_id=stages[0].id,
        created_by_id=tenant.id,
    )
    lead.custom_values = await check_custom_values(
        tenant.session, CustomFieldEntity.LEAD, data.custom_values
    )
    await save(tenant.session, lead, commit=False)
    change = LeadStageChange(
        lead_id=lead.id, to_stage_id=lead.stage_id, created_by_id=tenant.id
    )
    await save(tenant.session, change, commit=commit)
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
        raise ApiError(ErrorCode.LOST_REASON_REQUIRED)

    lead = await tenant.get(Lead, lead_id, lock=True)
    lead.lost_reason = data.lost_reason if is_lost else None
    lead.lost_comment = data.lost_comment if is_lost else None
    _set_stage(tenant, lead, stage)
    await save(tenant.session, lead)


async def convert_lead(tenant: Tenant, lead_id: uuid.UUID, data: ConvertInput) -> None:
    """The lead becomes a student, or is joined to one. All of it, or nothing."""
    if data.group_id is not None:
        tenant.require(Permission.GROUPS_MANAGE)
    lead = await tenant.get(Lead, lead_id, lock=True)
    if lead.student_id is not None:
        raise ApiError(ErrorCode.LEAD_IS_STUDENT)

    if data.student is not None:
        if data.student.referred_by_id is None:
            data.student.referred_by_id = lead.referred_by_id
        student = await create_student(tenant, data.student, commit=False)
    else:
        student = await tenant.get(Student, data.student_id)
    if data.group_id is not None:
        place = EnrollmentInput(student_id=student.id, group_id=data.group_id)
        await enroll(tenant, place, commit=False)

    lead.student_id = student.id
    lead.lost_reason = lead.lost_comment = None
    for stage in await get_stages(tenant):
        if stage.kind is LeadStageKind.WON:
            _set_stage(tenant, lead, stage)
            break
    await save(tenant.session, lead)
    await give_siblings(tenant.session)


def _set_stage(tenant: Tenant, lead: Lead, stage: LeadStage) -> None:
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


async def get_board(tenant: Tenant, conditions: list, limit: int) -> list[dict]:
    """All columns at once, each with its newest leads."""
    in_stage = {"partition_by": Lead.stage_id}
    ranked = (
        tenant.select(Lead)
        .where(Lead.deleted_at.is_(None), *conditions)
        .with_only_columns(
            Lead.id,
            func.count().over(**in_stage).label("total"),
            func.row_number()
            .over(**in_stage, order_by=(Lead.created_at.desc(), Lead.id))
            .label("number"),
        )
        .subquery()
    )
    rows = await tenant.session.exec(
        select(Lead, ranked.c.total)
        .join(ranked, ranked.c.id == Lead.id)
        .where(ranked.c.number <= limit)
        .options(*WITH_DETAILS)
        .order_by(ranked.c.number)
    )
    columns = {
        stage.id: {"stage": stage, "total": 0, "leads": []}
        for stage in await get_stages(tenant)
    }
    for lead, total in rows:
        columns[lead.stage_id]["leads"].append(lead)
        columns[lead.stage_id]["total"] = total
    return list(columns.values())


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
