"""Requests to an address that somebody else has chosen.

Such an address must not lead inside our network. The name is looked up once, every
address behind it must be a public one, and the connection goes to exactly that address:
the name cannot change in between.
"""

import asyncio
import ipaddress
import socket
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any
from urllib.parse import SplitResult, urlsplit

import httpx


class NotPublic(OSError):
    """It leads somewhere inside, or nowhere."""


def split_address(address: str) -> SplitResult:
    """Only a plain https address of a site. ValueError: it is not."""
    parts = urlsplit(address)
    is_plain = (
        len(address) <= 500
        and parts.scheme == "https"
        and parts.hostname
        and not {".", ".."} & set(parts.path.split("/"))
        and parts.port in (None, 443)
        and not (parts.fragment or parts.username or parts.password)
        and address.isascii()
        and address.isprintable()
        and " " not in address
    )
    if not is_plain:
        raise ValueError("Not a plain https address")
    return parts


def is_public(address: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    inner = getattr(address, "ipv4_mapped", None) or getattr(address, "sixtofour", None)
    if inner is not None:
        return is_public(inner)
    return address.is_global and not address.is_multicast


async def find_public(host: str) -> str:
    """The address to connect to, as it is written in a URL."""
    loop = asyncio.get_running_loop()
    found = await loop.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    addresses = [ipaddress.ip_address(row[4][0]) for row in found]
    if not addresses or not all(map(is_public, addresses)):
        raise NotPublic(f"{host} is not a public address")
    first = addresses[0]
    return f"[{first}]" if first.version == 6 else str(first)


@asynccontextmanager
async def ask(
    method: str, address: str, *, timeout: float, headers: dict[str, str], **more: Any
) -> AsyncIterator[httpx.Response]:
    """Redirects are not followed: they could lead anywhere."""
    parts = split_address(address)
    host = parts.hostname or ""
    target = await find_public(host)
    path = (parts.path or "/") + (f"?{parts.query}" if parts.query else "")
    async with (
        httpx.AsyncClient(timeout=timeout, trust_env=False) as client,
        client.stream(
            method,
            f"https://{target}{path}",
            headers={"Host": host, **headers},
            extensions={"sni_hostname": host},  # the certificate is checked against it
            **more,
        ) as response,
    ):
        yield response
