import uuid
from decimal import Decimal

from sqlalchemy import CheckConstraint, Index
from sqlmodel import Field

from apps.db.basemodel import (
    MONEY,
    CentreOwned,
    SoftDelete,
    Table,
    choice,
    reference,
    related,
)
from apps.types import PriceType


class Course(Table, CentreOwned, SoftDelete, table=True):
    """Price and length are defaults that a new group copies."""

    __table_args__ = (
        CheckConstraint("price >= 0", name="price"),
        CheckConstraint("lessons_count > 0", name="lessons_count"),
    )

    name: str = Field(max_length=50, nullable=False)
    description: str | None = Field(default=None)
    level: str | None = Field(default=None, max_length=50)
    parent_id: uuid.UUID | None = reference("course.id", optional=True)

    price: Decimal = Field(default=Decimal(0), sa_type=MONEY, nullable=False)
    price_type: PriceType = Field(
        default=PriceType.MONTHLY, sa_type=choice(PriceType), nullable=False
    )
    duration_months: int | None = Field(default=None)
    lessons_count: int | None = Field(default=None)
    is_active: bool = Field(default=True, nullable=False)


class Curriculum(Table, CentreOwned, SoftDelete, table=True):
    """One topic of a course."""

    __table_args__ = (Index("ix_curriculum_order", "course_id", "position"),)

    course_id: uuid.UUID = reference("course.id", index=False)
    position: int = Field(nullable=False)
    name: str = Field(max_length=200, nullable=False)
    description: str | None = Field(default=None)

    course: Course = related()
