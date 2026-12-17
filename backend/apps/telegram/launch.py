"""Who has opened the Mini App. Telegram signs it with the token of our bot.

https://core.telegram.org/bots/webapps#validating-data-received-via-the-mini-app
"""

import hashlib
import hmac
import json
from datetime import timedelta
from urllib.parse import parse_qsl

from apps import clock
from apps.settings import settings

LIFETIME = timedelta(days=1)


def _sign(key: bytes, text: str) -> bytes:
    return hmac.new(key, text.encode(), hashlib.sha256).digest()


def sign(fields: dict[str, str], bot_token: str) -> str:
    text = "\n".join(f"{name}={value}" for name, value in sorted(fields.items()))
    return _sign(_sign(b"WebAppData", bot_token), text).hex()


def read_launch(init_data: str) -> int | None:
    """The Telegram id of the person. None: not from Telegram, or too old."""
    if not settings.TELEGRAM_BOT_TOKEN:
        return None
    fields = dict(parse_qsl(init_data, keep_blank_values=True))
    signature = fields.pop("hash", "")
    expected = sign(fields, settings.TELEGRAM_BOT_TOKEN)
    if not hmac.compare_digest(signature.encode(), expected.encode()):
        return None
    try:
        opened_at = int(fields["auth_date"])
        telegram_id = json.loads(fields["user"])["id"]
    except (KeyError, TypeError, ValueError):
        return None
    if opened_at < (clock.now() - LIFETIME).timestamp():
        return None
    return telegram_id if isinstance(telegram_id, int) else None
