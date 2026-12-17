"""What the whole world sees behind a name."""

import ipaddress
from dataclasses import dataclass
from urllib.parse import urlsplit

from dns.asyncresolver import resolve
from dns.exception import DNSException
from dns.resolver import NXDOMAIN, NoAnswer

from apps.settings import settings

PROOF_AT = "_tizm"
PATIENCE = 5.0


class Silent(Exception):
    """Nobody has answered. That says nothing about the name."""


@dataclass(frozen=True)
class View:
    texts: frozenset[str]  # of the place where the proof must be
    addresses: frozenset[str]


async def _ask(name: str, kind: str) -> list:
    try:
        return list(await resolve(name, kind, lifetime=PATIENCE))
    except (NXDOMAIN, NoAnswer):
        return []
    except DNSException as error:
        raise Silent from error


async def find_addresses(name: str) -> frozenset[str]:
    rows = [*await _ask(name, "A"), *await _ask(name, "AAAA")]
    return frozenset(str(ipaddress.ip_address(row.address)) for row in rows)


async def look(name: str) -> View:
    rows = await _ask(f"{PROOF_AT}.{name}", "TXT")
    texts = (b"".join(row.strings).decode("ascii", "replace") for row in rows)
    return View(frozenset(map(str.strip, texts)), await find_addresses(name))


async def find_ours() -> frozenset[str]:
    """Where our own name leads: the name of the centre must lead there too."""
    found = await find_addresses(urlsplit(settings.PUBLIC_URL).hostname or "")
    if not found:
        raise Silent
    return found
