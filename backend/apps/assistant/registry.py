"""What an AI may ask Tizm, and how each question is answered and written down.

There is one list of tools for the chat in Tizm and for other programs (MCP). They only
read. A tool works in the name of a person: it needs the same permission as the page
with the same numbers, and shows the same branches and groups.
"""

import inspect
import json
import logging
import time
import uuid
from collections.abc import Awaitable, Callable, Iterator
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from enum import Enum
from typing import Any

from pydantic import BaseModel, ValidationError

from apps import clock
from apps.assistant.models import AssistantCall
from apps.auth.permissions import Permission
from apps.auth.tenancy import Tenant
from apps.crud import save
from apps.errors import ApiError
from apps.schemas import Input
from apps.types import AssistantSource

logger = logging.getLogger(__name__)


class ToolError(Exception):
    """Something the AI can put right itself: a wrong name, an unclear question."""


class Arguments(Input):
    """Of a tool. The descriptions are read by the AI."""


Run = Callable[[Tenant, Any], Awaitable[dict[str, Any]]]


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    arguments: type[Arguments]
    permissions: tuple[Permission, ...]  # all of them
    run: Run
    schema: dict[str, Any] = field(hash=False)

    def is_for(self, tenant: Tenant) -> bool:
        return all(tenant.can(permission) for permission in self.permissions)


TOOLS: dict[str, Tool] = {}


def tool(*permissions: Permission) -> Callable[[Run], Run]:
    """The name, the arguments and the description are those of the function."""

    def add(run: Run) -> Run:
        arguments = inspect.signature(run).parameters["args"].annotation
        TOOLS[run.__name__] = Tool(
            name=run.__name__,
            description=inspect.cleandoc(run.__doc__ or ""),
            arguments=arguments,
            permissions=permissions,
            run=run,
            schema=_schema(arguments),
        )
        return run

    return add


def _schema(arguments: type[Arguments]) -> dict[str, Any]:
    """As short as it can be: it is sent with every question.

    "A text or null" becomes "a text that may be left out".
    """
    whole = arguments.model_json_schema()
    named = whole.get("$defs", {})
    properties = {}
    for name, value in whole.get("properties", {}).items():
        kinds = [kind for kind in value.get("anyOf", []) if kind != {"type": "null"}]
        if len(kinds) == 1:
            value = {**value, **kinds[0]}
        if reference := value.pop("$ref", None):
            value = {**named[reference.split("/")[-1]], **value}
        told = {
            key: value[key]
            for key in ("type", "format", "enum", "minimum", "maximum", "maxLength")
            if key in value
        }
        if value.get("default") is not None:
            told["default"] = value["default"]
        if "description" in value:
            told["description"] = value["description"]
        properties[name] = told
    return {
        "type": "object",
        "properties": properties,
        "required": whole.get("required", []),
        "additionalProperties": False,
    }


def tools_for(tenant: Tenant) -> list[Tool]:
    """Always in the same order: clients keep the list in a cache."""
    return [tool for tool in TOOLS.values() if tool.is_for(tenant)]


# --- what is told ---------------------------------------------------------


def plain(value: Any) -> Any:
    """Names, numbers and dates of Tashkent, without what only a program needs."""
    match value:
        case BaseModel():
            return plain(
                {name: getattr(value, name) for name in value.model_fields_set}
            )
        case dict():
            told = {
                (key.value if isinstance(key, Enum) else key): item
                for key, item in value.items()
            }
            if told.keys() == {"id", "name"}:
                return told["name"]
            return {
                key if isinstance(key, str) else str(key): plain(item)
                for key, item in told.items()
                if not isinstance(item, uuid.UUID) and item is not None
            }
        case list() | tuple():
            return [plain(item) for item in value]
        case Enum():
            return value.value
        case Decimal():
            return int(value) if value == value.to_integral_value() else float(value)
        case datetime():
            return value.astimezone(clock.TIMEZONE).strftime("%Y-%m-%d %H:%M")
        case date():
            return value.isoformat()
        case _:
            return value


@dataclass(frozen=True)
class Answer:
    text: str
    is_error: bool = False


@dataclass(frozen=True)
class Asking:
    """On whose behalf a tool is used, besides the person."""

    source: AssistantSource
    connection_id: uuid.UUID | None = None
    # Put before the addresses of pages. Inside Tizm they work without it.
    site: str = ""


async def use(
    tenant: Tenant, name: str, arguments: dict[str, Any], asking: Asking
) -> Answer:
    """Every use is written to the journal, also one that has failed."""
    started = time.monotonic()
    member_id = tenant.id
    tool = TOOLS.get(name)
    if tool is None or not tool.is_for(tenant):
        return Answer(f"There is no tool called {name[:50]!r} for this person.", True)

    error = None
    told: dict[str, Any] = {}
    try:
        told = await tool.run(tenant, tool.arguments.model_validate(arguments))
    except ValidationError as problem:
        error = "Wrong arguments: " + "; ".join(_problems(problem))
    except ToolError as problem:
        error = str(problem)
    except ApiError as problem:
        error = str(problem.detail)
    except Exception:
        # Whoever asks gets an answer, and we get to know about it.
        logger.exception("The tool %s of the assistant has failed", name)
        error = "Tizm could not answer this. Say so instead of guessing."
        await tenant.session.rollback()

    await save(
        tenant.session,
        AssistantCall(
            membership_id=member_id,
            connection_id=asking.connection_id,
            source=asking.source,
            tool=name,
            arguments=_short(arguments),
            error=error[:200] if error else None,
            milliseconds=round((time.monotonic() - started) * 1000),
        ),
    )
    if error is not None:
        return Answer(error, True)
    if "page" in told:
        told["page"] = asking.site + told["page"]
    return Answer(json.dumps(plain(told), ensure_ascii=False, separators=(",", ":")))


def _problems(error: ValidationError) -> Iterator[str]:
    for problem in error.errors(include_url=False, include_context=False)[:5]:
        yield f"{'.'.join(map(str, problem['loc']))}: {problem['msg']}"


def _short(arguments: dict[str, Any]) -> dict[str, Any]:
    """The journal is not a place to put a book into."""
    return {
        str(key)[:50]: value if isinstance(value, int | float) else str(value)[:200]
        for key, value in list(arguments.items())[:20]
    }
