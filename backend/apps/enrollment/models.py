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
from apps.types import (
    DiscountKind,
    DiscountReason,
    EnrollmentStatus,
    FreezeReason,
    LeftReason,
)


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
    freezes: list["Freeze"] = related(
        back_populates="enrollment",
        order_by="Freeze.starts_on",
        primaryjoin="and_(Enrollment.id == Freeze.enrollment_id, "
        "Freeze.deleted_at.is_(None))",
    )

    @property
    def freeze(self) -> "Freeze | None":
        """The present one, or the next."""
        today = clock.today()
        for freeze in self.freezes:
            if freeze.ends_on is None or freeze.ends_on >= today:
                return freeze
        return None


class Freeze(Table, CentreOwned, SoftDelete, table=True):
    """Days without lessons and without charges. The place in the group is kept."""

    __tablename__ = "enrollment_freeze"
    __table_args__ = (CheckConstraint("ends_on >= starts_on", name="dates"),)

    enrollment_id: uuid.UUID = reference("enrollment.id")
    starts_on: date = Field(nullable=False)
    ends_on: date | None = Field(default=None)  # the last day, inclusive
    reason: FreezeReason = Field(sa_type=choice(FreezeReason), nullable=False)
    comment: str | None = Field(default=None)
    created_by_id: uuid.UUID | None = reference("membership.id", optional=True)

    enrollment: Enrollment = related(back_populates="freezes")


class DiscountRule(Table, CentreOwned, SoftDelete, table=True):
    """What the centre has promised to everybody who fits. See rules.py."""

    __tablename__ = "discount_rule"
    __table_args__ = (
        CheckConstraint("value > 0", name="value"),
        CheckConstraint("kind <> 'percent' OR value <= 100", name="percent"),
        CheckConstraint("ends_on >= starts_on", name="dates"),
        CheckConstraint("months > 0", name="months"),
        CheckConstraint("max_uses > 0", name="max_uses"),
        CheckConstraint("(reason = 'promo') = (code IS NOT NULL)", name="code"),
        CheckConstraint(
            "reason <> 'prepayment' OR months IS NOT NULL", name="prepaid_months"
        ),
        Index(
            "uq_discount_rule_code",
            "centre_id",
            "code",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
        ),
        Index(
            "uq_discount_rule_sibling",
            "centre_id",
            unique=True,
            postgresql_where=text("deleted_at IS NULL AND reason = 'sibling'"),
        ),
    )

    reason: DiscountReason = Field(sa_type=choice(DiscountReason), nullable=False)
    name: str = Field(max_length=100, nullable=False)  # the family reads it too
    kind: DiscountKind = Field(sa_type=choice(DiscountKind), nullable=False)
    value: Decimal = Field(sa_type=MONEY, nullable=False)
    is_active: bool = Field(default=True, nullable=False)
    starts_on: date = Field(default_factory=clock.today, nullable=False)

    # Siblings: does the child who came first get it too?
    for_everyone: bool = Field(default=False, nullable=False)
    # Paid ahead for so many months. A promo code: lasts so long, empty for always.
    months: int | None = Field(default=None)
    # Promo codes only. Capital letters.
    code: str | None = Field(default=None, max_length=30)
    ends_on: date | None = Field(default=None)  # the last day to use it
    max_uses: int | None = Field(default=None)  # so many students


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

    # Where it comes from, if nobody gave it by hand.
    rule_id: uuid.UUID | None = reference("discount_rule.id", optional=True)
    payment_id: uuid.UUID | None = reference("payment.id", optional=True)
    # A person took it away: the rule must not bring it back.
    ended_by_id: uuid.UUID | None = reference("membership.id", optional=True)

    enrollment: Enrollment = related(back_populates="discounts")
