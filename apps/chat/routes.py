"""Everybody who works in a centre can write to their colleagues."""

import uuid
from typing import Annotated

from fastapi import APIRouter, File, Form, Query, Response, UploadFile, status

from apps.auth.tenancy import EVERYBODY, TenantDependency, owned
from apps.chat import service
from apps.chat.models import Chat
from apps.chat.schemas import (
    ChatInput,
    ChatMessageRead,
    ChatOwnUpdate,
    ChatPage,
    ChatRename,
    ChatRow,
    ChatText,
    Colleague,
    EarlierMessages,
    MembersInput,
    Unread,
)
from apps.pictures import MAX_BYTES

chats = APIRouter(dependencies=[EVERYBODY])

OwnedChat = Annotated[Chat, owned(Chat, "conversation_id")]
NOTHING = status.HTTP_204_NO_CONTENT


@chats.get("", response_model=list[ChatRow])
async def list_chats(tenant: TenantDependency):
    """One's own, the last ones first."""
    return await service.list_chats(tenant)


@chats.get("/unread", response_model=Unread)
async def count_unread(tenant: TenantDependency):
    """In how many chats there is something new. Muted ones are not counted."""
    return {"chats": await service.count_unread(tenant)}


@chats.get("/people", response_model=list[Colleague])
async def list_colleagues(tenant: TenantDependency):
    return await service.list_colleagues(tenant)


@chats.post("", response_model=ChatPage, status_code=status.HTTP_201_CREATED)
async def start_chat(data: ChatInput, tenant: TenantDependency):
    chat = await service.start(tenant, data.people, data.name)
    return await service.open_chat(tenant, chat)


@chats.get("/{conversation_id}", response_model=ChatPage)
async def open_chat(chat: OwnedChat, tenant: TenantDependency):
    """With the last messages. It does not mark them as read."""
    return await service.open_chat(tenant, chat)


@chats.patch("/{conversation_id}", status_code=NOTHING)
async def rename_chat(
    chat: OwnedChat, data: ChatRename, tenant: TenantDependency
) -> None:
    await service.rename(tenant, chat, data.name)


@chats.patch("/{conversation_id}/own", status_code=NOTHING)
async def change_own(
    chat: OwnedChat, data: ChatOwnUpdate, tenant: TenantDependency
) -> None:
    """How far this person has read, and whether they want to hear of new messages."""
    await service.change_own(tenant, chat, data)


@chats.post("/{conversation_id}/people", status_code=NOTHING)
async def add_people(
    chat: OwnedChat, data: MembersInput, tenant: TenantDependency
) -> None:
    await service.add_people(tenant, chat, data.people)


@chats.delete("/{conversation_id}/people/{member_id}", status_code=NOTHING)
async def remove_person(
    chat: OwnedChat, member_id: uuid.UUID, tenant: TenantDependency
) -> None:
    """Oneself: to leave the group. Somebody else: only who manages it."""
    await service.remove_person(tenant, chat, member_id)


@chats.get("/{conversation_id}/messages", response_model=EarlierMessages)
async def list_earlier(
    chat: OwnedChat, tenant: TenantDependency, before: Annotated[int, Query(ge=1)]
):
    return await service.read_earlier(tenant, chat, before)


@chats.post(
    "/{conversation_id}/messages",
    response_model=ChatMessageRead,
    status_code=status.HTTP_201_CREATED,
)
async def write_message(chat: OwnedChat, data: ChatText, tenant: TenantDependency):
    return await service.write(tenant, chat, data.text)


@chats.post(
    "/{conversation_id}/pictures",
    response_model=ChatMessageRead,
    status_code=status.HTTP_201_CREATED,
)
async def send_picture(
    chat: OwnedChat,
    tenant: TenantDependency,
    file: Annotated[UploadFile, File()],
    text: Annotated[str, Form(max_length=4000)] = "",
):
    """PNG, JPEG or WebP. It is a message by itself."""
    content = await file.read(MAX_BYTES + 1)
    return await service.write(tenant, chat, text.strip(), content)


@chats.get("/{conversation_id}/pictures/{chat_picture_id}", response_class=Response)
async def get_picture(
    chat: OwnedChat, chat_picture_id: uuid.UUID, tenant: TenantDependency
) -> Response:
    """Not kept by the browser: the next person at this computer is somebody else."""
    picture = await service.find_picture(tenant, chat, chat_picture_id)
    return Response(
        picture.content,
        media_type=picture.media_type,
        headers={
            "Cache-Control": "private, no-store",
            "Content-Security-Policy": "default-src 'none'",
            "X-Content-Type-Options": "nosniff",
        },
    )


@chats.patch(
    "/{conversation_id}/messages/{chat_message_id}", response_model=ChatMessageRead
)
async def edit_message(
    chat: OwnedChat,
    chat_message_id: uuid.UUID,
    data: ChatText,
    tenant: TenantDependency,
):
    """One's own, for an hour."""
    return await service.edit(tenant, chat, chat_message_id, data.text)


@chats.delete("/{conversation_id}/messages/{chat_message_id}", status_code=NOTHING)
async def erase_message(
    chat: OwnedChat, chat_message_id: uuid.UUID, tenant: TenantDependency
) -> None:
    await service.erase(tenant, chat, chat_message_id)
