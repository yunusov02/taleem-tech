import uuid
from datetime import datetime
from typing import Any

from fastapi import APIRouter
from sqlmodel import select

from apps.audit.models import AuditLog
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
    roles: str
    action: AuditAction
    entity: str
    entity_id: uuid.UUID
    old: dict[str, Any]
    new: dict[str, Any]


@router.get(
    "", response_model=Page[AuditRead], dependencies=[can(Permission.AUDIT_READ)]
)
async def list_changes(
    tenant: TenantDependency,
    page: PageParameters,
    entity: str | None = None,
    entity_id: uuid.UUID | None = None,
    staff_id: uuid.UUID | None = None,
):
    """Who changed what, the newest first."""
    statement = select(AuditLog)
    if entity is not None:
        statement = statement.where(AuditLog.entity == entity)
    if entity_id is not None:
        statement = statement.where(AuditLog.entity_id == entity_id)
    if staff_id is not None:
        statement = statement.where(AuditLog.membership_id == staff_id)
    return await paginate(
        tenant.session, statement, page, AuditLog.created_at.desc(), AuditLog.id
    )
