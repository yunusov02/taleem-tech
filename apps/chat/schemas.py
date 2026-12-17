import uuid
from datetime import datetime
from typing import Annotated

from pydantic import Field, StringConstraints

from apps.schemas import Input, Output, partial

MOST_PEOPLE = 200
Text = Annotated[str, StringConstraints(min_length=1, max_length=4000)]
People = Annotated[set[uuid.UUID], Field(min_length=1, max_length=MOST_PEOPLE)]


class Colleague(Output):
    id: uuid.UUID  # of the membership
    name: str
    roles: list[str]


class ChatMemberRead(Colleague):
    is_admin: bool
    is_here: bool  # false: they have left the group, but their messages are still here
    works_here: bool
    read_number: int


class ChatMessageRead(Output):
    id: uuid.UUID
    number: int
    author_id: uuid.UUID
    text: str
    picture_url: str | None
    created_at: datetime
    edited_at: datetime | None
    is_erased: bool


class LastMessage(Output):
    author: str
    is_own: bool
    text: str
    has_picture: bool
    is_erased: bool


class ChatRow(Output):
    id: uuid.UUID
    name: str  # of the group, or of the other person
    is_group: bool
    last: LastMessage | None
    last_at: datetime
    unread: int
    is_muted: bool


class ChatPage(Output):
    id: uuid.UUID
    name: str
    is_group: bool
    is_admin: bool
    is_muted: bool
    can_write: bool  # false: the other person does not work here any more
    people: list[ChatMemberRead]
    messages: list[ChatMessageRead]  # the last ones, the newest at the end
    has_earlier: bool


class EarlierMessages(Output):
    messages: list[ChatMessageRead]
    has_earlier: bool


class Unread(Output):
    chats: int


class ChatInput(Input):
    """One person and no name: the chat with them, a new one or the one that exists."""

    people: People
    name: str | None = Field(default=None, min_length=1, max_length=80)


class ChatRename(Input):
    name: str = Field(min_length=1, max_length=80)


class ChatOwnInput(Input):
    """What is only about the person who asks."""

    is_muted: bool
    read_number: int = Field(ge=0)


ChatOwnUpdate = partial("ChatOwnUpdate", ChatOwnInput)


class MembersInput(Input):
    people: People


class ChatText(Input):
    text: Text
