"""Building blocks shared by the schemas of all modules."""

import uuid
from copy import copy
from decimal import Decimal
from typing import Annotated, Any, Generic, Optional, TypeVar, get_args

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    PlainSerializer,
    StringConstraints,
    create_model,
    field_validator,
)

Item = TypeVar("Item")


def _two_places(amount: Decimal) -> str:
    """An empty sum is "0.00" like every other amount, not "0"."""
    return f"{amount:.2f}"


# NUMERIC(14, 2) in the database.
Money = Annotated[
    Decimal,
    Field(max_digits=14, decimal_places=2),
    PlainSerializer(_two_places, return_type=str, when_used="json"),
]
Price = Annotated[Decimal, Field(ge=0, max_digits=14, decimal_places=2)]
PositiveMoney = Annotated[Decimal, Field(gt=0, max_digits=14, decimal_places=2)]


# Taken literally: a space at the end belongs to the password.
Password = Annotated[str, StringConstraints(strip_whitespace=False, max_length=200)]
NewPassword = Annotated[
    str, StringConstraints(strip_whitespace=False, min_length=8, max_length=72)
]  # bcrypt reads 72 bytes


class Input(BaseModel):
    """Request body. Unknown fields are an error, not silently ignored."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Output(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class Reference(Output):
    """Enough to show a link to another object."""

    id: uuid.UUID
    name: str


class Page(BaseModel, Generic[Item]):
    items: list[Item]
    total: int


def _reject_null(value: Any) -> Any:
    if value is None:
        raise ValueError("Leave the field out instead of sending null")
    return value


def partial(name: str, model: type[Input], *, exclude: set[str] = frozenset()) -> Any:
    """The PATCH version of a schema: every field may be left out.

    Null means "make it empty", so it is accepted only where the field can be empty.
    """
    fields, not_null = {}, []
    for key, info in model.model_fields.items():
        if key not in exclude:
            if type(None) not in get_args(info.annotation):
                not_null.append(key)
            info = copy(info)
            annotation = Optional[info.annotation]
            info.default, info.default_factory = None, None
            fields[key] = (annotation, info)
    # Runs only for fields that were sent: defaults are not validated.
    checks = (
        field_validator(*not_null, mode="before")(_reject_null) if not_null else None
    )
    return create_model(
        name,
        __base__=Input,
        __module__=model.__module__,
        __validators__={"reject_null": checks} if checks else {},
        **fields,
    )
