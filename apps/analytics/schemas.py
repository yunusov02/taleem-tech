import uuid
from datetime import date, datetime
from decimal import Decimal

from pydantic import Field

from apps.schemas import Input, Output, Reference
from apps.types import LeadSource, RiskReason

# --- advertising ----------------------------------------------------------


class Brought(Output):
    leads: int
    trials: int
    students: int
    received: Decimal  # from these students, until today


class SourceResult(Brought):
    source: LeadSource


class CampaignResult(Brought):
    id: uuid.UUID
    name: str
    source: LeadSource
    branch: Reference
    spent: Decimal
    per_lead: Decimal | None
    per_student: Decimal | None
    roi_percent: int | None  # 0: it has brought as much as it has cost


class AdvertisingTotal(Output):
    spent: Decimal  # the cash book, category "marketing"
    newcomers: int
    per_student: Decimal | None  # CAC
    lifetime: Decimal | None  # LTV
    times: Decimal | None  # LTV / CAC


class Marketing(Output):
    total: AdvertisingTotal
    campaigns: list[CampaignResult]
    sources: list[SourceResult]


# --- how long students stay -----------------------------------------------


class StudentMonth(Output):
    month: date
    studying: int  # on its last day
    came: int
    left: int


class Cohort(Output):
    month: date
    students: int
    stayed: list[int]  # at the end of the same month, of the next one, and so on


class StudentValue(Output):
    per_month: Decimal | None
    left_percent: Decimal | None  # in a month
    stays_months: Decimal | None
    lifetime: Decimal | None


class StudentAnalysis(Output):
    months: list[StudentMonth]
    cohorts: list[Cohort]
    value: StudentValue


# --- forecast -------------------------------------------------------------


class ThisMonth(Output):
    month: date
    earned: Decimal
    expected: Decimal
    received: Decimal


class NextMonth(Output):
    month: date
    if_nothing_changes: Decimal
    expected: Decimal
    to_receive: Decimal | None
    students: int


class Usual(Output):
    """Of the last whole months. Zero months: the centre is new."""

    months: int
    came: Decimal | None
    left: Decimal | None
    paid_percent: int | None


class PastMonth(Output):
    month: date
    earned: Decimal
    received: Decimal


class Forecast(Output):
    students: int
    this_month: ThisMonth
    next_month: NextMonth
    usual: Usual
    history: list[PastMonth]


# --- who may leave --------------------------------------------------------


class ContactInput(Input):
    note: str = Field(min_length=2, max_length=500)
    quiet_days: int = Field(default=14, ge=1, le=90)


class ContactRead(Output):
    id: uuid.UUID
    note: str
    created_at: datetime
    created_by: Reference | None


class Reason(Output):
    reason: RiskReason
    value: Decimal  # percent, days, lessons or money: the reason says what


class RiskyStudent(Output):
    student: Reference
    phone: str | None
    groups: list[str]
    points: int
    is_high: bool
    is_quiet: bool
    reasons: list[Reason]
    contact: ContactRead | None


class Risks(Output):
    studying: int
    high: int
    medium: int
    quiet: int
    students: list[RiskyStudent]
