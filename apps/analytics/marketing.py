"""What advertising has cost and what it has brought.

`campaigns` are followed to the end: all their leads and all the money these people
have paid until today, whatever the period is. `sources` are about the leads that came
in the period. `total` sets what was spent on advertising (the cash book) against the
students who began in the same days.
"""

import uuid
from datetime import date
from decimal import Decimal
from typing import Any

from sqlalchemy import case, or_
from sqlalchemy.orm import joinedload
from sqlmodel import func, select

from apps import clock
from apps.analytics.students import get_lifetime
from apps.auth.tenancy import Tenant
from apps.enrollment.models import Enrollment
from apps.finance.models import CashEntry
from apps.finance.report import in_branch
from apps.marketing.models import Campaign, Lead, LeadTask
from apps.payments.billing import ZERO, round_money
from apps.payments.models import Payment
from apps.types import CashCategory, LeadTaskKind, PaymentKind, PaymentStatus


def _brought(by: Any, tenant: Tenant, *conditions: Any) -> Any:
    """Leads, trial lessons, students and their money, for each value of `by`."""
    tried = (
        select(LeadTask.id)
        .where(
            LeadTask.lead_id == Lead.id,
            LeadTask.kind == LeadTaskKind.TRIAL,
            LeadTask.deleted_at.is_(None),
        )
        .exists()
    )
    paid = (
        select(
            Payment.student_id,
            func.sum(
                case(
                    (Payment.kind == PaymentKind.REFUND, -Payment.amount),
                    else_=Payment.amount,
                )
            ).label("amount"),
        )
        .where(Payment.status == PaymentStatus.APPROVED)
        .group_by(Payment.student_id)
        .subquery("paid")
    )
    # One student may have been two leads: the first one has brought them.
    first = (
        select(Lead.id)
        .where(Lead.student_id.is_not(None), Lead.deleted_at.is_(None))
        .distinct(Lead.student_id)
        .order_by(Lead.student_id, Lead.created_at, Lead.id)
        .subquery("first")
    )
    return (
        select(
            by,
            func.count(Lead.id),
            func.count(case((tried, 1))),
            func.count(first.c.id),
            func.coalesce(
                func.sum(case((first.c.id.is_not(None), paid.c.amount))), ZERO
            ),
        )
        .select_from(Lead)
        .outerjoin(first, first.c.id == Lead.id)
        .outerjoin(paid, paid.c.student_id == Lead.student_id)
        .where(Lead.deleted_at.is_(None), *tenant.visible(Lead), *conditions)
        .group_by(by)
    )


def _numbers(row: Any, spent: Decimal | None = None) -> dict[str, Any]:
    leads, trials, students, received = row or (0, 0, 0, ZERO)
    numbers = {
        "leads": leads,
        "trials": trials,
        "students": students,
        "received": received,
    }
    if spent is not None:
        numbers |= {
            "spent": spent,
            "per_lead": round_money(spent / leads) if spent and leads else None,
            "per_student": (
                round_money(spent / students) if spent and students else None
            ),
            "roi_percent": round((received - spent) * 100 / spent) if spent else None,
        }
    return numbers


async def get_marketing(
    tenant: Tenant, first: date, last: date, branch_id: uuid.UUID | None
) -> dict[str, Any]:
    tenant = await in_branch(tenant, branch_id)
    session = tenant.session
    start, end = clock.at(first), clock.at(last + clock.DAY)
    in_period = (Lead.created_at >= start, Lead.created_at < end)

    with_leads = select(Lead.campaign_id).where(
        Lead.campaign_id.is_not(None), Lead.deleted_at.is_(None), *in_period
    )
    ran = or_(
        Campaign.id.in_(with_leads),
        Campaign.starts_on.between(first, last),
        (Campaign.starts_on < first) & (Campaign.ends_on >= first),
    )
    campaigns = (
        await session.exec(
            tenant.select(Campaign)
            .where(ran)
            .options(joinedload(Campaign.branch))
            .order_by(Campaign.created_at.desc())
            .limit(100)
        )
    ).all()
    ids = [campaign.id for campaign in campaigns]
    brought = {
        row[0]: row[1:]
        for row in await session.exec(
            _brought(Lead.campaign_id, tenant, Lead.campaign_id.in_(ids))
        )
    }
    return {
        "campaigns": [
            {
                "id": campaign.id,
                "name": campaign.name,
                "source": campaign.source,
                "branch": campaign.branch,
                **_numbers(brought.get(campaign.id), campaign.budget),
            }
            for campaign in campaigns
        ],
        "sources": await count_sources(tenant, first, last),
        "total": await _total(tenant, first, last, await get_lifetime(tenant)),
    }


async def count_sources(tenant: Tenant, first: date, last: date) -> list[dict]:
    statement = _brought(
        Lead.source,
        tenant,
        Lead.created_at >= clock.at(first),
        Lead.created_at < clock.at(last + clock.DAY),
    )
    rows = [
        {"source": row[0], **_numbers(row[1:])}
        for row in await tenant.session.exec(statement)
    ]
    rows.sort(key=lambda row: (-row["students"], -row["leads"], row["source"].value))
    return rows


async def _total(
    tenant: Tenant, first: date, last: date, lifetime: Decimal | None
) -> dict[str, Any]:
    """Newcomers are counted whatever has brought them: advertising works for all."""
    spent = select(func.coalesce(-func.sum(CashEntry.amount), ZERO)).where(
        CashEntry.category == CashCategory.MARKETING,
        CashEntry.occurred_at >= clock.at(first),
        CashEntry.occurred_at < clock.at(last + clock.DAY),
        *tenant.visible(CashEntry),
    )
    began = (
        select(func.min(Enrollment.joined_on).label("day"))
        .where(Enrollment.deleted_at.is_(None), *tenant.visible(Enrollment))
        .group_by(Enrollment.student_id)
        .subquery("began")
    )
    newcomers = (
        select(func.count()).select_from(began).where(began.c.day.between(first, last))
    )
    amount, people = (
        await tenant.session.execute(
            select(spent.scalar_subquery(), newcomers.scalar_subquery())
        )
    ).one()
    cost = round_money(amount / people) if amount and people else None
    return {
        "spent": amount,
        "newcomers": people,
        "per_student": cost,
        "lifetime": lifetime,
        "times": round(lifetime / cost, 1) if lifetime and cost else None,
    }
