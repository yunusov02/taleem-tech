"""How another program gets to read Tizm in somebody's name: OAuth 2.1.

1. The program sends the person to /connect, a page of Tizm (frontend).
2. The person, who is logged in, allows it. The program gets a code for two minutes.
3. The program exchanges the code for a token of an hour, and a longer one to renew it.

A program gets no more than the person may see, and only reads. Programs have no
password of their own: the code works only together with a secret that the program has
made up for this very request (PKCE).
"""

import base64
import hashlib
import json
import secrets
import uuid
from datetime import timedelta
from typing import Annotated, Any
from urllib.parse import urlencode, urlsplit

from fastapi import APIRouter, Body, Form, Request
from fastapi.responses import JSONResponse
from sqlmodel import select, update
from sqlmodel.ext.asyncio.session import AsyncSession

from apps import clock
from apps.assistant.clients import Client, find_client, is_known_address, register
from apps.assistant.models import AssistantConnection
from apps.assistant.schemas import ConnectInput
from apps.auth.models import Membership
from apps.auth.permissions import Permission
from apps.auth.security import create_token, decode_token
from apps.auth.tenancy import Tenant, load_tenant
from apps.centre.service import get_settings
from apps.crud import save
from apps.db.redis import count_attempt, forget, keep, kept
from apps.db.session import Scope, SessionDependency, enter_centre
from apps.errors import ApiError, ErrorCode
from apps.settings import settings
from apps.users.models import User

ISSUER = settings.PUBLIC_URL
RESOURCE = f"{settings.PUBLIC_URL}/mcp"
SCOPE = "read"
KIND = "mcp"
CODE_LIFETIME = 120  # seconds
TOKEN_LIFETIME = timedelta(hours=1)
UNUSED = timedelta(days=60)  # a program that has been silent so long asks again
LOST_ANSWER = timedelta(minutes=1)

oauth = APIRouter(include_in_schema=False)
NEVER_KEPT = {"Cache-Control": "no-store"}


# --- what we are ----------------------------------------------------------


@oauth.get("/.well-known/oauth-protected-resource")
@oauth.get("/.well-known/oauth-protected-resource/mcp")
async def describe_resource() -> dict[str, Any]:
    return {
        "resource": RESOURCE,
        "resource_name": "Tizm",
        "authorization_servers": [ISSUER],
        "scopes_supported": [SCOPE],
        "bearer_methods_supported": ["header"],
    }


@oauth.get("/.well-known/oauth-authorization-server")
async def describe_server() -> dict[str, Any]:
    return {
        "issuer": ISSUER,
        "authorization_endpoint": f"{ISSUER}/connect",
        "token_endpoint": f"{ISSUER}/oauth/token",
        "registration_endpoint": f"{ISSUER}/oauth/register",
        "revocation_endpoint": f"{ISSUER}/oauth/revoke",
        "scopes_supported": [SCOPE],
        "response_types_supported": ["code"],
        "response_modes_supported": ["query"],
        "grant_types_supported": ["authorization_code", "refresh_token"],
        "token_endpoint_auth_methods_supported": ["none"],
        "revocation_endpoint_auth_methods_supported": ["none"],
        "code_challenge_methods_supported": ["S256"],
        "client_id_metadata_document_supported": True,
        "authorization_response_iss_parameter_supported": True,
    }


# --- the person allows ----------------------------------------------------


async def check_request(data: ConnectInput) -> Client:
    """Until this has passed nobody is sent back: the address may be somebody else's."""
    client = await find_client(data.client_id)
    if not is_known_address(client, data.redirect_uri):
        raise ApiError(
            ErrorCode.PROGRAM_WRONG, reason="it has not named this address to return to"
        )
    if data.resource and data.resource.rstrip("/") not in (RESOURCE, ISSUER):
        raise ApiError(ErrorCode.PROGRAM_WRONG, reason="it looks for another server")
    return client


async def answer(
    tenant: Tenant, role_id: uuid.UUID | None, data: ConnectInput, is_allowed: bool
) -> str:
    """The address the person goes back to."""
    client = await check_request(data)
    told = {"iss": ISSUER}
    if data.state is not None:
        told["state"] = data.state
    if is_allowed:
        told["code"] = code = secrets.token_urlsafe(32)
        given = {
            "membership": str(tenant.id),
            "role": str(role_id) if role_id else None,
            "client": client.client_id,
            "name": client.name,
            "site": client.site,
            "redirect_uri": data.redirect_uri,
            "challenge": data.code_challenge,
        }
        await keep(_place(code), json.dumps(given), CODE_LIFETIME)
    else:
        told["error"] = "access_denied"
    sign = "&" if urlsplit(data.redirect_uri).query else "?"
    return f"{data.redirect_uri}{sign}{urlencode(told)}"


def _place(code: str) -> str:
    return f"mcp-code:{_hash(code)}"


def _hash(secret: str) -> str:
    return hashlib.sha256(secret.encode()).hexdigest()


# --- the program takes tokens ---------------------------------------------


class _Refused(Exception):
    def __init__(self, code: str, why: str):
        self.code, self.why = code, why


def _refuse(code: str, why: str, status: int = 400) -> JSONResponse:
    told = {"error": code, "error_description": why}
    return JSONResponse(told, status, headers=NEVER_KEPT)


@oauth.post("/oauth/register")
async def register_program(
    request: Request, told: Annotated[dict[str, Any], Body()]
) -> JSONResponse:
    host = request.client.host if request.client else ""
    if await count_attempt(f"mcp-register:{host}", 3600) > 50:
        return _refuse("invalid_client_metadata", "Too many programs, wait", 429)
    try:
        client_id, known = register(told)
    except ApiError as error:
        return _refuse("invalid_client_metadata", str(error.detail))
    return JSONResponse(
        {
            "client_id": client_id,
            "client_id_issued_at": int(clock.now().timestamp()),
            "client_name": known.client_name,
            "redirect_uris": known.redirect_uris,
            "grant_types": ["authorization_code", "refresh_token"],
            "response_types": ["code"],
            "token_endpoint_auth_method": "none",
            "scope": SCOPE,
        },
        201,
        headers=NEVER_KEPT,
    )


@oauth.post("/oauth/token")
async def give_tokens(
    session: SessionDependency,
    grant_type: Annotated[str, Form()] = "",
    code: Annotated[str, Form()] = "",
    code_verifier: Annotated[str, Form()] = "",
    redirect_uri: Annotated[str, Form()] = "",
    client_id: Annotated[str, Form()] = "",
    refresh_token: Annotated[str, Form()] = "",
) -> JSONResponse:
    try:
        match grant_type:
            case "authorization_code":
                connection, secret = await _begin(
                    session, code, code_verifier, redirect_uri, client_id
                )
            case "refresh_token":
                connection, secret = await _renew(session, refresh_token, client_id)
            case _:
                return _refuse(
                    "unsupported_grant_type", "Use a code or a refresh token"
                )
    except _Refused as refused:
        return _refuse(refused.code, refused.why)

    data = {"connection": str(connection.id), "audience": RESOURCE}
    return JSONResponse(
        {
            "access_token": create_token(KIND, data, TOKEN_LIFETIME),
            "token_type": "Bearer",
            "expires_in": int(TOKEN_LIFETIME.total_seconds()),
            "refresh_token": f"{connection.id.hex}.{secret}",
            "scope": SCOPE,
        },
        headers=NEVER_KEPT,
    )


async def _begin(
    session: AsyncSession, code: str, verifier: str, redirect_uri: str, client_id: str
) -> tuple[AssistantConnection, str]:
    found = await kept(_place(code))
    # Whoever is second to forget it is too late: a code works once.
    if found is None or not await forget(_place(code)):
        raise _Refused("invalid_grant", "The code is wrong or too old")
    given = json.loads(found)
    digest = hashlib.sha256(verifier.encode()).digest()
    challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode()
    if not secrets.compare_digest(challenge, given["challenge"]):
        raise _Refused("invalid_grant", "The code verifier is wrong")
    if client_id != given["client"]:
        raise _Refused("invalid_grant", "The code was given to another program")
    if redirect_uri and redirect_uri != given["redirect_uri"]:
        raise _Refused("invalid_grant", "The code was sent to another address")

    role_id = uuid.UUID(given["role"]) if given["role"] else None
    tenant = await load_tenant(session, uuid.UUID(given["membership"]), role_id)
    if tenant is None:
        raise _Refused("invalid_grant", "The person does not work here any more")
    secret = secrets.token_urlsafe(32)
    connection = AssistantConnection(
        membership_id=tenant.id,
        role_id=role_id,
        client_id=given["client"],
        name=given["name"],
        site=given["site"],
        refresh_hash=_hash(secret),
    )
    await save(session, connection)
    return connection, secret


async def _renew(
    session: AsyncSession, token: str, client_id: str
) -> tuple[AssistantConnection, str]:
    """The token for renewal changes every time. An old one means that it was stolen."""
    connection_id, _, sent = token.partition(".")
    connection = await _find(session, connection_id, lock=True)
    if connection is None or connection.client_id != client_id:
        raise _Refused("invalid_grant", "The token is wrong or has been taken back")
    now, hashed = clock.now(), _hash(sent)
    is_lost = now - connection.refreshed_at < LOST_ANSWER
    if hashed == connection.previous_hash and not is_lost:
        await end(session, connection)
        raise _Refused("invalid_grant", "The token was used before: connect again")
    if hashed not in (connection.refresh_hash, connection.previous_hash):
        raise _Refused("invalid_grant", "The token is wrong or has been taken back")
    if now - connection.refreshed_at > UNUSED:
        raise _Refused("invalid_grant", "The token is too old: connect again")

    secret = secrets.token_urlsafe(32)
    # Not through the object: that would fill the log of changes every hour.
    await session.exec(
        update(AssistantConnection)
        .where(AssistantConnection.id == connection.id)
        .values(refresh_hash=_hash(secret), previous_hash=hashed, refreshed_at=now)
    )
    await session.commit()
    return connection, secret


@oauth.post("/oauth/revoke")
async def revoke_token(
    session: SessionDependency, token: Annotated[str, Form()] = ""
) -> JSONResponse:
    """Always "done": it is not said whether there was such a token (RFC 7009)."""
    connection_id, _, sent = token.partition(".")
    connection = await _find(session, connection_id)
    if connection is not None and _hash(sent) == connection.refresh_hash:
        await end(session, connection)
    return JSONResponse({}, headers=NEVER_KEPT)


async def end(session: AsyncSession, connection: AssistantConnection) -> None:
    connection.ended_at = clock.now()
    await save(session, connection)


# --- every question -------------------------------------------------------


async def _find(
    session: AsyncSession, connection_id: str | None, *, lock: bool = False
) -> AssistantConnection | None:
    """One that still works. Afterwards the session is bound to its centre.

    A new password throws out everybody who came in with the old one.
    """
    try:
        wanted = uuid.UUID(connection_id or "")
    except ValueError:
        return None
    changed_at = User.password_changed_at
    statement = (
        select(AssistantConnection)
        .join(Membership, Membership.id == AssistantConnection.membership_id)
        .join(User, User.id == Membership.user_id)
        .where(
            AssistantConnection.id == wanted,
            AssistantConnection.ended_at.is_(None),
            changed_at.is_(None) | (changed_at < AssistantConnection.created_at),
        )
    )
    if lock:
        statement = statement.with_for_update(of=AssistantConnection)
    connection = (await session.exec(statement)).first()
    if connection is not None:
        await enter_centre(
            session, Scope(connection.centre_id, connection.membership_id)
        )
    return connection


async def let_in(
    session: AsyncSession, token: str
) -> tuple[Tenant, AssistantConnection] | None:
    """None: the program has to ask the person again."""
    data = decode_token(KIND, token)
    if data is None or data.get("audience") != RESOURCE:
        return None
    connection = await _find(session, data.get("connection"))
    if connection is None:
        return None
    tenant = await load_tenant(session, connection.membership_id, connection.role_id)
    return (tenant, connection) if tenant is not None else None


async def check_is_on(tenant: Tenant) -> None:
    """The person may use the assistant, and the centre has agreed to it."""
    tenant.require(Permission.ASSISTANT_USE)
    if not (await get_settings(tenant.session)).uses_assistant:
        raise ApiError(ErrorCode.ASSISTANT_OFF)
