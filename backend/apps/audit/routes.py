import uuid
from datetime import date, datetime
from typing import Any

from fastapi import APIRouter
from sqlmodel import select

from apps import clock
from apps.audit.models import AuditLog
from apps.audit.service import with_names
from apps.auth.permissions import Permission
from apps.auth.tenancy import TenantDependency, can
from apps.crud import PageParameters, paginate
from apps.schemas import Output, Page
from apps.types import AuditAction

router = APIRouter()


class AuditRead(Output):
    id: uuid.UUID
    created_at: datetime
    membership_id: uuid.UUID | None  # staff
    staff_name: str | None  # nobody: the system itself
    roles: str
    action: AuditAction
    entity: str
    entity_id: uuid.UUID
    name: str | None
    old: dict[str, Any]
    new: dict[str, Any]
    names: dict[str, str]  # of the ids in `old` and `new`


@router.get(
    "", response_model=Page[AuditRead], dependencies=[can(Permission.AUDIT_READ)]
)
async def list_changes(
    tenant: TenantDependency,
    page: PageParameters,
    entity: str | None = None,
    entity_id: uuid.UUID | None = None,
    staff_id: uuid.UUID | None = None,
    day_from: date | None = None,
    day_to: date | None = None,
):
    """Who changed what, the newest first."""
    statement = select(AuditLog)
    if entity is not None:
        statement = statement.where(AuditLog.entity == entity)
    if entity_id is not None:
        statement = statement.where(AuditLog.entity_id == entity_id)
    if staff_id is not None:
        statement = statement.where(AuditLog.membership_id == staff_id)
    if day_from is not None:
        statement = statement.where(AuditLog.created_at >= clock.at(day_from))
    if day_to is not None:
        statement = statement.where(AuditLog.created_at < clock.at(day_to + clock.DAY))
    result = await paginate(
        tenant.session, statement, page, AuditLog.created_at.desc(), AuditLog.id
    )
    items = await with_names(tenant.session, result["items"])
    return {"items": items, "total": result["total"]}
