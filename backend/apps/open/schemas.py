"""What other programs see. Never change a field here: somebody's program reads it. New
fields may be added, and they are the only difference between two days of version 1."""

import uuid
from datetime import date, datetime
from typing import Annotated, Any

from pydantic import AfterValidator, Field, field_validator

from apps.auth.permissions import Permission
from apps.outside import split_address
from apps.schemas import Input, Money, Output, Reference, partial
from apps.types import (
    AttendanceStatus,
    DeliveryState,
    EnrollmentStatus,
    Gender,
    GroupStatus,
    GuardianRelation,
    LeadSource,
    LeadStageKind,
    LeftReason,
    LessonStatus,
    PaymentKind,
    PaymentMethod,
    PaymentStatus,
    PhoneNumber,
    PriceType,
    StudentStatus,
    WebhookEvent,
    Weekday,
)

# --- the open API ---------------------------------------------------------


class OpenMe(Output):
    """Whose key this is, to see that it works."""

    centre: Reference
    key: str
    permissions: list[str]


class OpenBranch(Output):
    id: uuid.UUID
    name: str
    location: str | None


class OpenCourse(Output):
    id: uuid.UUID
    name: str
    description: str | None
    level: str | None
    price: Money
    price_type: PriceType
    duration_months: int | None
    lessons_count: int | None
    is_active: bool


class OpenTime(Output):
    weekday: Weekday
    start_time: str
    end_time: str
    room: str | None


class OpenGroup(Output):
    id: uuid.UUID
    name: str
    status: GroupStatus
    branch: Reference
    course: Reference
    teacher: str | None
    max_students: int | None
    students: int
    started_on: date | None
    ends_on: date | None
    price: Money
    price_type: PriceType
    times: list[OpenTime]


class OpenGuardian(Output):
    name: str
    phone_number: str
    relation: GuardianRelation
    is_primary: bool


class OpenEnrollment(Output):
    id: uuid.UUID
    student: Reference
    group: Reference
    status: EnrollmentStatus
    joined_on: date
    left_on: date | None
    left_reason: LeftReason | None


class OpenStudent(Output):
    id: uuid.UUID
    code: str
    first_name: str
    last_name: str
    phone_number: str | None
    birthday: date | None
    gender: Gender | None
    status: StudentStatus
    branch: Reference
    guardians: list[OpenGuardian]
    custom_values: dict[str, Any]
    # Below zero is a debt. Empty: the key may not see payments.
    balance: Money | None = None
    created_at: datetime
    updated_at: datetime | None


class OpenPayment(Output):
    id: uuid.UUID
    student: Reference
    branch: Reference
    kind: PaymentKind
    amount: Money
    method: PaymentMethod
    status: PaymentStatus
    comment: str | None
    paid_at: datetime
    cancelled_at: datetime | None


class OpenMark(Output):
    student: Reference
    status: AttendanceStatus
    grade: int | None


class OpenLesson(Output):
    id: uuid.UUID
    group: Reference
    status: LessonStatus
    starts_at: datetime
    ends_at: datetime
    room: str | None
    teacher: str | None
    topic: str | None
    # Empty: the key may not see students.
    attendance: list[OpenMark] | None = None


class OpenStage(Output):
    id: uuid.UUID
    name: str
    kind: LeadStageKind


class OpenLead(Output):
    id: uuid.UUID
    name: str | None
    phone_number: str
    notes: str | None
    source: LeadSource
    stage: OpenStage
    branch: Reference
    course: Reference | None
    student_id: uuid.UUID | None
    created_at: datetime
    updated_at: datetime | None


class OpenLeadInput(Input):
    """Somebody who is interested. A number that the office is already talking to stays
    one lead: the note is added to it."""

    name: str | None = Field(default=None, min_length=2, max_length=200)
    phone_number: PhoneNumber
    notes: str | None = Field(default=None, max_length=1000)
    source: LeadSource = LeadSource.WEBSITE
    branch_id: uuid.UUID | None = None  # empty: the first one
    course_id: uuid.UUID | None = None
    campaign_code: str | None = Field(default=None, max_length=20)


# --- how a centre manages it ----------------------------------------------

# What a key can be given. Nothing that is secret even inside of a centre.
FOR_KEYS = (
    Permission.GROUPS_READ,
    Permission.STUDENTS_READ,
    Permission.PAYMENTS_READ,
    Permission.LEADS_READ,
    Permission.LEADS_MANAGE,
)


def _once(values: list) -> list:
    return list(dict.fromkeys(values))


class ApiKeyInput(Input):
    name: str = Field(min_length=2, max_length=100)
    permissions: list[Permission] = Field(min_length=1)

    @field_validator("permissions")
    @classmethod
    def _are_for_keys(cls, permissions: list[Permission]) -> list[Permission]:
        for permission in permissions:
            if permission not in FOR_KEYS:
                raise ValueError(f"A key cannot have {permission.value}")
        return _once(permissions)


class ApiKeyRead(Output):
    id: uuid.UUID
    name: str
    starts_with: str
    permissions: list[str]
    created_at: datetime
    created_by: Reference | None
    used_at: datetime | None


class NewApiKey(Output):
    id: uuid.UUID
    key: str  # shown only now


def _plain(url: str) -> str:
    split_address(url)
    return url


def _news(events: list[WebhookEvent]) -> list[WebhookEvent]:
    if WebhookEvent.PING in events:
        raise ValueError("A test is sent by hand")
    return _once(events)


class WebhookInput(Input):
    # Checked by the type: `partial` does not take over the checks of a class.
    url: Annotated[str, AfterValidator(_plain)]
    events: Annotated[list[WebhookEvent], Field(min_length=1), AfterValidator(_news)]


class _WebhookChange(WebhookInput):
    is_active: bool


WebhookUpdate = partial("WebhookUpdate", _WebhookChange)


class WebhookRead(Output):
    id: uuid.UUID
    url: str
    events: list[WebhookEvent]
    is_active: bool
    failing_since: datetime | None
    created_at: datetime
    waiting: int


class WebhookSecret(Output):
    id: uuid.UUID
    secret: str  # shown only now


class DeliveryRead(Output):
    id: uuid.UUID
    event: WebhookEvent
    state: DeliveryState
    tries: int
    answer: str | None
    created_at: datetime
    tried_at: datetime | None
    next_try_at: datetime
    body: str | None
