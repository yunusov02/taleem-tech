import uuid

from pydantic import Field, field_validator, model_validator

from apps.schemas import Input, Money, Output, partial
from apps.types import (
    CustomFieldEntity,
    CustomFieldType,
    DiscountKind,
    PhoneNumber,
    SiteColour,
)


class CentreInput(Input):
    name: str = Field(min_length=2, max_length=100)
    phone: PhoneNumber | None = None
    description: str | None = None
    colour: SiteColour = SiteColour.BLUE


CentreUpdate = partial("CentreUpdate", CentreInput)


class CentreRead(Output):
    id: uuid.UUID
    name: str
    phone: str | None
    description: str | None
    logo_url: str | None
    colour: SiteColour


class SettingsInput(Input):
    charge_absent_monthly: bool
    charge_absent_per_lesson: bool
    charge_excused: bool
    payment_due_day: int = Field(ge=1, le=28)
    default_discount_kind: DiscountKind
    freeze_debt_days: int | None = Field(ge=1, le=25)
    referral_bonus: Money = Field(ge=0)
    referral_welcome: Money = Field(ge=0)
    coins_per_lesson: int | None = Field(ge=0, le=1000)
    asks_home: bool
    uses_assistant: bool
    shares_figures: bool
    require_cash_shift: bool


SettingsUpdate = partial("SettingsUpdate", SettingsInput)


class SettingsRead(Output):
    charge_absent_monthly: bool
    charge_absent_per_lesson: bool
    charge_excused: bool
    payment_due_day: int
    default_discount_kind: DiscountKind
    freeze_debt_days: int | None
    referral_bonus: Money
    referral_welcome: Money
    coins_per_lesson: int | None
    asks_home: bool
    uses_assistant: bool
    shares_figures: bool
    require_cash_shift: bool


class CustomFieldInput(Input):
    entity: CustomFieldEntity
    key: str = Field(pattern=r"^[a-z][a-z0-9_]{0,49}$")
    label: str = Field(min_length=1, max_length=100)
    type: CustomFieldType
    options: list[str] = []
    is_required: bool = False
    position: int = 0

    @model_validator(mode="after")
    def _options_belong_to_select(self):
        if (self.type is CustomFieldType.SELECT) != bool(self.options):
            raise ValueError(
                "`options` are required for a select field and only for it"
            )
        return self


# The key and type are fixed: stored values depend on them.
CustomFieldUpdate = partial(
    "CustomFieldUpdate", CustomFieldInput, exclude={"entity", "key", "type"}
)


class CustomFieldRead(Output):
    id: uuid.UUID
    entity: CustomFieldEntity
    key: str
    label: str
    type: CustomFieldType
    options: list[str]
    is_required: bool
    position: int


class Owner(Input):
    """The director of a new centre."""

    first_name: str = Field(min_length=2, max_length=50)
    last_name: str = Field(min_length=2, max_length=50)
    phone_number: PhoneNumber
    username: str | None = Field(default=None, min_length=2, max_length=50)
    password: str = Field(min_length=8, max_length=72)  # bcrypt reads 72 bytes

    @field_validator("username", mode="before")
    @classmethod
    def _empty_is_missing(cls, value: str | None) -> str | None:
        return value or None
