import uuid
from decimal import Decimal

from sqlalchemy import CheckConstraint, Index, LargeBinary, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import Field

from apps.db.basemodel import MONEY, CentreOwned, SoftDelete, Table, choice
from apps.settings import settings
from apps.types import CustomFieldEntity, CustomFieldType, DiscountKind, SiteColour


class Centre(Table, SoftDelete, table=True):
    name: str = Field(max_length=100, nullable=False)
    phone: str | None = Field(default=None, max_length=20)
    description: str | None = Field(default=None)
    is_active: bool = Field(default=True, nullable=False)
    logo_id: uuid.UUID | None = Field(default=None)  # a row of centre_logo
    # Of the buttons and the menu. The public page has a colour of its own.
    colour: SiteColour = Field(
        default=SiteColour.BLUE, sa_type=choice(SiteColour), nullable=False
    )
    # Its own address while it works: apps/brand.
    domain: str | None = Field(default=None, max_length=253, unique=True)

    def __str__(self) -> str:
        return self.name

    @property
    def logo_url(self) -> str | None:
        """Another logo has another address, so browsers may keep it forever."""
        return f"/api/v1/logos/{self.logo_id}" if self.logo_id else None

    @property
    def public_url(self) -> str:
        """For links that people outside of the centre get."""
        return f"https://{self.domain}" if self.domain else settings.PUBLIC_URL


class CentreLogo(Table, CentreOwned, table=True):
    """Apart from the centre: the centre is read with every request."""

    __tablename__ = "centre_logo"
    __table_args__ = (Index("uq_centre_logo_centre", "centre_id", unique=True),)

    media_type: str = Field(max_length=20, nullable=False)
    content: bytes = Field(sa_type=LargeBinary, nullable=False)


class CentreSettings(SoftDelete, table=True):
    """Rules that differ between centres. One row per centre."""

    __tablename__ = "centre_settings"
    __table_args__ = (
        CheckConstraint("payment_due_day BETWEEN 1 AND 28", name="payment_due_day"),
        # Fewer than in the shortest month: the next payment day starts anew.
        CheckConstraint("freeze_debt_days BETWEEN 1 AND 25", name="freeze_debt_days"),
        CheckConstraint(
            "referral_bonus >= 0 AND referral_welcome >= 0", name="referral"
        ),
        CheckConstraint("coins_per_lesson BETWEEN 0 AND 1000", name="coins_per_lesson"),
    )

    centre_id: uuid.UUID = Field(foreign_key="centre.id", primary_key=True)

    # Is a missed lesson charged? Depends on what the price is paid for.
    charge_absent_monthly: bool = Field(default=True, nullable=False)  # and per course
    charge_absent_per_lesson: bool = Field(default=False, nullable=False)
    charge_excused: bool = Field(default=False, nullable=False)

    payment_due_day: int = Field(default=5, nullable=False)
    default_discount_kind: DiscountKind = Field(
        default=DiscountKind.PERCENT, sa_type=choice(DiscountKind), nullable=False
    )
    # So many days after the payment day a debtor's places are frozen. Empty: never.
    freeze_debt_days: int | None = Field(default=None)
    # For a student who brings a friend, and for the friend. Zero: nothing is given.
    referral_bonus: Decimal = Field(default=Decimal(0), sa_type=MONEY, nullable=False)
    referral_welcome: Decimal = Field(default=Decimal(0), sa_type=MONEY, nullable=False)
    # For coming to a lesson in time. Empty: the centre does not use coins at all.
    coins_per_lesson: int | None = Field(default=None)
    # Parents may send from Telegram where the student lives: apps/homes.
    asks_home: bool = Field(default=False, nullable=False)
    # Names and numbers of the centre may be shown to an AI: apps/assistant.
    uses_assistant: bool = Field(default=False, nullable=False)
    # They are counted into what is usual, and the centre sees it: analytics/compare.py.
    shares_figures: bool = Field(default=False, nullable=False)
    # Cash can be taken only while a cash shift is open.
    require_cash_shift: bool = Field(default=False, nullable=False)

    @property
    def id(self) -> uuid.UUID:
        """The log of changes leaves out rows without it."""
        return self.centre_id


class CustomField(Table, CentreOwned, SoftDelete, table=True):
    """An extra field of a centre. Values are stored in `custom_values` by `key`."""

    __tablename__ = "custom_field"
    __table_args__ = (
        Index(
            "uq_custom_field_key",
            "centre_id",
            "entity",
            "key",
            unique=True,
            postgresql_where=text("deleted_at IS NULL"),
        ),
    )

    entity: CustomFieldEntity = Field(sa_type=choice(CustomFieldEntity), nullable=False)
    key: str = Field(max_length=50, nullable=False)
    label: str = Field(max_length=100, nullable=False)
    type: CustomFieldType = Field(sa_type=choice(CustomFieldType), nullable=False)
    options: list[str] = Field(default_factory=list, sa_type=JSONB, nullable=False)
    is_required: bool = Field(default=False, nullable=False)
    position: int = Field(default=0, nullable=False)
