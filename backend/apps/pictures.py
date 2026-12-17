"""Small pictures in the database: logos of centres, prizes of the shop."""

from typing import Protocol

from fastapi import Response

from apps.errors import ApiError, ErrorCode

# The browser makes them small before sending (frontend: ui/picture.ts).
MAX_BYTES = 300 * 1024


class Picture(Protocol):
    media_type: str
    content: bytes


def _kind_of(content: bytes) -> str | None:
    """By what is inside, whatever the file is called.

    No SVG: it can carry a script, and it would run on our own address.
    """
    if content.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if content.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if content[:4] == b"RIFF" and content[8:12] == b"WEBP":
        return "image/webp"
    return None


def check_picture(content: bytes) -> str:
    """Its media type."""
    if len(content) > MAX_BYTES:
        raise ApiError(ErrorCode.FILE_TOO_LARGE)
    media_type = _kind_of(content)
    if media_type is None:
        raise ApiError(ErrorCode.NOT_A_PICTURE)
    return media_type


def show(picture: Picture) -> Response:
    """Another picture has another address, so browsers may keep it forever."""
    return Response(
        picture.content,
        media_type=picture.media_type,
        headers={
            "Cache-Control": "public, max-age=31536000, immutable",
            "Content-Security-Policy": "default-src 'none'",
            "X-Content-Type-Options": "nosniff",
        },
    )
