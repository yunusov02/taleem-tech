import uuid
from datetime import date, datetime, time

from pydantic import EmailStr, Field, field_validator, model_validator

from apps.schemas import (
    Input,
    Money,
    NewPassword,
    Output,
    PositiveMoney,
    Reference,
    partial,
)
from apps.types import AttendanceStatus, PhoneNumber, SalaryKind, Weekday


class _Job(Input):
    role_ids: list[uuid.UUID] = Field(min_length=1)
    # null: every branch of the centre.
    branch_ids: list[uuid.UUID] | None = None
    hired_on: date | None = None  # today


class StaffInput(_Job):
    """A new account together with the job."""

    first_name: str = Field(min_length=2, max_length=50)
    last_name: str = Field(min_length=2, max_length=50)
    phone_number: PhoneNumber
    username: str | None = Field(default=None, min_length=2, max_length=50)
    email: EmailStr | None = None
    # Not needed by those who log in with a code from Telegram.
    password: NewPassword | None = None


class ExistingStaffInput(_Job):
    """A job for somebody who already has an account, e.g. in another centre."""

    phone_number: PhoneNumber


class ImportedStaffInput(ExistingStaffInput):
    """A row of an Excel file: nobody writes passwords there."""

    first_name: str = Field(min_length=2, max_length=50)
    last_name: str = Field(min_length=2, max_length=50)


class _StaffChanges(StaffInput):
    is_active: bool
    left_on: date | None


StaffUpdate = partial("StaffUpdate", _StaffChanges, exclude={"password"})


class StaffPasswordInput(Input):
    password: NewPassword


class StaffRead(Output):
    id: uuid.UUID
    user_id: uuid.UUID
    first_name: str
    last_name: str
    phone_number: str
    username: str | None
    email: str | None
    roles: list[Reference]
    branch_ids: list[uuid.UUID] | None  # null: every branch
    is_active: bool
    hired_on: date
    left_on: date | None


class ColleagueRead(Output):
    """A name to choose from. Everything else about a person needs `staff.read`."""

    id: uuid.UUID
    name: str
    is_teacher: bool


class SalaryRuleInput(Input):
    kind: SalaryKind
    value: PositiveMoney  # money, or percent
    group_id: uuid.UUID | None = None
    valid_from: date | None = None  # today
    valid_to: date | None = None

    @model_validator(mode="after")
    def _at_most_everything(self):
        if (
            self.kind in (SalaryKind.PERCENT, SalaryKind.PERCENT_PAID)
            and self.value > 100
        ):
            raise ValueError("More than 100%")
        return self


class SalaryRuleUpdate(Input):
    valid_to: date | None = Field(description="The last day, inclusive")


class SalaryRuleRead(Output):
    id: uuid.UUID
    kind: SalaryKind
    value: Money
    group: Reference | None  # empty: all groups without a rule of their own
    valid_from: date
    valid_to: date | None


class WorkHoursRow(Input):
    weekday: Weekday
    start_time: time
    end_time: time

    @model_validator(mode="after")
    def _ends_later(self):
        if self.end_time <= self.start_time:
            raise ValueError("`end_time` must be later than `start_time`")
        return self


class WorkHoursInput(Input):
    """The whole week. Days that are left out are days off."""

    days: list[WorkHoursRow]

    @field_validator("days")
    @classmethod
    def _one_row_a_day(cls, days: list[WorkHoursRow]) -> list[WorkHoursRow]:
        if len({day.weekday for day in days}) != len(days):
            raise ValueError("A weekday is listed twice")
        return days


class WorkHoursRead(Output):
    weekday: Weekday
    start_time: time
    end_time: time


class StaffAttendanceInput(Input):
    status: AttendanceStatus
    check_in: time | None = None  # Tashkent time
    check_out: time | None = None
    note: str | None = None


class StaffAttendanceRead(Output):
    id: uuid.UUID
    staff_id: uuid.UUID = Field(validation_alias="membership_id")
    day: date
    status: AttendanceStatus
    check_in: datetime | None
    check_out: datetime | None
    note: str | None
