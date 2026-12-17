import uuid
from datetime import date
from decimal import Decimal
from enum import Enum
from typing import Annotated, Any

from pydantic import BaseModel, Field

from apps.payments.schemas import PaymentInput
from apps.schemas import Money, Price
from apps.student.schemas import StudentInput


class ImportKind(str, Enum):
    """In the order in which a new centre loads them: a group needs its teacher."""

    TEACHERS = "teachers"
    GROUPS = "groups"
    STUDENTS = "students"
    PAYMENTS = "payments"
    LEADS = "leads"


class StudentRow(StudentInput):
    """A student together with their groups and what is left on their account."""

    group_ids: list[uuid.UUID] = []
    joined_on: date | None = None
    price: Price | None = None
    balance: Annotated[Decimal, Field(max_digits=14, decimal_places=2)] | None = None


class PaymentRow(PaymentInput):
    paid_on: date


class RowError(BaseModel):
    row: int  # as Excel numbers them
    column: str | None  # as it is called in the file; null: the row as a whole
    value: str | None
    code: str  # an ErrorCode, or the name of a broken rule as in `FieldError`
    message: str
    details: dict[str, Any] = {}


class ImportResult(BaseModel):
    total: int  # rows in the file
    created: int  # 0 after a check, and if there is any error
    errors_total: int
    errors: list[RowError]  # the first of them
    ignored_columns: list[str]
    # To compare with the old table: paid, prepaid, debt.
    sums: dict[str, Money] = {}
