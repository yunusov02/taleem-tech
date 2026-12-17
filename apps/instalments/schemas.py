from datetime import date, datetime
from itertools import pairwise

from pydantic import Field, model_validator

from apps import clock
from apps.schemas import Input, Money, Output, PositiveMoney
from apps.types import InstalmentState

MOST_PARTS = 24
MOST_MONTHS = 24


class InstalmentInput(Input):
    due_on: date
    amount: PositiveMoney


class PlanInput(Input):
    parts: list[InstalmentInput] = Field(min_length=1, max_length=MOST_PARTS)
    note: str | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def _has_an_order(self):
        days = [part.due_on for part in self.parts]
        if any(later <= earlier for earlier, later in pairwise(days)):
            raise ValueError("Each part has a later day than the one before")
        today = clock.today()
        if days[0] < today or days[-1] > clock.months_later(today, MOST_MONTHS):
            raise ValueError("The days are from today up to two years ahead")
        return self


class InstalmentRead(Output):
    due_on: date
    amount: Money
    paid: Money


class PlanBrief(Output):
    """For lists: is it kept, and what comes next."""

    state: InstalmentState
    late: Money  # should have been paid before today
    next_on: date | None
    next_amount: Money | None  # what is left of that part


class FamilyPlan(PlanBrief):
    amount: Money
    parts: list[InstalmentRead]


class PlanRead(FamilyPlan):
    note: str | None  # for the people of the centre
    created_at: datetime
