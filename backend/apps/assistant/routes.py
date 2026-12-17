"""The assistant inside Tizm: its state, connected programs and the journal."""

import uuid
from collections.abc import AsyncIterator
from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import joinedload
from sqlmodel import func, select

from apps import clock
from apps.assistant.chat import begin, forget_chat, listen
from apps.assistant.clients import site_of
from apps.assistant.models import (
    AssistantCall,
    AssistantChat,
    AssistantConnection,
    AssistantTurn,
)
from apps.assistant.oauth import RESOURCE, answer, check_is_on, check_request, end
from apps.assistant.schemas import (
    AssistantCallRead,
    AssistantState,
    ChatDetail,
    ChatRead,
    ConnectAnswer,
    ConnectInput,
    ConnectionRead,
    Program,
    Question,
    WayBack,
)
from apps.auth.models import Membership
from apps.auth.permissions import Permission
from apps.auth.security import decode_token
from apps.auth.session import TokenDependency
from apps.auth.tenancy import Tenant, TenantDependency, can, owned
from apps.centre.service import get_settings
from apps.crud import PageParameters, paginate
from apps.db.redis import count_attempt
from apps.errors import ApiError, ErrorCode
from apps.schemas import Page
from apps.settings import settings

assistant = APIRouter()

USE = can(Permission.ASSISTANT_USE)
PER_MINUTE = 10  # questions of one person
LONGEST_ANSWER = timedelta(minutes=5)  # if it takes longer, the server has restarted
OwnedChat = Annotated[AssistantChat, owned(AssistantChat, "chat_id")]
OwnedConnection = Annotated[
    AssistantConnection, owned(AssistantConnection, "connection_id")
]


async def count_questions(tenant: Tenant) -> int:
    """Of this month, of the whole centre. Our own failures are not counted."""
    start = clock.at(clock.month_of(clock.today()))
    return await tenant.session.scalar(
        select(func.count(AssistantTurn.id)).where(
            AssistantTurn.created_at >= start, AssistantTurn.error.is_(None)
        )
    )


@assistant.get("", response_model=AssistantState, dependencies=[USE])
async def get_state(tenant: TenantDependency):
    return {
        "is_on": (await get_settings(tenant.session)).uses_assistant,
        "has_chat": settings.ANTHROPIC_API_KEY is not None,
        "address": RESOURCE,
        "asked": await count_questions(tenant),
        "limit": settings.ASSISTANT_QUESTIONS,
    }


# --- the conversation -----------------------------------------------------


def _role_of(token: str) -> uuid.UUID | None:
    """Whoever has switched to one role asks with this role only."""
    role = (decode_token("api", token) or {}).get("role")
    return uuid.UUID(role) if role else None


@assistant.post(
    "/questions",
    response_class=StreamingResponse,
    responses={200: {"content": {"text/event-stream": {}}}},
    dependencies=[USE],
)
async def ask_question(
    data: Question, tenant: TenantDependency, token: TokenDependency
):
    """Events: `chat` (its id), `tool` (what is being read), `text` (the next words of
    the answer), `error` (a code). The end of the stream is the end of the answer."""
    await check_is_on(tenant)
    if settings.ANTHROPIC_API_KEY is None:
        raise ApiError(ErrorCode.CHAT_OFF)
    if await count_questions(tenant) >= settings.ASSISTANT_QUESTIONS:
        raise ApiError(ErrorCode.QUESTIONS_OVER, limit=settings.ASSISTANT_QUESTIONS)
    if await count_attempt(f"assistant:{tenant.id}", 60) > PER_MINUTE:
        raise ApiError(ErrorCode.TOO_MANY_ATTEMPTS)
    chat = await tenant.get(AssistantChat, data.chat_id) if data.chat_id else None
    chat, question = await begin(tenant, _role_of(token), chat, data.question)

    async def events() -> AsyncIterator[str]:
        yield f'data: {{"type": "chat", "id": "{chat.id}"}}\n\n'
        async for event in listen(question):
            yield event

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        # nginx would wait for the whole answer.
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )


@assistant.get("/chats", response_model=list[ChatRead], dependencies=[USE])
async def list_chats(tenant: TenantDependency):
    """One's own, the last ones first."""
    statement = (
        tenant.select(AssistantChat).order_by(AssistantChat.asked_at.desc()).limit(50)
    )
    return (await tenant.session.exec(statement)).all()


@assistant.get("/chats/{chat_id}", response_model=ChatDetail, dependencies=[USE])
async def get_chat(chat: OwnedChat, tenant: TenantDependency):
    turns = await tenant.session.exec(
        select(AssistantTurn)
        .where(AssistantTurn.chat_id == chat.id)
        .order_by(AssistantTurn.created_at)
    )
    recent = clock.now() - LONGEST_ANSWER
    return {
        **chat.model_dump(),
        "turns": [
            {
                **turn.model_dump(),
                "is_coming": not (turn.answer or turn.error)
                and turn.created_at > recent,
            }
            for turn in turns
        ],
    }


@assistant.delete(
    "/chats/{chat_id}", status_code=status.HTTP_204_NO_CONTENT, dependencies=[USE]
)
async def delete_chat(chat: OwnedChat, tenant: TenantDependency) -> None:
    await forget_chat(tenant, chat)


# --- other programs -------------------------------------------------------


@assistant.post("/connections/check", response_model=Program, dependencies=[USE])
async def check_program(data: ConnectInput, tenant: TenantDependency):
    """Who is asking to be connected. The person sees it before they answer."""
    await check_is_on(tenant)
    client = await check_request(data)
    return {**client.model_dump(), "sends_to": site_of(data.redirect_uri)}


@assistant.post("/connections", response_model=WayBack, dependencies=[USE])
async def connect_program(
    data: ConnectAnswer, tenant: TenantDependency, token: TokenDependency
):
    """Where to send the person: with a code for the program, or with a refusal."""
    await check_is_on(tenant)
    asked = ConnectInput.model_validate(data.model_dump(exclude={"is_allowed"}))
    address = await answer(tenant, _role_of(token), asked, data.is_allowed)
    return {"address": address}


@assistant.get("/connections", response_model=list[ConnectionRead], dependencies=[USE])
async def list_connections(tenant: TenantDependency):
    """One's own. Whoever answers for the settings sees those of everybody."""
    used_at = (
        select(func.max(AssistantCall.created_at))
        .where(AssistantCall.connection_id == AssistantConnection.id)
        .correlate(AssistantConnection)
        .scalar_subquery()
    )
    statement = (
        tenant.select(AssistantConnection, used_at)
        .where(AssistantConnection.ended_at.is_(None))
        .options(joinedload(AssistantConnection.member).joinedload(Membership.user))
        .order_by(AssistantConnection.created_at.desc())
        .limit(100)
    )
    return [
        {
            "id": row.id,
            "name": row.name,
            "site": row.site,
            "member": row.member,
            "created_at": row.created_at,
            "used_at": last,
        }
        for row, last in await tenant.session.exec(statement)
    ]


@assistant.delete(
    "/connections/{connection_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[USE],
)
async def end_connection(connection: OwnedConnection, tenant: TenantDependency) -> None:
    """The program is turned away from its next question on."""
    if connection.ended_at is None:
        await end(tenant.session, connection)


# --- the journal ----------------------------------------------------------


@assistant.get(
    "/calls",
    response_model=Page[AssistantCallRead],
    dependencies=[can(Permission.AUDIT_READ)],
)
async def list_calls(
    tenant: TenantDependency, page: PageParameters, staff_id: uuid.UUID | None = None
):
    """What the AI has read, for whom, and with which words it has asked."""
    statement = select(AssistantCall).options(
        joinedload(AssistantCall.member).joinedload(Membership.user),
        joinedload(AssistantCall.connection),
    )
    if staff_id is not None:
        statement = statement.where(AssistantCall.membership_id == staff_id)
    return await paginate(
        tenant.session,
        statement,
        page,
        AssistantCall.created_at.desc(),
        AssistantCall.id,
    )
