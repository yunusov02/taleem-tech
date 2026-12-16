import uuid
from datetime import date
from decimal import Decimal

from sqlalchemy import CheckConstraint, Index, text
from sqlmodel import Field

from apps import clock
from apps.db.basemodel import (
    MONEY,
    CentreOwned,
    SoftDelete,
    Table,
    choice,
    reference,
    related,
)
from apps.group.models import Group
from apps.student.models import Student
from apps.types import DiscountKind, EnrollmentStatus, LeftReason


class Enrollment(Table, CentreOwned, SoftDelete, table=True):
    """One stay of a student in a group. Coming back later is a new row."""

    __table_args__ = (
        Index(
            "uq_enrollment_current",
            "student_id",
            "group_id",
            unique=True,
            postgresql_where=text(
                "deleted_at IS NULL AND status IN ('active', 'frozen')"
            ),
        ),
        CheckConstraint("left_on >= joined_on", name="dates"),
        CheckConstraint("price >= 0", name="price"),
    )

    student_id: uuid.UUID = reference("student.id")
    group_id: uuid.UUID = reference("groups.id")
    status: EnrollmentStatus = Field(
        default=EnrollmentStatus.ACTIVE,
        sa_type=choice(EnrollmentStatus),
        nullable=False,
    )

    joined_on: date = Field(default_factory=clock.today, nullable=False)
    left_on: date | None = Field(default=None)  # the last day, inclusive
    left_reason: LeftReason | None = Field(default=None, sa_type=choice(LeftReason))
    left_comment: str | None = Field(default=None)

    # The group they came from, when they were moved.
    transferred_from_id: uuid.UUID | None = reference("enrollment.id", optional=True)

    # Agreed with this student. Empty: the price of the group.
    price: Decimal | None = Field(default=None, sa_type=MONEY)
    created_by_id: uuid.UUID | None = reference("membership.id", optional=True)

    student: Student = related()
    group: Group = related()
    discounts: list["Discount"] = related(
        back_populates="enrollment",
        order_by="Discount.valid_from",
        primaryjoin="and_(Enrollment.id == Discount.enrollment_id, "
        "Discount.deleted_at.is_(None))",
    )


class Discount(Table, CentreOwned, SoftDelete, table=True):
    """Taken off the price. Several discounts add up."""

    __table_args__ = (
        CheckConstraint("value > 0", name="value"),
        CheckConstraint("kind <> 'percent' OR value <= 100", name="percent"),
        CheckConstraint("valid_to >= valid_from", name="dates"),
    )

    enrollment_id: uuid.UUID = reference("enrollment.id")
    kind: DiscountKind = Field(sa_type=choice(DiscountKind), nullable=False)
    value: Decimal = Field(sa_type=MONEY, nullable=False)
    valid_from: date = Field(default_factory=clock.today, nullable=False)
    valid_to: date | None = Field(default=None)  # the last day, inclusive
    reason: str | None = Field(default=None)
    created_by_id: uuid.UUID | None = reference("membership.id", optional=True)

    enrollment: Enrollment = related(back_populates="discounts")
