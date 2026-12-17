import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import Field

from apps.schemas import Input, Output, Reference
from apps.types import AssistantSource


class AssistantState(Output):
    is_on: bool
    has_chat: bool  # false: the server has no key of the AI
    address: str  # for other programs (MCP)
    asked: int  # questions of this month, of the whole centre
    limit: int


class Question(Input):
    question: str = Field(min_length=2, max_length=2000)
    chat_id: uuid.UUID | None = None  # left out: a new conversation


class ChatRead(Output):
    id: uuid.UUID
    title: str
    asked_at: datetime


class TurnRead(Output):
    id: uuid.UUID
    created_at: datetime
    question: str
    answer: str | None
    error: str | None
    is_coming: bool  # the answer is being written right now
    tools: list[str]


class ChatDetail(ChatRead):
    turns: list[TurnRead]


# --- other programs -------------------------------------------------------


class ConnectInput(Input):
    """What a program has put into the address of the page (OAuth 2.1)."""

    client_id: str = Field(max_length=3000)
    redirect_uri: str = Field(max_length=500)
    code_challenge: str = Field(pattern=r"^[A-Za-z0-9_-]{43}$")
    code_challenge_method: Literal["S256"]
    response_type: Literal["code"]
    state: str | None = Field(default=None, max_length=2000)
    resource: str | None = Field(default=None, max_length=500)


class ConnectAnswer(ConnectInput):
    is_allowed: bool


class Program(Output):
    name: str
    site: str
    is_proven: bool
    sends_to: str  # the site that people come back to


class WayBack(Output):
    address: str


class ConnectionRead(Output):
    id: uuid.UUID
    name: str
    site: str
    member: Reference
    created_at: datetime
    used_at: datetime | None  # the last question


# --- the journal ----------------------------------------------------------


class AssistantCallRead(Output):
    id: uuid.UUID
    created_at: datetime
    member: Reference
    source: AssistantSource
    connection: Reference | None
    tool: str
    arguments: dict[str, Any]
    error: str | None
    milliseconds: int
