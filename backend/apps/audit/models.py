import uuid
from typing import Any

from sqlalchemy import Index
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field

from apps.db.basemodel import CentreOwned, Table, choice, reference
from apps.types import AuditAction


class AuditLog(Table, CentreOwned, table=True):
    """Who changed what. The database rejects any change to existing rows."""

    __tablename__ = "audit_log"
    __table_args__ = (
        Index("ix_audit_log_entity", "entity", "entity_id", "created_at"),
        Index("ix_audit_log_centre_created", "centre_id", "created_at"),
    )

    membership_id: uuid.UUID | None = reference("membership.id", optional=True)
    roles: str = Field(default="", nullable=False)  # the roles used at that moment

    action: AuditAction = Field(sa_type=choice(AuditAction), nullable=False)
    entity: str = Field(max_length=50, nullable=False)  # table name
    entity_id: uuid.UUID = Field(nullable=False)

    old: dict[str, Any] = Field(default_factory=dict, sa_type=JSONB, nullable=False)
    new: dict[str, Any] = Field(default_factory=dict, sa_type=JSONB, nullable=False)
