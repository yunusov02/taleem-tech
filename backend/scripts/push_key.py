"""Makes the key that signs notifications: write it into `.env` once.

    venv/bin/python -m scripts.push_key

With another key every browser has to allow notifications again.
"""

from apps.messaging.webpush import create_key

if __name__ == "__main__":
    print(f"PUSH_PRIVATE_KEY={create_key()}")
