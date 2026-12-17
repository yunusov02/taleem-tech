"""Connects the bot: where it sends its events, and the button that opens Tizm.

    venv/bin/python -m scripts.telegram

Needs TELEGRAM_BOT_TOKEN, TELEGRAM_BOT_NAME and an https PUBLIC_URL in `.env`. Run it
again after any of them, or SECRET_KEY, has changed.
"""

import asyncio

from apps.messaging.channels import SendError, has_telegram, telegram
from apps.routes import API_PREFIX
from apps.settings import settings
from apps.telegram.routes import webhook_secret


async def connect() -> None:
    if not has_telegram():
        raise SystemExit("TELEGRAM_BOT_TOKEN is not set in .env")
    if not settings.PUBLIC_URL.startswith("https://"):
        raise SystemExit("Telegram needs an https PUBLIC_URL")
    bot = await telegram("getMe")
    if settings.TELEGRAM_BOT_NAME != bot["username"]:
        raise SystemExit(f"Write TELEGRAM_BOT_NAME={bot['username']} into .env")

    await telegram(
        "setWebhook",
        url=f"{settings.PUBLIC_URL}{API_PREFIX}/telegram/webhook",
        secret_token=webhook_secret(),
        allowed_updates=["message", "my_chat_member"],
    )
    app = {"url": f"{settings.PUBLIC_URL}/tg"}
    button = {"type": "web_app", "text": "Tizm", "web_app": app}
    await telegram("setChatMenuButton", menu_button=button)
    print(f"@{bot['username']} is connected to {settings.PUBLIC_URL}")


if __name__ == "__main__":
    try:
        asyncio.run(connect())
    except SendError as error:
        raise SystemExit(f"Telegram: {error}") from None
