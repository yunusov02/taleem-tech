import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated

from pydantic import Field, model_validator

from apps.schemas import Input, Output, Reference, partial
from apps.types import KpiMetric, LeaveKind, LeaveStatus

# --- papers ---------------------------------------------------------------


class DocumentFields(Input):
    name: str = Field(min_length=2, max_length=100)
    number: str | None = Field(default=None, max_length=50)
    expires_on: date | None = None
    note: str | None = Field(default=None, max_length=300)


class DocumentInput(DocumentFields):
    staff_id: uuid.UUID


DocumentUpdate = partial("DocumentUpdate", DocumentFields)


class DocumentRead(Output):
    id: uuid.UUID
    member: Reference
    name: str
    number: str | None
    expires_on: date | None
    note: str | None


# --- days off -------------------------------------------------------------


class LeaveFields(Input):
    kind: LeaveKind
    starts_on: date
    ends_on: date  # inclusive
    reason: str | None = Field(default=None, max_length=300)

    @model_validator(mode="after")
    def _reasonable(self):
        if not 0 <= (self.ends_on - self.starts_on).days < 370:
            raise ValueError("`ends_on` must be within a year after `starts_on`")
        return self


class LeaveInput(LeaveFields):
    staff_id: uuid.UUID


class LeaveAnswer(Input):
    is_approved: bool
    answer: str | None = Field(default=None, max_length=300)


class SubstituteInput(Input):
    staff_id: uuid.UUID


class LeaveRead(Output):
    id: uuid.UUID
    member: Reference
    kind: LeaveKind
    starts_on: date
    ends_on: date
    reason: str | None
    status: LeaveStatus
    answer: str | None
    created_at: datetime
    lessons: int  # of theirs in these days that nobody else has taken


class SubstituteResult(Output):
    taken: int
    left: int  # the substitute is busy at that time


# --- visits to lessons ----------------------------------------------------

Score = Annotated[int, Field(ge=1, le=5)]


class ObservationScores(Input):
    """What to look at. All of them, so that averages can be compared."""

    preparation: Score
    explanation: Score
    engagement: Score  # everybody works, not only the best ones
    atmosphere: Score
    timing: Score
    result: Score  # they can do what they could not before


class ObservationFields(Input):
    scores: ObservationScores
    good: str | None = Field(default=None, max_length=2000)
    advice: str | None = Field(default=None, max_length=2000)


class ObservationInput(ObservationFields):
    lesson_id: uuid.UUID


ObservationUpdate = partial("ObservationUpdate", ObservationFields)


class ObservedLesson(Output):
    id: uuid.UUID
    group: Reference
    starts_at: datetime


class ObservationRead(Output):
    id: uuid.UUID
    lesson: ObservedLesson
    member: Reference
    observer: Reference
    scores: dict[str, int]
    average: Decimal
    good: str | None
    advice: str | None
    created_at: datetime


# --- what has come of the work --------------------------------------------


class PersonKpi(Output):
    staff: Reference
    values: dict[KpiMetric, Decimal]  # without what there was nothing to count from
    met: int  # goals that have been reached
    goals: int  # goals that could be


class KpiRead(Output):
    month: date
    goals: dict[KpiMetric, Decimal]
    people: list[PersonKpi]


class GoalsInput(Input):
    """All goals: those that are left out are no goals any more."""

    goals: dict[KpiMetric, Annotated[Decimal, Field(gt=0, le=1000)]]

    @model_validator(mode="after")
    def _possible(self):
        for metric, goal in self.goals.items():
            highest = {KpiMetric.LESSONS: 1000, KpiMetric.OBSERVATION: 5}
            if goal > highest.get(metric, 100):
                raise ValueError(f"Nobody can reach {goal} in `{metric.value}`")
        return self


# --- the own page of everybody --------------------------------------------


class MyWork(Output):
    kpi: KpiRead
    leaves: list[LeaveRead]
    documents: list[DocumentRead]
    observations: list[ObservationRead]
