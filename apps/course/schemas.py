import uuid
from decimal import Decimal

from pydantic import Field

from apps.schemas import Input, Money, Output, Price, partial
from apps.types import PriceType


class CourseInput(Input):
    name: str = Field(min_length=1, max_length=50)
    description: str | None = None
    level: str | None = Field(default=None, max_length=50)
    parent_id: uuid.UUID | None = None
    price: Price = Decimal(0)
    price_type: PriceType = PriceType.MONTHLY
    duration_months: int | None = Field(default=None, gt=0)
    lessons_count: int | None = Field(default=None, gt=0)
    is_active: bool = True


CourseUpdate = partial("CourseUpdate", CourseInput)


class CourseRead(Output):
    id: uuid.UUID
    name: str
    description: str | None
    level: str | None
    parent_id: uuid.UUID | None
    price: Money
    price_type: PriceType
    duration_months: int | None
    lessons_count: int | None
    is_active: bool
