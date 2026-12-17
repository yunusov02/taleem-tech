"""Notifications of the browser (Web Push), for staff who have allowed them.

The browser gives an address at its own push service (Google, Mozilla, Apple) and two
keys. We encrypt for those keys (RFC 8291), so the service cannot read the text, and
sign with ours (VAPID, RFC 8292), so nobody else can use the address.
"""

import json
import os
from base64 import urlsafe_b64decode, urlsafe_b64encode
from datetime import timedelta
from functools import lru_cache
from typing import Any
from urllib.parse import urlsplit

import jwt
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.hashes import SHA256
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

from apps import clock
from apps.messaging import channels
from apps.messaging.channels import Blocked, SendError, TryLater
from apps.settings import settings

CURVE = ec.SECP256R1()
RECORD = 4096
SIGNED_FOR = timedelta(hours=12)

# The server calls an address that a browser has sent, so it must be one of these.
SERVICES = (
    "fcm.googleapis.com",
    "push.services.mozilla.com",
    "push.apple.com",
    "notify.windows.com",
)


def is_push_service(endpoint: str) -> bool:
    try:
        address = urlsplit(endpoint)
        port = address.port
    except ValueError:
        return False
    host = address.hostname or ""
    return (
        address.scheme == "https"
        and port in (None, 443)
        and address.username is None
        and any(host == name or host.endswith(f".{name}") for name in SERVICES)
    )


def decode(text: str) -> bytes:
    return urlsafe_b64decode(text + "=" * (-len(text) % 4))


def encode(value: bytes) -> str:
    return urlsafe_b64encode(value).rstrip(b"=").decode()


def _point(key: ec.EllipticCurvePrivateKey) -> bytes:
    return key.public_key().public_bytes(Encoding.X962, PublicFormat.UncompressedPoint)


# --- our own key ----------------------------------------------------------


def has_push() -> bool:
    return bool(settings.PUSH_PRIVATE_KEY)


@lru_cache(maxsize=2)
def _load(secret: str) -> ec.EllipticCurvePrivateKey:
    return ec.derive_private_key(int.from_bytes(decode(secret)), CURVE)


def public_key() -> str | None:
    """What a browser needs to subscribe. Every browser keeps the key it was given."""
    return encode(_point(_load(settings.PUSH_PRIVATE_KEY))) if has_push() else None


def create_key() -> str:
    number = ec.generate_private_key(CURVE).private_numbers().private_value
    return encode(number.to_bytes(32))


def _signature(endpoint: str) -> str:
    address = urlsplit(endpoint)
    claims = {
        "aud": f"{address.scheme}://{address.netloc}",
        "exp": int((clock.now() + SIGNED_FOR).timestamp()),
        "sub": settings.PUBLIC_URL,
    }
    token = jwt.encode(claims, _load(settings.PUSH_PRIVATE_KEY), algorithm="ES256")
    return f"vapid t={token}, k={public_key()}"


# --- one notification -----------------------------------------------------


def check_keys(p256dh: str, auth: str) -> None:
    """ValueError if nothing can be encrypted for them."""
    ec.EllipticCurvePublicKey.from_encoded_point(CURVE, decode(p256dh))
    if len(decode(auth)) != 16:
        raise ValueError("The secret of a browser has 16 bytes")


def _derive(secret: bytes, salt: bytes, info: bytes, length: int) -> bytes:
    return HKDF(SHA256(), length, salt, info).derive(secret)


def encrypt(
    text: bytes,
    p256dh: str,
    auth: str,
    key: ec.EllipticCurvePrivateKey | None = None,
    salt: bytes | None = None,
) -> bytes:
    """One record of `aes128gcm`. The last two arguments are for the test."""
    key = key or ec.generate_private_key(CURVE)
    salt = salt or os.urandom(16)
    theirs, ours = decode(p256dh), _point(key)
    shared = key.exchange(
        ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(CURVE, theirs)
    )
    secret = _derive(
        shared, decode(auth), b"WebPush: info\0" + theirs + ours, length=32
    )
    cipher = AESGCM(_derive(secret, salt, b"Content-Encoding: aes128gcm\0", 16))
    nonce = _derive(secret, salt, b"Content-Encoding: nonce\0", 12)
    head = salt + RECORD.to_bytes(4) + bytes([len(ours)]) + ours
    return head + cipher.encrypt(nonce, text + b"\x02", None)


async def push(
    endpoint: str, p256dh: str, auth: str, *, seconds: int, **content: Any
) -> None:
    """Blocked: the person has turned the notifications off, forget the address."""
    text = json.dumps(content, ensure_ascii=False).encode()
    response = await channels._post(
        endpoint,
        content=encrypt(text, p256dh, auth),
        headers={
            "Authorization": _signature(endpoint),
            "Content-Encoding": "aes128gcm",
            "Content-Type": "application/octet-stream",
            # After that time it would be old news.
            "TTL": str(max(seconds, 0)),
        },
    )
    if response.status_code in (404, 410):
        raise Blocked("The browser does not want it any more")
    if response.status_code == 429:
        wait = response.headers.get("Retry-After", "")
        raise TryLater("Too many requests", int(wait) if wait.isdigit() else None)
    if response.status_code >= 400:
        raise SendError(f"HTTP {response.status_code}")
