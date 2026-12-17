import uuid
from datetime import datetime

from sqlalchemy import Index, LargeBinary
from sqlmodel import Field

from apps import clock
from apps.auth.models import Membership
from apps.db.basemodel import TIMESTAMP, CentreOwned, Table, reference, related


class Chat(Table, CentreOwned, table=True):
    """Two colleagues, or a group of them. Only its members see it: not the director,
    not the log of changes, not the AI."""

    __table_args__ = (Index("uq_chat_pair", "centre_id", "pair", unique=True),)

    name: str | None = Field(default=None, max_length=80)  # empty: two people
    # Both of them in order, so that two people never have two chats.
    pair: str | None = Field(default=None, max_length=80)
    # Messages are counted under the lock of this row: nobody misses one because it was
    # saved later than the one after it.
    last_number: int = Field(default=0, nullable=False)
    last_at: datetime = Field(
        default_factory=clock.now, sa_type=TIMESTAMP, nullable=False
    )

    @property
    def is_group(self) -> bool:
        return self.pair is None


class ChatMember(Table, CentreOwned, table=True):
    __tablename__ = "chat_member"
    __table_args__ = (Index("uq_chat_member", "chat_id", "membership_id", unique=True),)

    chat_id: uuid.UUID = reference("chat.id")
    membership_id: uuid.UUID = reference("membership.id")
    is_admin: bool = Field(default=False, nullable=False)
    left_at: datetime | None = Field(default=None, sa_type=TIMESTAMP)
    is_muted: bool = Field(default=False, nullable=False)

    # What was said before somebody came is not for them.
    since_number: int = Field(default=0, nullable=False)
    read_number: int = Field(default=0, nullable=False)
    # They have been told of unread messages once. The next time is after they have read.
    told_number: int = Field(default=0, nullable=False)

    member: Membership = related()


class ChatMessage(Table, CentreOwned, table=True):
    __tablename__ = "chat_message"
    __table_args__ = (Index("uq_chat_message", "chat_id", "number", unique=True),)

    chat_id: uuid.UUID = reference("chat.id")
    number: int = Field(nullable=False)
    author_id: uuid.UUID = reference("membership.id")
    text: str = Field(nullable=False)
    picture_id: uuid.UUID | None = Field(default=None)  # a row of chat_picture
    edited_at: datetime | None = Field(default=None, sa_type=TIMESTAMP)
    # The text is gone, the place stays: somebody may have read it already.
    erased_at: datetime | None = Field(default=None, sa_type=TIMESTAMP)


class ChatPicture(Table, CentreOwned, table=True):
    """Apart from the message: the page is read again and again."""

    __tablename__ = "chat_picture"

    chat_id: uuid.UUID = reference("chat.id")
    media_type: str = Field(max_length=20, nullable=False)
    content: bytes = Field(sa_type=LargeBinary, nullable=False)
