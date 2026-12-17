"""The door for other programs: Model Context Protocol over HTTP.

Claude, Cursor and the like ask questions here in the name of the person who has
connected them (oauth.py). Nothing is remembered between two requests, so any process
may answer. Two generations of the protocol are spoken:
- 2026-07-28: every request says everything about itself, in `_meta` and in headers;
- before it: a greeting (`initialize`), then requests.

Written by hand, because the official library asks for a newer pydantic than the rest
of Tizm uses. tests/test_mcp.py; tried with the client of that library as well.
"""

import base64
import binascii
import json
from typing import Any

from fastapi import APIRouter, Request, Response
from fastapi.responses import JSONResponse

from apps.assistant import tools  # noqa: F401  (registers them)
from apps.assistant.oauth import SCOPE, check_is_on, let_in
from apps.assistant.registry import TOOLS, Asking, tools_for, use
from apps.auth.tenancy import Tenant
from apps.db.redis import count_attempt
from apps.db.session import SessionDependency
from apps.errors import ApiError
from apps.settings import settings
from apps.types import AssistantSource

MODERN = "2026-07-28"
LEGACY = ("2025-11-25", "2025-06-18", "2025-03-26")
SERVER = {"name": "tizm", "title": "Tizm", "version": "1.0.0"}
META = "io.modelcontextprotocol/"
LARGEST = 100_000  # bytes of a question
PER_MINUTE = 120
KEPT = 300_000  # milliseconds: roles of a person rarely change

PARSE_ERROR = -32700
INVALID_REQUEST = -32600
NO_METHOD = -32601
INVALID_PARAMS = -32602
WRONG_HEADER = -32020
WRONG_VERSION = -32022
REFUSED = -32000

INSTRUCTIONS = """\
Tizm is the system in which an education centre in Uzbekistan keeps its students, groups,
lessons, payments, leads and staff. These tools read it in the name of one employee and
show what this person may see. Nothing can be changed here.

Sums are in Uzbek so'm. A balance below zero is a debt. Days and hours are those of
Tashkent. Names are written as the centre has typed them, usually in Latin letters: if
nobody is found, try another spelling. Never guess a number: if a tool does not tell it,
say that it is not known. `page` is an address in Tizm where a person can see the same."""

mcp = APIRouter(include_in_schema=False)


class _Wrong(Exception):
    def __init__(self, code: int, message: str, status: int = 400, **data: Any):
        self.status = status
        self.error = {"code": code, "message": message}
        if data:
            self.error["data"] = data


@mcp.get("/mcp")
@mcp.delete("/mcp")
async def no_stream() -> Response:
    """There is nothing to wait for and no session to end."""
    return Response(status_code=405, headers={"Allow": "POST"})


@mcp.post("/mcp")
async def ask(request: Request, session: SessionDependency) -> Response:
    # A page of another site must not use a program on somebody's computer.
    origin = request.headers.get("origin")
    if origin is not None and origin != settings.PUBLIC_URL:
        return Response(status_code=403)

    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    came = await let_in(session, token) if scheme.lower() == "bearer" else None
    if came is None:
        about = f"{settings.PUBLIC_URL}/.well-known/oauth-protected-resource/mcp"
        challenge = f'Bearer resource_metadata="{about}", scope="{SCOPE}"'
        if token:
            challenge += ', error="invalid_token"'
        return Response(status_code=401, headers={"WWW-Authenticate": challenge})
    tenant, connection = came

    message: dict[str, Any] = {}
    try:
        if await count_attempt(f"mcp:{connection.id}", 60) > PER_MINUTE:
            raise _Wrong(REFUSED, "Too many questions, wait a minute", 429)
        message = _read(await request.body())
        is_modern = _check_version(message, request)
        if "id" not in message:
            return Response(status_code=202)  # a notification: nothing to say to it
        try:
            await check_is_on(tenant)
        except ApiError as error:
            raise _Wrong(REFUSED, str(error.detail), 403) from error
        asking = Asking(AssistantSource.MCP, connection.id, settings.PUBLIC_URL)
        result = await _answer(tenant, message, asking, is_modern)
    except _Wrong as wrong:
        return _reply(message.get("id"), wrong.status, error=wrong.error)
    if is_modern:
        result = {
            "resultType": "complete",
            **result,
            "_meta": {f"{META}serverInfo": SERVER},
        }
    return _reply(message["id"], 200, result=result)


def _reply(message_id: Any, status: int, **told: Any) -> JSONResponse:
    return JSONResponse({"jsonrpc": "2.0", "id": message_id, **told}, status)


def _read(body: bytes) -> dict[str, Any]:
    if len(body) > LARGEST:
        raise _Wrong(INVALID_REQUEST, "The request is too large", 413)
    try:
        message = json.loads(body)
    except ValueError as error:
        raise _Wrong(PARSE_ERROR, "Not JSON") from error
    is_one = (
        isinstance(message, dict)
        and message.get("jsonrpc") == "2.0"
        and isinstance(message.get("method"), str)
        and isinstance(message.get("params", {}), dict)
        and isinstance(message.get("id", 0), str | int)
    )
    if not is_one:
        raise _Wrong(INVALID_REQUEST, "Not a single JSON-RPC request")
    return message


def _check_version(message: dict[str, Any], request: Request) -> bool:
    """Whether the program speaks the newer protocol. Its headers repeat the body."""
    header = request.headers.get("mcp-protocol-version")
    meta = message.get("params", {}).get("_meta")
    meta = meta if isinstance(meta, dict) else {}
    version = meta.get(f"{META}protocolVersion")

    if version is None:
        if message["method"] == "initialize" or header in (None, *LEGACY):
            return False
        if header != MODERN:
            raise _wrong_version(header)
        raise _Wrong(INVALID_PARAMS, "`_meta` does not name the protocol version")

    if header != version:
        raise _Wrong(WRONG_HEADER, "MCP-Protocol-Version differs from the body")
    if version != MODERN:
        raise _wrong_version(version)
    if "id" not in message:
        return True
    if not isinstance(meta.get(f"{META}clientCapabilities"), dict):
        raise _Wrong(INVALID_PARAMS, "`_meta` does not name the client capabilities")
    if request.headers.get("mcp-method") != message["method"]:
        raise _Wrong(WRONG_HEADER, "Mcp-Method differs from the body")
    if message["method"] == "tools/call":
        name = _decode(request.headers.get("mcp-name"))
        if name is None or name != message["params"].get("name"):
            raise _Wrong(WRONG_HEADER, "Mcp-Name differs from the body")
    return True


def _wrong_version(asked: Any) -> _Wrong:
    supported = [MODERN, *LEGACY]
    return _Wrong(
        WRONG_VERSION,
        "Unsupported protocol version",
        supported=supported,
        requested=str(asked)[:50],
    )


def _decode(value: str | None) -> str | None:
    """A header can carry only ASCII: other letters come as `=?base64?...?=`."""
    if value is None or not (value.startswith("=?base64?") and value.endswith("?=")):
        return value
    try:
        return base64.b64decode(value[9:-2], validate=True).decode()
    except (binascii.Error, UnicodeDecodeError):
        return None


async def _answer(
    tenant: Tenant, message: dict[str, Any], asking: Asking, is_modern: bool
) -> dict[str, Any]:
    params = message.get("params", {})
    kept = {"ttlMs": KEPT, "cacheScope": "private"} if is_modern else {}
    match message["method"]:
        case "initialize" if not is_modern:
            asked = params.get("protocolVersion")
            return {
                "protocolVersion": asked if asked in LEGACY else LEGACY[0],
                "capabilities": {"tools": {}},
                "serverInfo": SERVER,
                "instructions": INSTRUCTIONS,
            }
        case "ping" if not is_modern:
            return {}
        case "server/discover":
            return {
                "supportedVersions": [MODERN, *LEGACY],
                "capabilities": {"tools": {}},
                "instructions": INSTRUCTIONS,
                **kept,
            }
        case "tools/list":
            return {"tools": [_describe(tool) for tool in tools_for(tenant)], **kept}
        case "tools/call":
            return await _call(tenant, params, asking)
        case method:
            status = 404 if is_modern else 200
            raise _Wrong(NO_METHOD, f"There is no {method[:50]!r} here", status)


def _describe(tool: Any) -> dict[str, Any]:
    return {
        "name": tool.name,
        "description": tool.description,
        "inputSchema": tool.schema,
        "annotations": {"readOnlyHint": True, "openWorldHint": False},
    }


async def _call(
    tenant: Tenant, params: dict[str, Any], asking: Asking
) -> dict[str, Any]:
    name, arguments = params.get("name"), params.get("arguments") or {}
    if not isinstance(arguments, dict):
        raise _Wrong(INVALID_PARAMS, "`arguments` must be an object")
    if name not in TOOLS:
        raise _Wrong(INVALID_PARAMS, f"Unknown tool: {str(name)[:50]}")
    told = await use(tenant, name, arguments, asking)
    return {
        "content": [{"type": "text", "text": told.text}],
        "isError": told.is_error,
    }
