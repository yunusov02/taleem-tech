#!/usr/bin/env bash
# A message to the Telegram chat of the team. Without ALERT_* in .env it does nothing.
set -euo pipefail

[[ -n "${ALERT_TELEGRAM_TOKEN:-}" && -n "${ALERT_TELEGRAM_CHAT:-}" ]] || exit 0

# The token goes through a file descriptor: arguments are visible to every user.
curl --silent --show-error --fail --max-time 20 --output /dev/null \
    --data-urlencode "chat_id=$ALERT_TELEGRAM_CHAT" \
    --data-urlencode "text=Tizm: $1 to'xtab qoldi ($(hostname)). journalctl -u $1" \
    --config <(printf 'url = "https://api.telegram.org/bot%s/sendMessage"\n' "$ALERT_TELEGRAM_TOKEN")
