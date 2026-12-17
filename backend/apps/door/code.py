"""The code on the screen. It is new every few seconds, so a photo of it is useless."""

import base64
import hashlib
import hmac
import uuid

from apps import clock
from apps.settings import jwt_settings

# The links of campaigns have no dash in them, those of friends begin with "r-".
MARK = "d-"
STEP = 20  # seconds
# Time to open Telegram and to press "Start".
KEPT = 9
BRANCH, NUMBER, SIGNATURE = 22, 8, 16  # letters


class OldCode(Exception):
    """It was shown by one of our screens, but too long ago."""


def _letters(content: bytes) -> str:
    return base64.urlsafe_b64encode(content).decode().rstrip("=")


def _sign(text: str) -> str:
    key = hashlib.sha256(b"door" + jwt_settings.SECRET_KEY.encode()).digest()
    return _letters(hmac.new(key, text.encode(), hashlib.sha256).digest()[:12])


def _now() -> int:
    return int(clock.now().timestamp()) // STEP


def new_code(branch_id: uuid.UUID) -> str:
    """For ?start= of Telegram: no more than 64 letters, digits, _ and -."""
    text = f"{_letters(branch_id.bytes)}{_now():0{NUMBER}x}"
    return f"{MARK}{text}{_sign(text)}"


def read_code(code: str) -> uuid.UUID | None:
    """The branch whose screen it was. Nothing, if it was not ours."""
    text, signature = code[len(MARK) : -SIGNATURE], code[-SIGNATURE:]
    if not code.startswith(MARK) or len(text) != BRANCH + NUMBER:
        return None
    if not hmac.compare_digest(signature.encode(), _sign(text).encode()):
        return None
    if not 0 <= _now() - int(text[BRANCH:], 16) <= KEPT:
        raise OldCode
    return uuid.UUID(bytes=base64.urlsafe_b64decode(text[:BRANCH] + "=="))
