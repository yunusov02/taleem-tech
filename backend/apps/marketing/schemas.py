import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import AwareDatetime, Field, model_validator

from apps.schemas import Input, Money, Output, Price, Reference, partial
from apps.student.schemas import StudentInput, StudentRead
from apps.types import (
    LeadSource,
    LeadStageKind,
    LeadTaskKind,
    LostReason,
    PhoneNumber,
)


class StageRead(Output):
    id: uuid.UUID
    name: str
    position: int
    kind: LeadStageKind


class StageInput(Input):
    id: uuid.UUID | None = None  # left out: a new stage
    name: str = Field(min_length=1, max_length=50)
    kind: LeadStageKind = LeadStageKind.OPEN  # of an existing stage it stays


class StagesInput(Input):
    stages: list[StageInput] = Field(min_length=3, max_length=20)


class ApplicationInput(Input):
    """From the landing page."""

    name: str = Field(min_length=2, max_length=100)
    phone_number: PhoneNumber
    centre_name: str = Field(min_length=2, max_length=100)
    comment: str | None = Field(default=None, max_length=1000)
    website: str = ""  # people do not see this field, robots fill it in
    campaign: str | None = Field(default=None, max_length=100)  # utm_campaign


class FormInput(Input):
    """From the page of a campaign."""

    name: str = Field(min_length=2, max_length=100)
    phone_number: PhoneNumber
    comment: str | None = Field(default=None, max_length=1000)
    website: str = ""


class FormRead(Output):
    """What a stranger may know."""

    centre: str
    phone: str | None
    course: str | None


class CampaignInput(Input):
    name: str = Field(min_length=2, max_length=100)
    source: LeadSource
    branch_id: uuid.UUID
    course_id: uuid.UUID | None = None
    budget: Price = Decimal(0)
    starts_on: date | None = None
    ends_on: date | None = None  # inclusive


CampaignUpdate = partial("CampaignUpdate", CampaignInput)


class CampaignRead(Output):
    id: uuid.UUID
    name: str
    source: LeadSource
    branch: Reference
    course: Reference | None
    budget: Money
    starts_on: date | None
    ends_on: date | None
    leads: int
    students: int  # those of them who have stayed
    form_link: str
    telegram_link: str | None  # empty: there is no bot
    site_link: str | None  # empty: the centre has not published its page


class LeadInput(Input):
    name: str | None = Field(default=None, max_length=200)
    phone_number: PhoneNumber
    notes: str | None = None
    source: LeadSource
    branch_id: uuid.UUID
    course_id: uuid.UUID | None = None
    campaign_id: uuid.UUID | None = None
    assigned_to_id: uuid.UUID | None = None  # staff
    referred_by_id: uuid.UUID | None = None  # the student who has told them about us
    custom_values: dict[str, Any] = {}
    # One phone number, another person: a parent asks about a second child.
    allow_duplicate: bool = False


# The stage changes only through /stage, so that the history is complete.
LeadUpdate = partial("LeadUpdate", LeadInput, exclude={"allow_duplicate"})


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
    campaign: Reference | None
    referred_by: Reference | None
    student_id: uuid.UUID | None
    lost_reason: LostReason | None
    lost_comment: str | None
    custom_values: dict[str, Any]
    created_at: datetime


class BoardColumn(Output):
    stage: StageRead
    total: int  # all leads of the stage; `leads` has only the newest
    leads: list[LeadRead]


class SamePhone(Output):
    leads: list[LeadRead]
    students: list[StudentRead]  # also by the phone number of a guardian


class ConvertInput(Input):
    """Either a new student, or one who is already here."""

    student: StudentInput | None = None
    student_id: uuid.UUID | None = None
    group_id: uuid.UUID | None = None  # enroll at once

    @model_validator(mode="after")
    def _one_student(self):
        if (self.student is None) == (self.student_id is None):
            raise ValueError("Send either `student` or `student_id`")
        return self


class TaskInput(Input):
    kind: Literal[LeadTaskKind.CALL, LeadTaskKind.MESSAGE, LeadTaskKind.MEETING]
    due_at: AwareDatetime
    note: str | None = None
    assigned_to_id: uuid.UUID | None = None  # whoever takes care of the lead


class _TaskChanges(Input):
    due_at: AwareDatetime
    assigned_to_id: uuid.UUID
    note: str | None = None
    is_done: bool
    result: str | None = None


TaskUpdate = partial("TaskUpdate", _TaskChanges)


class TrialInput(Input):
    lesson_id: uuid.UUID
    note: str | None = None
    assigned_to_id: uuid.UUID | None = None


class TaskLead(Output):
    id: uuid.UUID
    name: str | None
    phone_number: str


class TaskLesson(Output):
    id: uuid.UUID
    starts_at: datetime
    group: Reference
    is_off: bool  # cancelled or removed: agree on another lesson


class TaskRead(Output):
    id: uuid.UUID
    kind: LeadTaskKind
    due_at: datetime
    note: str | None
    done_at: datetime | None
    result: str | None
    lead: TaskLead
    assigned_to: Reference
    lesson: TaskLesson | None  # of a trial


class StageChangeRead(Output):
    from_stage_id: uuid.UUID | None
    to_stage_id: uuid.UUID
    created_by_id: uuid.UUID | None
    created_at: datetime


class FunnelRow(Output):
    stage: StageRead
    reached: int  # leads that have ever been in this stage or a later one
    now: int
