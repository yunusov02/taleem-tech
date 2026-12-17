"""The picture of a tab and of a program on the phone, made of the logo of a centre."""

import base64
import io
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, UnidentifiedImageError

from apps.site.page import COLOURS
from apps.types import SiteColour

FONT = Path(__file__).parent.parent / "documents/fonts/NotoSans-Bold.ttf"
MOST_POINTS = 4096 * 4096  # a small file can hold a picture that fills the memory


def _open(logo: bytes) -> Image.Image | None:
    try:
        with Image.open(io.BytesIO(logo)) as picture:
            if picture.width * picture.height > MOST_POINTS:
                return None
            return picture.convert("RGBA")
    except (UnidentifiedImageError, OSError, ValueError):
        return None


def _letter(icon: Image.Image, letter: str) -> None:
    size = icon.width
    font = ImageFont.truetype(FONT, round(size * 0.56))
    middle = (size / 2, size / 2)
    ImageDraw.Draw(icon).text(middle, letter, fill="#fff", font=font, anchor="mm")


@lru_cache(maxsize=64)
def draw(
    logo: bytes | None, name: str, colour: SiteColour, size: int, is_full: bool
) -> bytes:
    """PNG. `is_full`: the phone cuts the corners itself, and a part of the edge too."""
    picture = _open(logo) if logo else None
    ground = "#ffffff" if picture else COLOURS[colour]
    icon = Image.new("RGBA", (size, size), ground)
    if picture:
        room = round(size * (0.62 if is_full else 0.8))
        picture.thumbnail((room, room), Image.Resampling.LANCZOS)
        if max(picture.size) < room:  # `thumbnail` never makes it larger
            scale = room / max(picture.size)
            wanted = tuple(max(1, round(side * scale)) for side in picture.size)
            picture = picture.resize(wanted, Image.Resampling.LANCZOS)
        corner = tuple((size - side) // 2 for side in picture.size)
        icon.alpha_composite(picture, corner)
    else:
        _letter(icon, name.strip()[:1].upper() or "T")
    if not is_full:
        mask = Image.new("L", (size * 4, size * 4), 0)
        shape = ((0, 0), (size * 4 - 1, size * 4 - 1))
        ImageDraw.Draw(mask).rounded_rectangle(shape, size * 0.9, fill=255)
        icon.putalpha(mask.resize((size, size), Image.Resampling.LANCZOS))
    file = io.BytesIO()
    icon.save(file, "PNG", optimize=True)
    return file.getvalue()


def as_svg(png: bytes) -> str:
    """The page asks for an SVG by name, and browsers believe the name."""
    data = base64.b64encode(png).decode()
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 96 96">'
        f'<image width="96" height="96" href="data:image/png;base64,{data}"/></svg>'
    )
