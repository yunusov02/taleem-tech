"""Conversations of those who work in a centre."""

import uuid
from collections.abc import Iterable
from datetime import timedelta
from typing import Any

from sqlalchemy import func, update
from sqlalchemy.orm import aliased, joinedload, selectinload
from sqlmodel import delete, select

from apps import clock
from apps.auth.models import Membership
from apps.auth.tenancy import Tenant
from apps.chat.models import Chat, ChatMember, ChatMessage, ChatPicture
from apps.chat.schemas import MOST_PEOPLE
from apps.crud import one_at_a_time, save
from apps.db.redis import count_attempt
from apps.errors import ApiError, ErrorCode, not_found
from apps.pictures import check_picture
from apps.users.models import User

AT_ONCE = 50
MOST_CHATS = 300
PER_MINUTE = 60
# Later somebody may already have acted on what was written.
MAY_CHANGE = timedelta(hours=1)
WITH_ROLES = (joinedload(Membership.user), selectinload(Membership.roles))


def describe(message: ChatMessage) -> dict[str, Any]:
    url = f"/api/v1/chats/{message.chat_id}/pictures/{message.picture_id}"
    return {
        **message.model_dump(),
        "picture_url": url if message.picture_id else None,
        "is_erased": message.erased_at is not None,
    }


def _works_here(member: Membership) -> bool:
    return member.is_active and member.deleted_at is None


def _person(member: Membership) -> dict[str, Any]:
    roles = sorted(role.name for role in member.roles)
    return {"id": member.id, "name": member.name, "roles": roles}


async def list_colleagues(tenant: Tenant) -> list[dict[str, Any]]:
    """Everybody in the branches that this person sees."""
    statement = (
        tenant.select(Membership)
        .join(User, User.id == Membership.user_id)
        .where(Membership.is_active, User.is_active, Membership.id != tenant.id)
        .order_by(User.first_name, User.last_name)
        .options(*WITH_ROLES)
    )
    return [_person(row) for row in (await tenant.session.exec(statement)).all()]


# --- reading --------------------------------------------------------------


def _own(tenant: Tenant) -> Any:
    return (ChatMember.membership_id == tenant.id, ChatMember.left_at.is_(None))


async def count_unread(tenant: Tenant) -> int:
    statement = (
        select(func.count())
        .select_from(ChatMember)
        .join(Chat, Chat.id == ChatMember.chat_id)
        .where(
            *_own(tenant),
            ~ChatMember.is_muted,
            Chat.last_number > ChatMember.read_number,
        )
    )
    return await tenant.session.scalar(statement)


async def list_chats(tenant: Tenant) -> list[dict[str, Any]]:
    other, other_user, author = aliased(ChatMember), aliased(User), aliased(User)
    other_job, author_job = aliased(Membership), aliased(Membership)
    statement = (
        select(Chat, ChatMember, ChatMessage, author, other_user)
        .join(ChatMember, ChatMember.chat_id == Chat.id)
        .outerjoin(
            ChatMessage,
            (ChatMessage.chat_id == Chat.id)
            & (ChatMessage.number == Chat.last_number)
            & (ChatMessage.number > ChatMember.since_number),
        )
        .outerjoin(author_job, author_job.id == ChatMessage.author_id)
        .outerjoin(author, author.id == author_job.user_id)
        .outerjoin(
            other,
            (other.chat_id == Chat.id)
            & Chat.pair.is_not(None)
            & (other.membership_id != ChatMember.membership_id),
        )
        .outerjoin(other_job, other_job.id == other.membership_id)
        .outerjoin(other_user, other_user.id == other_job.user_id)
        # Somebody has only looked at the empty page of a colleague.
        .where(*_own(tenant), Chat.pair.is_(None) | (Chat.last_number > 0))
        .order_by(Chat.last_at.desc())
        .limit(MOST_CHATS)
        .execution_options(include_deleted=True)  # people who have left the centre
    )
    return [
        {
            "id": chat.id,
            "name": chat.name if chat.is_group else str(person),
            "is_group": chat.is_group,
            "last": last
            and {
                "author": str(writer),
                "is_own": last.author_id == tenant.id,
                "text": last.text[:200],
                "has_picture": last.picture_id is not None,
                "is_erased": last.erased_at is not None,
            },
            "last_at": chat.last_at,
            "unread": chat.last_number - own.read_number,
            "is_muted": own.is_muted,
        }
        for chat, own, last, writer, person in await tenant.session.execute(statement)
    ]


async def _members(tenant: Tenant, chat: Chat) -> list[ChatMember]:
    statement = (
        select(ChatMember)
        .where(ChatMember.chat_id == chat.id)
        .options(joinedload(ChatMember.member).options(*WITH_ROLES))
        .execution_options(populate_existing=True)
    )
    rows = (await tenant.session.exec(statement)).all()
    return sorted(rows, key=lambda row: row.member.name)


async def _messages(
    tenant: Tenant, chat: Chat, own: ChatMember, before: int | None = None
) -> dict[str, Any]:
    statement = (
        select(ChatMessage)
        .where(ChatMessage.chat_id == chat.id, ChatMessage.number > own.since_number)
        .order_by(ChatMessage.number.desc())
        .limit(AT_ONCE)
    )
    if before is not None:
        statement = statement.where(ChatMessage.number < before)
    rows = (await tenant.session.exec(statement)).all()
    return {
        "messages": [describe(row) for row in reversed(rows)],
        "has_earlier": bool(rows) and rows[-1].number > own.since_number + 1,
    }


async def read_earlier(tenant: Tenant, chat: Chat, before: int) -> dict[str, Any]:
    return await _messages(tenant, chat, await _find_own(tenant, chat), before)


def _can_write(chat: Chat, people: list[ChatMember], own_id: uuid.UUID) -> bool:
    return chat.is_group or any(
        _works_here(row.member) for row in people if row.membership_id != own_id
    )


async def open_chat(tenant: Tenant, chat: Chat) -> dict[str, Any]:
    people = await _members(tenant, chat)
    own = next(row for row in people if row.membership_id == tenant.id)
    others = [row.member.name for row in people if row is not own]
    return {
        "id": chat.id,
        "name": chat.name if chat.is_group else others[0],
        "is_group": chat.is_group,
        "is_admin": own.is_admin,
        "is_muted": own.is_muted,
        "can_write": _can_write(chat, people, tenant.id),
        "people": [
            {
                **_person(row.member),
                "is_admin": row.is_admin,
                "is_here": row.left_at is None,
                "works_here": _works_here(row.member),
                "read_number": row.read_number,
            }
            for row in people
        ],
        **await _messages(tenant, chat, own),
    }


async def _find_own(tenant: Tenant, chat: Chat) -> ChatMember:
    statement = select(ChatMember).where(ChatMember.chat_id == chat.id, *_own(tenant))
    return (await tenant.session.exec(statement)).one()


async def change_own(tenant: Tenant, chat: Chat, data: Any) -> None:
    """How far somebody has read never goes back: an old tab may be late."""
    sent = data.model_dump(exclude_unset=True)
    values: dict[str, Any] = {}
    if "is_muted" in sent:
        values["is_muted"] = sent["is_muted"]
    if "read_number" in sent:
        seen = min(sent["read_number"], chat.last_number)
        values["read_number"] = func.greatest(ChatMember.read_number, seen)
    if values:
        await tenant.session.exec(
            update(ChatMember)
            .where(ChatMember.chat_id == chat.id, *_own(tenant))
            .values(values)
        )
        await tenant.session.commit()


# --- who talks with whom --------------------------------------------------


async def _check_people(tenant: Tenant, ids: Iterable[uuid.UUID]) -> set[uuid.UUID]:
    """Those whom this person may write to."""
    wanted = set(ids) - {tenant.id}
    if not wanted:
        raise ApiError(ErrorCode.CHAT_NEEDS_PEOPLE)
    known = tenant.select(Membership).where(
        Membership.id.in_(wanted), Membership.is_active
    )
    if len((await tenant.session.exec(known)).all()) != len(wanted):
        raise not_found("Staff")
    return wanted


async def start(tenant: Tenant, people: Iterable[uuid.UUID], name: str | None) -> Chat:
    people = await _check_people(tenant, people)
    if name is not None:
        chat = Chat(name=name)
        admin = ChatMember(chat_id=chat.id, membership_id=tenant.id, is_admin=True)
        rows = [ChatMember(chat_id=chat.id, membership_id=person) for person in people]
        await save(tenant.session, chat, commit=False)
        await save(tenant.session, admin, *rows)
        return chat
    if len(people) > 1:
        raise ApiError(ErrorCode.CHAT_NEEDS_NAME)
    both = [tenant.id, *people]
    pair = ":".join(sorted(map(str, both)))
    await one_at_a_time(tenant.session, f"chat:{pair}")
    found = await tenant.session.exec(select(Chat).where(Chat.pair == pair))
    chat = found.first()
    if chat is None:
        chat = Chat(pair=pair)
        await save(tenant.session, chat, commit=False)
        rows = [ChatMember(chat_id=chat.id, membership_id=person) for person in both]
        await save(tenant.session, *rows, commit=False)
    await save(tenant.session)
    return chat


async def _check_admin(tenant: Tenant, chat: Chat) -> None:
    if not chat.is_group:
        raise ApiError(ErrorCode.CHAT_OF_TWO)
    if not (await _find_own(tenant, chat)).is_admin:
        raise ApiError(ErrorCode.FORBIDDEN)


async def rename(tenant: Tenant, chat: Chat, name: str) -> None:
    await _check_admin(tenant, chat)
    chat.name = name
    await save(tenant.session, chat)


async def add_people(tenant: Tenant, chat: Chat, ids: Iterable[uuid.UUID]) -> None:
    """Newcomers see what is written from now on."""
    chat = await tenant.get(Chat, chat.id, lock=True)
    await _check_admin(tenant, chat)
    people = await _check_people(tenant, ids)
    rows = await tenant.session.exec(
        select(ChatMember).where(ChatMember.chat_id == chat.id)
    )
    known = {row.membership_id: row for row in rows}
    here = sum(row.left_at is None for row in known.values())
    new = [
        known.get(person) or ChatMember(chat_id=chat.id, membership_id=person)
        for person in people
        if person not in known or known[person].left_at is not None
    ]
    if here + len(new) > MOST_PEOPLE:
        raise ApiError(ErrorCode.CHAT_IS_FULL, limit=MOST_PEOPLE)
    for row in new:
        row.left_at, row.is_admin = None, False
        row.since_number = row.read_number = row.told_number = chat.last_number
    await save(tenant.session, *new)


async def remove_person(tenant: Tenant, chat: Chat, person: uuid.UUID) -> None:
    """Everybody may leave by themselves. A group is never without somebody who can
    change it: the one who has been there longest takes over."""
    chat = await tenant.get(Chat, chat.id, lock=True)
    if not chat.is_group:
        raise ApiError(ErrorCode.CHAT_OF_TWO)
    if person != tenant.id:
        await _check_admin(tenant, chat)
    statement = (
        select(ChatMember)
        .where(ChatMember.chat_id == chat.id, ChatMember.left_at.is_(None))
        .order_by(ChatMember.created_at, ChatMember.id)
    )
    rows = (await tenant.session.exec(statement)).all()
    gone = next((row for row in rows if row.membership_id == person), None)
    if gone is None:
        raise not_found("Staff")
    gone.left_at, gone.is_admin = clock.now(), False
    stay = [row for row in rows if row is not gone]
    if stay and not any(row.is_admin for row in stay):
        stay[0].is_admin = True
    await save(tenant.session, *rows)


# --- writing --------------------------------------------------------------


async def write(
    tenant: Tenant, chat: Chat, text: str, picture: bytes | None = None
) -> dict[str, Any]:
    if await count_attempt(f"chat:{tenant.id}", 60) > PER_MINUTE:
        raise ApiError(ErrorCode.TOO_MANY_ATTEMPTS)
    media_type = check_picture(picture) if picture is not None else None
    session = tenant.session
    chat = await tenant.get(Chat, chat.id, lock=True)
    if not _can_write(chat, await _members(tenant, chat), tenant.id):
        raise ApiError(ErrorCode.CHAT_CLOSED)
    shown = None
    if picture is not None:
        shown = ChatPicture(chat_id=chat.id, media_type=media_type, content=picture)
        await save(session, shown, commit=False)
    chat.last_number += 1
    chat.last_at = clock.now()
    message = ChatMessage(
        chat_id=chat.id,
        number=chat.last_number,
        author_id=tenant.id,
        text=text,
        picture_id=shown.id if shown else None,
    )
    await session.exec(
        update(ChatMember)
        .where(ChatMember.chat_id == chat.id, *_own(tenant))
        .values(read_number=chat.last_number)
    )
    await save(session, chat, message)
    return describe(message)


async def _own_message(
    tenant: Tenant, chat: Chat, message_id: uuid.UUID
) -> ChatMessage:
    statement = (
        select(ChatMessage)
        .where(
            ChatMessage.id == message_id,
            ChatMessage.chat_id == chat.id,
            ChatMessage.author_id == tenant.id,
            ChatMessage.erased_at.is_(None),
        )
        .with_for_update()
    )
    message = (await tenant.session.exec(statement)).first()
    if message is None:
        raise not_found("Message")
    return message


async def edit(
    tenant: Tenant, chat: Chat, message_id: uuid.UUID, text: str
) -> dict[str, Any]:
    message = await _own_message(tenant, chat, message_id)
    if message.created_at < clock.now() - MAY_CHANGE:
        raise ApiError(ErrorCode.MESSAGE_TOO_OLD)
    message.text, message.edited_at = text, clock.now()
    await save(tenant.session, message)
    return describe(message)


async def erase(tenant: Tenant, chat: Chat, message_id: uuid.UUID) -> None:
    message = await _own_message(tenant, chat, message_id)
    if message.picture_id:
        await tenant.session.exec(
            delete(ChatPicture).where(ChatPicture.id == message.picture_id)
        )
    message.text, message.picture_id = "", None
    message.erased_at = clock.now()
    await save(tenant.session, message)


async def find_picture(
    tenant: Tenant, chat: Chat, picture_id: uuid.UUID
) -> ChatPicture:
    """Only of a message that this person may read."""
    own = await _find_own(tenant, chat)
    statement = (
        select(ChatPicture)
        .join(ChatMessage, ChatMessage.picture_id == ChatPicture.id)
        .where(
            ChatPicture.id == picture_id,
            ChatMessage.chat_id == chat.id,
            ChatMessage.number > own.since_number,
        )
    )
    picture = (await tenant.session.exec(statement)).first()
    if picture is None:
        raise not_found("Picture")
    return picture
