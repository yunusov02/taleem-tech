"""Our own telephone exchange: Asterisk, one for all centres (infra/asterisk).

A centre buys a number from any operator and enters its password here. We tell the
exchange about the number and about the staff who may answer, and it remembers that by
itself. Nothing is recorded.

The other way round it speaks to us like OnlinePBX does, in `extensions.conf`: there is
one address for both, and `service.hear` does not see a difference.

The names there: `<line>-line` is the number of the centre, `<line>-101-web` is a browser
and `<line>-101-desk` a telephone with a SIP program, both of the person with 101.
"""

import asyncio
import base64
import hashlib
import hmac
import ipaddress
import socket
from collections.abc import Iterable
from dataclasses import dataclass
from enum import Enum
from typing import Any

import httpx

from apps.auth.models import Membership
from apps.calls.models import PhoneLine
from apps.calls.onlinepbx import Refused, Silent
from apps.outside import is_public
from apps.settings import jwt_settings, settings

TIMEOUT = httpx.Timeout(5)
CONFIG = "ari/asterisk/config/dynamic/res_pjsip"
# An operator answers at once, or after the exchange has tried once more.
WAITS_FOR = 12


class Place(str, Enum):
    WEB = "web"
    DESK = "desk"


@dataclass(frozen=True)
class Thing:
    kind: str
    name: str
    fields: dict[str, str]


def is_on() -> bool:
    return bool(settings.PHONE_URL and settings.PHONE_PASSWORD)


# --- names and passwords --------------------------------------------------


def prefix(line: PhoneLine) -> str:
    return line.id.hex[:12]


def login_of(line: PhoneLine, member: Membership, place: Place) -> str:
    return f"{prefix(line)}-{member.extension}-{place.value}"


def password_of(line: PhoneLine, member: Membership, place: Place) -> str:
    """Not stored. Another one after the line is connected anew: `hook_key` changes."""
    words = f"telephone:{line.hook_key}:{member.id}:{member.extension}:{place.value}"
    key = jwt_settings.SECRET_KEY.encode()
    digest = hmac.new(key, words.encode(), hashlib.sha256).digest()
    # Somebody types it into a telephone: no capital letters, no 0, 1 and 8.
    return base64.b32encode(digest[:15]).decode().lower()


# --- what the exchange has to know ----------------------------------------


def _of_line(line: PhoneLine) -> list[Thing]:
    name = f"{prefix(line)}-line"
    host = line.domain.partition(":")[0]
    login = line.login or ""
    return [
        Thing(
            "auth",
            name,
            {"auth_type": "userpass", "username": login, "password": line.secret},
        ),
        Thing("aor", name, {"contact": f"sip:{line.domain}"}),
        Thing(
            "endpoint",
            name,
            {
                "context": "incoming",
                "disallow": "all",
                "allow": "alaw,ulaw",
                "aors": name,
                "outbound_auth": name,
                "from_user": login,
                "from_domain": host,
                "accountcode": line.hook_key,
                "direct_media": "no",
                "rtp_symmetric": "yes",
                "force_rport": "yes",
            },
        ),
        Thing(
            "registration",
            name,
            {
                "server_uri": f"sip:{line.domain}",
                "client_uri": f"sip:{login}@{line.domain}",
                "outbound_auth": name,
                # By this a call finds its centre: many have the same operator.
                "line": "yes",
                "endpoint": name,
                "contact_user": name,
                "retry_interval": "20",
                "forbidden_retry_interval": "300",
                "max_retries": "1000000",
                "expiration": "600",
            },
        ),
    ]


def _of_member(line: PhoneLine, member: Membership) -> list[Thing]:
    things = []
    for place in Place:
        name = login_of(line, member, place)
        password = password_of(line, member, place)
        endpoint = {
            "context": "outgoing",
            "disallow": "all",
            "allow": "opus,alaw,ulaw" if place is Place.WEB else "alaw,ulaw",
            "aors": name,
            "auth": name,
            "accountcode": line.hook_key,
            "callerid": f"<{line.phone_number}>",
            "direct_media": "no",
            "rtp_symmetric": "yes",
            "force_rport": "yes",
            "rewrite_contact": "yes",
        }
        if place is Place.WEB:
            endpoint["webrtc"] = "yes"
        # Tizm may be open in several tabs, and each of them rings.
        many = {
            "max_contacts": "5" if place is Place.WEB else "2",
            "remove_existing": "yes",
            "qualify_frequency": "30",
        }
        auth = {"auth_type": "userpass", "username": name, "password": password}
        things += [
            Thing("auth", name, auth),
            Thing("aor", name, many),
            Thing("endpoint", name, endpoint),
        ]
    return things


def who_rings(line: PhoneLine, members: Iterable[Membership]) -> str:
    """For the exchange: everybody who has an inner number, wherever they sit."""
    return ",".join(
        login_of(line, member, place) for member in members for place in Place
    )


# --- telling it -----------------------------------------------------------


def _client() -> httpx.AsyncClient:
    """Tests replace this."""
    return httpx.AsyncClient(
        base_url=f"{settings.PHONE_URL}/",
        auth=("tizm", settings.PHONE_PASSWORD or ""),
        timeout=TIMEOUT,
    )


async def _put(client: httpx.AsyncClient, thing: Thing) -> None:
    fields = [{"attribute": key, "value": text} for key, text in thing.fields.items()]
    address = f"{CONFIG}/{thing.kind}/{thing.name}"
    response = await client.put(address, json={"fields": fields})
    if response.status_code == 400:
        raise Refused(f"{thing.kind}: {response.text[:200]}")
    response.raise_for_status()


async def _remove(client: httpx.AsyncClient, name: str) -> None:
    for kind in ("registration", "endpoint", "aor", "auth"):
        response = await client.delete(f"{CONFIG}/{kind}/{name}")
        if response.status_code != 404:
            response.raise_for_status()


async def _names(client: httpx.AsyncClient, line: PhoneLine) -> set[str]:
    response = await client.get("ari/endpoints/PJSIP")
    if response.status_code == 404:  # nobody at all yet
        return set()
    response.raise_for_status()
    names = {row["resource"] for row in response.json()}
    return {name for name in names if name.startswith(f"{prefix(line)}-")}


async def tell(line: PhoneLine, members: Iterable[Membership]) -> None:
    """Everything about a centre. Whoever is not among `members` can no longer call."""
    things = _of_line(line)
    for member in members:
        things += _of_member(line, member)
    try:
        async with _client() as client:
            for name in await _names(client, line) - {thing.name for thing in things}:
                await _remove(client, name)
            for thing in things:
                await _put(client, thing)
    except (httpx.HTTPError, ValueError) as error:
        raise Silent(type(error).__name__) from None


async def forget(line: PhoneLine) -> None:
    try:
        async with _client() as client:
            # Also without an endpoint: the operator must not be asked any more.
            for name in await _names(client, line) | {f"{prefix(line)}-line"}:
                await _remove(client, name)
    except (httpx.HTTPError, ValueError) as error:
        raise Silent(type(error).__name__) from None


# --- what the operator says -----------------------------------------------


def _read_events(text: str) -> list[dict[str, str]]:
    """`Key: value` lines, with an empty line between the events."""
    events = []
    for block in text.replace("\r\n", "\n").split("\n\n"):
        pairs = (line.partition(": ") for line in block.splitlines())
        events.append({key: value for key, _, value in pairs})
    return events


async def state_of(line: PhoneLine) -> str | None:
    """Registered, Unregistered or Rejected. None: nothing is known about it."""
    params: dict[str, Any] = {
        "action": "Login",
        "username": "tizm",
        "secret": settings.PHONE_PASSWORD,
    }
    try:
        async with _client() as client:
            await client.get("rawman", params=params)  # the answer is a cookie
            params = {"action": "PJSIPShowRegistrationsOutbound"}
            response = await client.get("rawman", params=params)
    except httpx.HTTPError as error:
        raise Silent(type(error).__name__) from None
    for event in _read_events(response.text):
        is_ours = event.get("ObjectName") == f"{prefix(line)}-line"
        if is_ours and event.get("Event") == "OutboundRegistrationDetail":
            return event.get("Status")
    return None


async def check(line: PhoneLine) -> None:
    """Has the operator let us in? Raises if not."""
    for _ in range(WAITS_FOR):
        state = await state_of(line)
        if state == "Registered":
            return
        if state == "Rejected":
            raise Refused("The operator does not know this login")
        await asyncio.sleep(1)
    raise Refused("The operator does not answer")


async def must_be_outside(domain: str) -> None:
    """The address is written by a person: it must not lead into our own network."""
    if settings.PHONE_INNER_OPERATORS:
        return
    loop = asyncio.get_running_loop()
    host, _, port = domain.partition(":")
    try:
        found = await loop.getaddrinfo(host, int(port or 5060), type=socket.SOCK_DGRAM)
    except (OSError, ValueError):
        raise Refused("There is no such address") from None
    if not all(is_public(ipaddress.ip_address(row[4][0])) for row in found):
        raise Refused("The address is not a public one")
