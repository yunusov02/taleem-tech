"""Programs that ask to be connected: who they are and where they may send people back.

A program says who it is in one of two ways:
- its `client_id` is an address of a document about it (Client ID Metadata Document).
  The name of the site in the address cannot be forged, so it is shown to the person;
- it has registered a moment ago (RFC 7591, for older programs). We keep nothing: the
  `client_id` is what it has told, signed by us. It can call itself anything.
"""

import asyncio
import hashlib
import ipaddress
import json
import re
import socket
from datetime import timedelta
from typing import Any
from urllib.parse import SplitResult, urlsplit

import httpx
from pydantic import BaseModel, Field, ValidationError, field_validator

from apps.auth.security import create_token, decode_token
from apps.db.redis import keep, kept
from apps.errors import ApiError, ErrorCode
from apps.schemas import Output

KIND = "mcp-client"
LIFETIME = timedelta(days=3650)
KEPT = 3600  # seconds: how long a document is not asked for again
LARGEST = 64 * 1024
TIMEOUT = 5
LOCAL = {"localhost", "127.0.0.1", "::1"}
# Programs that are opened by an address of their own. Not any scheme: `javascript:`
# would run inside Tizm.
APPS = {"claude", "cursor", "vscode", "vscode-insiders", "windsurf"}


class Client(Output):
    """A program as far as we know it."""

    client_id: str
    name: str
    redirect_uris: list[str]
    site: str  # whose it is, or where it sends people back to
    is_proven: bool  # false: it has only told us its name


class _Told(BaseModel):
    """What a program tells about itself. There may be more: it is of no use here."""

    client_id: str | None = None
    client_name: str = Field(min_length=1, max_length=100)
    redirect_uris: list[str] = Field(min_length=1, max_length=10)

    @field_validator("client_name")
    @classmethod
    def _one_line(cls, name: str) -> str:
        name = " ".join("".join(c for c in name if c.isprintable()).split())
        if not name:
            raise ValueError("The name is empty")
        return name

    @field_validator("redirect_uris")
    @classmethod
    def _are_safe(cls, uris: list[str]) -> list[str]:
        for uri in uris:
            if len(uri) > 500 or not is_safe(uri):
                raise ValueError(f"{uri[:100]!r} is not allowed here")
        return uris


def is_safe(uri: str) -> bool:
    """HTTPS, this very computer, or a program that is known to us."""
    try:
        parts = urlsplit(uri)
        host = parts.hostname
    except ValueError:
        return False
    if parts.fragment or parts.username or re.search(r"[\s\\]", uri):
        return False
    if parts.scheme == "http":
        return host in LOCAL
    return bool(host) and (parts.scheme == "https" or parts.scheme in APPS)


def is_known_address(client: Client, uri: str) -> bool:
    """One of those the program has named. On a person's computer any port will do."""
    return is_safe(uri) and any(
        uri == known or _without_port(uri) == _without_port(known)
        for known in client.redirect_uris
    )


def _without_port(uri: str) -> Any:
    parts = urlsplit(uri)
    is_local = parts.scheme == "http" and parts.hostname in LOCAL
    return (parts.hostname, parts.path, parts.query) if is_local else uri


def site_of(uri: str) -> str:
    parts = urlsplit(uri)
    if parts.hostname in LOCAL:
        return "localhost"
    return (parts.hostname or "") if parts.scheme == "https" else parts.scheme


# --- programs that register -----------------------------------------------


def register(told: Any) -> tuple[str, _Told]:
    known = _read(told)
    data = {"name": known.client_name, "uris": known.redirect_uris}
    return create_token(KIND, data, LIFETIME), known


def _read(told: Any) -> _Told:
    try:
        return _Told.model_validate(told)
    except ValidationError as error:
        problem = error.errors(include_url=False)[0]
        where = ".".join(map(str, problem["loc"]))
        raise _unknown(f"{where}: {problem['msg']}") from error


def _unknown(reason: str) -> ApiError:
    return ApiError(ErrorCode.PROGRAM_UNKNOWN, reason=reason)


async def find_client(client_id: str) -> Client:
    if client_id.startswith("https://"):
        return await _ask(client_id)
    data = decode_token(KIND, client_id)
    if data is None:
        raise _unknown("it has not registered here")
    return Client(
        client_id=client_id,
        name=data["name"],
        redirect_uris=data["uris"],
        site=site_of(data["uris"][0]),
        is_proven=False,
    )


# --- programs with a document ---------------------------------------------


async def _ask(address: str) -> Client:
    place = f"mcp-client:{hashlib.sha256(address.encode()).hexdigest()}"
    if found := await kept(place):
        return Client.model_validate_json(found)

    parts = _check(address)
    try:
        told = json.loads(await _fetch(parts))
    except (httpx.HTTPError, OSError, ValueError) as error:
        raise _unknown("its document cannot be read") from error
    known = _read(told)
    if known.client_id != address:
        raise _unknown("its document is about another program")
    client = Client(
        client_id=address,
        name=known.client_name,
        redirect_uris=known.redirect_uris,
        site=parts.hostname or "",
        is_proven=True,
    )
    await keep(place, client.model_dump_json(), KEPT)
    return client


def _check(address: str) -> SplitResult:
    try:
        parts = urlsplit(address)
        port = parts.port
    except ValueError as error:
        raise _unknown("its address is wrong") from error
    is_plain = (
        len(address) <= 500
        and parts.hostname
        and parts.path.startswith("/")
        and not {".", ".."} & set(parts.path.split("/"))
        and port in (None, 443)
        and not (parts.fragment or parts.username or parts.password)
        and address.isascii()
        and address.isprintable()
        and " " not in address
    )
    if not is_plain:
        raise _unknown("its address is wrong")
    return parts


async def _fetch(parts: SplitResult) -> bytes:
    """Somebody else chooses this address, so it must not lead inside our network.

    The name is looked up once, every address behind it must be a public one, and the
    connection goes to exactly that address: the name cannot change in between.
    """
    host = parts.hostname or ""
    loop = asyncio.get_running_loop()
    found = await loop.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    addresses = [ipaddress.ip_address(row[4][0]) for row in found]
    if not addresses or not all(map(is_public, addresses)):
        raise OSError("Not a public address")
    target = f"[{addresses[0]}]" if addresses[0].version == 6 else str(addresses[0])
    path = parts.path + (f"?{parts.query}" if parts.query else "")

    async with (
        httpx.AsyncClient(timeout=TIMEOUT, trust_env=False) as client,
        client.stream(
            "GET",
            f"https://{target}{path}",
            headers={"Host": host, "Accept": "application/json"},
            extensions={"sni_hostname": host},  # the certificate is checked against it
        ) as response,
    ):
        if response.status_code != 200:  # a redirect could lead anywhere
            raise OSError(f"Answered {response.status_code}")
        body = b""
        async for part in response.aiter_bytes():
            body += part
            if len(body) > LARGEST:
                raise OSError("Too large")
    return body


def is_public(address: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    inner = getattr(address, "ipv4_mapped", None) or getattr(address, "sixtofour", None)
    if inner is not None:
        return is_public(inner)
    return address.is_global and not address.is_multicast
