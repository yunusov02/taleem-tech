"""The words of OnlinePBX. Everything else here knows only `Event`, `call`, `record`.

Events: https://kb.onlinepbx.ru/vebkhuki-onlinepbx
Requests: https://api2.onlinepbx.ru
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass
from enum import Enum, auto
from typing import Any
from urllib.parse import urlsplit

import httpx

from apps.calls.models import PhoneLine
from apps.db.redis import forget, keep, kept
from apps.types import CallDirection
from apps.validator import phone_validator

API = "https://api2.onlinepbx.ru"
TIMEOUT = httpx.Timeout(15)
# The key lives for three days after its last use.
KEY_SECONDS = 2 * 24 * 60 * 60
LONGEST_RECORDING = 50 * 1024 * 1024
LONGEST_CALL = 24 * 60 * 60


class Refused(Exception):
    """The address or the key is wrong, or they do not want to do it."""


class Silent(Exception):
    """No answer that we could read."""


# --- what they tell us ----------------------------------------------------


class Step(Enum):
    STARTED = auto()
    RINGING = auto()
    ANSWERED = auto()
    ENDED = auto()
    MISSED = auto()


@dataclass(frozen=True)
class Event:
    step: Step
    call_id: str
    direction: CallDirection
    phone_number: str | None  # of the other side
    extension: str | None  # ours
    talk_seconds: int = 0
    whole_seconds: int = 0  # with the ringing
    is_recorded: bool = False


_STEPS = {
    "call_start": Step.STARTED,
    "call_user_start": Step.RINGING,
    "call_answered": Step.ANSWERED,
    "call_transfer_answered": Step.ANSWERED,
    "call_end": Step.ENDED,
    "call_missed": Step.MISSED,
}
# "local" is left out: how colleagues talk to each other is not our business.
_DIRECTIONS = {"inbound": CallDirection.IN, "outbound": CallDirection.OUT}


def _digits(value: str) -> str:
    """510@example.onpbx.ru → 510"""
    return re.sub(r"\D", "", value.partition("@")[0])


def read_number(value: str) -> str | None:
    """They write 998901234567, 901234567 or +998..., and nothing if it is hidden."""
    digits = _digits(value)
    for spelling in (digits, f"+{digits}"):
        try:
            return phone_validator(spelling)
        except ValueError:
            continue
    return digits[:20] or None  # a short number of a service


def _extension(value: str) -> str | None:
    digits = _digits(value)
    return digits if 0 < len(digits) <= 5 else None


def _seconds(value: str) -> int:
    return min(int(value[:9]), LONGEST_CALL) if value.isdecimal() else 0


def read(form: Mapping[str, str]) -> Event | None:
    """None: it is not about a call with the outside world."""
    step = _STEPS.get(form.get("event", ""))
    direction = _DIRECTIONS.get(form.get("direction", ""))
    call_id = form.get("uuid", "")
    if step is None or direction is None or not 0 < len(call_id) <= 64:
        return None
    caller, callee = form.get("caller", ""), form.get("callee", "")
    theirs, ours = (
        (caller, callee) if direction is CallDirection.IN else (callee, caller)
    )
    if "callee_to" in form:  # given to a colleague: `caller` is one of ours then
        theirs, ours = "", form["callee_to"]
    talked = _seconds(form.get("dialog_duration", ""))
    return Event(
        step=step,
        call_id=call_id,
        direction=direction,
        phone_number=read_number(theirs),
        extension=_extension(ours),
        talk_seconds=talked,
        whole_seconds=_seconds(form.get("call_duration", "")),
        is_recorded=talked > 0 and bool(form.get("download_url")),
    )


# --- what we ask them -----------------------------------------------------


def _client(**options: Any) -> httpx.AsyncClient:
    """Tests replace this."""
    return httpx.AsyncClient(timeout=TIMEOUT, **options)


async def _post(path: str, data: dict[str, str], key: str = "") -> dict[str, Any]:
    headers = {"x-pbx-authentication": key} if key else {}
    try:
        async with _client() as client:
            response = await client.post(f"{API}/{path}", data=data, headers=headers)
        body = response.json()
    except (httpx.HTTPError, ValueError) as error:
        raise Silent(type(error).__name__) from None
    if not isinstance(body, dict):
        raise Silent("Not an object")
    return body


async def sign_in(domain: str, secret: str) -> str:
    """A key for the next requests, instead of the one from the cabinet."""
    body = await _post(f"{domain}/auth.json", {"auth_key": secret, "new": "true"})
    data = body.get("data")
    if str(body.get("status")) != "1" or not isinstance(data, dict):
        raise Refused(body.get("comment"))
    return f"{data.get('key_id')}:{data.get('key')}"


async def _ask(line: PhoneLine, path: str, data: dict[str, str]) -> Any:
    name = f"onlinepbx:{line.id}"
    key = await kept(name)
    for _ in range(2):
        if key is None:
            key = await sign_in(line.domain, line.secret)
            await keep(name, key, KEY_SECONDS)
        body = await _post(f"{line.domain}/{path}", data, key)
        if not body.get("isNotAuth"):
            break
        key = None  # they have forgotten us: once more with a new one
    if str(body.get("status")) != "1":
        raise Refused(body.get("comment"))
    return body.get("data")


async def forget_key(line: PhoneLine) -> None:
    await forget(f"onlinepbx:{line.id}")


async def call(line: PhoneLine, extension: str, phone_number: str) -> None:
    """Our telephone rings first. When it is picked up, the other one does."""
    data = {"from": extension, "to": phone_number.removeprefix("+")}
    await _ask(line, "call/now.json", data)


async def record(line: PhoneLine, call_id: str) -> bytes | None:
    """The recordings stay with them, as long as the contract says."""
    data = {"uuid": call_id, "download": "1"}
    link = await _ask(line, "mongo_history/search.json", data)
    if not isinstance(link, str):
        return None
    address = urlsplit(link)
    host = f".{address.hostname}"
    if address.scheme != "https" or not host.endswith((".onlinepbx.ru", ".onpbx.ru")):
        raise Silent("A strange link")
    content = bytearray()
    try:
        async with _client() as client, client.stream("GET", link) as response:
            if response.status_code != 200:
                return None
            async for part in response.aiter_bytes():
                content += part
                if len(content) > LONGEST_RECORDING:
                    raise Silent("Too long")
    except httpx.HTTPError as error:
        raise Silent(type(error).__name__) from None
    return bytes(content)
