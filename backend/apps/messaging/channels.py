"""Ways to reach a person. Each one either succeeds or says what to do next."""

import logging
from typing import Any

import httpx

from apps.settings import settings

# The address of a request to Telegram contains the token of the bot.
logging.getLogger("httpx").setLevel(logging.WARNING)

TIMEOUT = httpx.Timeout(15)


class SendError(Exception):
    """This message cannot be sent, trying again will not help."""


class Blocked(SendError):
    """The person does not want to hear from us in Telegram."""


class TryLater(SendError):
    def __init__(self, reason: str, seconds: int | None = None):
        super().__init__(reason)
        self.seconds = seconds


def _client(**options: Any) -> httpx.AsyncClient:
    """Tests replace this."""
    return httpx.AsyncClient(timeout=TIMEOUT, **options)


async def _post(url: str, **options: Any) -> httpx.Response:
    try:
        async with _client() as client:
            response = await client.post(url, **options)
    except httpx.HTTPError as error:
        # Only the kind of the error: its text may contain the address.
        raise TryLater(type(error).__name__) from None
    if response.status_code >= 500:
        raise TryLater(f"HTTP {response.status_code}")
    return response


def _json(response: httpx.Response) -> dict[str, Any]:
    try:
        body = response.json()
    except ValueError:
        body = None
    return body if isinstance(body, dict) else {}


# --- Telegram -------------------------------------------------------------


def has_telegram() -> bool:
    return bool(settings.TELEGRAM_BOT_TOKEN)


async def telegram(method: str, **parameters: Any) -> Any:
    """https://core.telegram.org/bots/api"""
    url = f"https://api.telegram.org/bot{settings.TELEGRAM_BOT_TOKEN}/{method}"
    body = _json(await _post(url, json=parameters))
    if body.get("ok"):
        return body.get("result")
    reason = str(body.get("description", "No answer"))
    match body.get("error_code"):
        case 403:
            raise Blocked(reason)
        case 429:
            wait = body.get("parameters", {}).get("retry_after")
            raise TryLater(reason, wait)
    if "chat not found" in reason:
        raise Blocked(reason)
    raise SendError(reason)


# --- SMS ------------------------------------------------------------------

ESKIZ = "https://notify.eskiz.uz/api"
_eskiz_token: str | None = None


def has_sms() -> bool:
    return bool(settings.ESKIZ_EMAIL and settings.ESKIZ_PASSWORD)


async def _log_in_to_eskiz() -> str:
    global _eskiz_token
    account = {"email": settings.ESKIZ_EMAIL, "password": settings.ESKIZ_PASSWORD}
    answer = await _post(f"{ESKIZ}/auth/login", data=account)
    _eskiz_token = (_json(answer).get("data") or {}).get("token")
    if not _eskiz_token:
        # Wrong settings are corrected by a person, and then the message goes out.
        raise TryLater("Eskiz did not accept the login")
    return _eskiz_token


async def sms(phone_number: str, text: str) -> None:
    """Every text has to be approved by the provider before it is used."""
    form = {
        "mobile_phone": phone_number.removeprefix("+"),
        # These are in the alphabet of SMS, others would double the price.
        "message": text.translate(str.maketrans("ʻʼ‘’`", "'''''")),
        "from": settings.ESKIZ_SENDER,
    }
    for token in (_eskiz_token, None):
        if token is None:
            token = await _log_in_to_eskiz()
        response = await _post(
            f"{ESKIZ}/message/sms/send",
            data=form,
            headers={"Authorization": f"Bearer {token}"},
        )
        if response.status_code != 401:
            break
    if response.status_code == 429:
        raise TryLater("Too many requests")
    if not response.is_success:
        reason = _json(response).get("message") or f"HTTP {response.status_code}"
        raise SendError(str(reason))
