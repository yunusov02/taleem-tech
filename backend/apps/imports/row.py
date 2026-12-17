"""One row of a file that is being read. Remembers everything that is wrong with it."""

from collections.abc import Callable
from typing import Any, TypeVar

from pydantic import ValidationError

from apps.errors import ApiError, ErrorCode
from apps.imports import cells
from apps.imports.cells import CellError, Choices
from apps.imports.schemas import RowError
from apps.schemas import Input

T = TypeVar("T")
Model = TypeVar("Model", bound=Input)


class Row:
    def __init__(self, number: int, values: dict[str, Any], titles: dict[str, str]):
        self.number = number
        self._values = values
        self._titles = titles
        self._errors: dict[str | None, RowError] = {}

    @property
    def errors(self) -> list[RowError]:
        """From left to right, and then what is wrong with the row as a whole."""
        return [self._errors[k] for k in (*self._titles, None) if k in self._errors]

    def has(self, key: str) -> bool:
        return key in self._values

    # --- problems ---

    def problem(self, key: str | None, code: str, **details: Any) -> None:
        if key in self._errors:
            return  # the first problem of a cell is the cause of the others
        message = code
        if isinstance(code, ErrorCode):
            code, message = code.value, code.message.format(**details)
        value = self._values.get(key)
        self._errors[key] = RowError(
            row=self.number,
            column=None if key is None else self._titles[key],
            value=None if value is None else cells.text(value),
            code=code,
            message=message,
            details=details,
        )

    def refused(self, error: ApiError) -> None:
        """The row can be read, but the centre's own rules do not allow it."""
        self.problem(None, error.code, **error.details)

    # --- cells ---

    def read(self, key: str, reader: Callable[[Any], T]) -> T | None:
        if key not in self._values:
            return None
        try:
            return reader(self._values[key])
        except CellError as error:
            self.problem(key, error.code, **error.details)
        except (ValueError, OverflowError):
            self.problem(key, "wrong")
        return None

    def text(self, key: str) -> str | None:
        return self.read(key, cells.text)

    def choose(
        self,
        key: str,
        choices: Choices[T],
        prefer: Callable[[T], bool] | None = None,
    ) -> T | None:
        return self.read(key, lambda value: choices.find(value, prefer))

    def choose_many(
        self,
        key: str,
        choices: Choices[T],
        prefer: Callable[[T], bool] | None = None,
    ) -> list[T]:
        """Separated by `;`: a comma may be a part of a name."""

        def reader(value: Any) -> list[T]:
            names = [name for name in cells.text(value).split(";") if name.strip()]
            return list(dict.fromkeys(choices.find(name, prefer) for name in names))

        return self.read(key, reader) or []

    # --- the whole row ---

    def build(self, model: type[Model], values: dict[str, Any]) -> Model | None:
        """By the same schema that checks the forms. None if anything is wrong.

        A column has the name of the field that it fills in, and empty cells are left
        out, so that a required one is "missing".
        """
        given = {key: value for key, value in values.items() if value is not None}
        try:
            data = model.model_validate(given)
        except ValidationError as error:
            for broken in error.errors():
                self._broken(".".join(map(str, broken["loc"])), broken["type"])
            return None
        return None if self.errors else data

    def _broken(self, path: str, code: str) -> None:
        """`path` is "first_name", or "guardians.0.phone_number", or "times.1.room"."""
        name = path.rsplit(".", 1)[-1]
        key = next((key for key in (path, name) if key in self._titles), None)
        if name == "phone_number" and code != "missing":
            code = "phone"
        self.problem(key, code)
