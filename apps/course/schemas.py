import uuid
from decimal import Decimal

from pydantic import Field, field_validator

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


class TopicInput(Input):
    id: uuid.UUID | None = None  # left out: a new topic
    name: str = Field(min_length=1, max_length=200)
    description: str | None = None


class TopicsInput(Input):
    topics: list[TopicInput] = Field(max_length=500)

    @field_validator("topics")
    @classmethod
    def _each_once(cls, topics: list[TopicInput]) -> list[TopicInput]:
        known = [topic.id for topic in topics if topic.id is not None]
        if len(set(known)) != len(known):
            raise ValueError("A topic is listed twice")
        return topics


class TopicRead(Output):
    id: uuid.UUID
    position: int
    name: str
    description: str | None
