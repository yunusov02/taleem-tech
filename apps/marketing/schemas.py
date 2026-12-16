import uuid
from datetime import datetime
from typing import Any

from pydantic import Field

from apps.schemas import Input, Output, Reference, partial
from apps.types import LeadSource, LeadStageKind, LostReason, PhoneNumber


class StageRead(Output):
    id: uuid.UUID
    name: str
    position: int
    kind: LeadStageKind


class LeadInput(Input):
    name: str | None = Field(default=None, max_length=200)
    phone_number: PhoneNumber
    notes: str | None = None
    source: LeadSource
    branch_id: uuid.UUID
    course_id: uuid.UUID | None = None
    campaign_id: uuid.UUID | None = None
    assigned_to_id: uuid.UUID | None = None  # staff
    custom_values: dict[str, Any] = {}


# The stage changes only through /stage, so that the history is complete.
LeadUpdate = partial("LeadUpdate", LeadInput)


class MoveInput(Input):
    stage_id: uuid.UUID
    # Required for a stage of the kind "lost".
    lost_reason: LostReason | None = None
    lost_comment: str | None = None


class LeadRead(Output):
    id: uuid.UUID
    name: str | None
    phone_number: str
    notes: str | None
    source: LeadSource
    branch: Reference
    stage: StageRead
    course: Reference | None
    assigned_to: Reference | None
    campaign_id: uuid.UUID | None
    student_id: uuid.UUID | None
    lost_reason: LostReason | None
    lost_comment: str | None
    custom_values: dict[str, Any]
    created_at: datetime


class StageChangeRead(Output):
    from_stage_id: uuid.UUID | None
    to_stage_id: uuid.UUID
    created_by_id: uuid.UUID | None
    created_at: datetime


class FunnelRow(Output):
    stage: StageRead
    reached: int  # leads that have ever been in this stage or a later one
    now: int
