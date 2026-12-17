"""Printed pages. Everything that knows how a PDF is made is here."""

from decimal import Decimal
from io import BytesIO
from pathlib import Path
from typing import Any

import segno
from fastapi import Response
from fpdf import FPDF

from apps.documents.words import Language, say

PDF = "application/pdf"
# For the routes that give a paper.
FILE: dict[str, Any] = {
    "response_class": Response,
    "responses": {200: {"content": {PDF: {}}}},
}
FONTS = Path(__file__).parent / "fonts"
MARGIN = 18


def money(amount: Decimal) -> str:
    """With a dash for a minus: the font has no "−", and leaves out what it has not."""
    return f"{amount:,.0f}".replace(",", "\u00a0").replace("-", "–")


class Paper(FPDF):
    def __init__(
        self,
        language: Language = "uz",
        *,
        orientation: str = "portrait",
        size: str | tuple[float, float] = "A4",
        margin: float = MARGIN,
    ):
        super().__init__(orientation=orientation, unit="mm", format=size)
        self.language: Language = language
        self.add_font("Noto", "", FONTS / "NotoSans-Regular.ttf")
        self.add_font("Noto", "B", FONTS / "NotoSans-Bold.ttf")
        self.set_margin(margin)
        self.set_auto_page_break(True, margin)
        self.alias_nb_pages("{nb}")
        self.add_page()
        self.set_font("Noto", size=10.5)

    def footer(self) -> None:
        if self.page_no() > 1:
            self.set_y(-12)
            self.set_font("Noto", size=8)
            self.cell(0, 5, say("page", self.language, page=self.page_no()), align="C")

    def say(self, word: str, **values: object) -> str:
        return say(word, self.language, **values)

    def line_of(self, text: str, *, bold=False, size=10.5, align="L", height=None):
        """One paragraph, as many lines as it needs."""
        self.set_font("Noto", "B" if bold else "", size)
        self.multi_cell(
            0, height or size * 0.5, text, align=align, new_x="LMARGIN", new_y="NEXT"
        )

    def picture(self, content: bytes, *, width: float, height: float) -> None:
        """As large as fits, in the middle."""
        left = (self.w - width) / 2
        self.image(
            BytesIO(content), left, self.y, width, height, keep_aspect_ratio=True
        )
        self.set_y(self.y + height)

    def qr(self, text: str, *, x: float, y: float, size: float) -> None:
        """Drawn as squares: sharp on any printer."""
        # Not `make`: a short text would become a micro code, which few cameras read.
        code = segno.make_qr(text, error="m")
        matrix = [bytes(row) for row in code.matrix]
        cell = size / len(matrix)
        self.set_fill_color(0)
        for row, line in enumerate(matrix):
            for column, is_dark in enumerate(line):
                if is_dark:
                    # A little wider, or thin white lines appear between the squares.
                    self.rect(
                        x + column * cell, y + row * cell, cell * 1.03, cell * 1.03, "F"
                    )

    def rich(self, text: str, *, height: float = 5.6) -> None:
        """`# title`, `## heading`, `**bold**`; an empty line begins a paragraph."""
        for line in text.splitlines():
            line = line.strip()
            if not line:
                self.ln(2.5)
            elif line.startswith("## "):
                self.ln(2)
                self.line_of(line[3:], bold=True, size=11.5, height=6.5)
                self.ln(1)
            elif line.startswith("# "):
                self.line_of(line[2:], bold=True, size=14, align="C", height=8)
                self.ln(2)
            else:
                for index, part in enumerate(line.split("**")):
                    self.set_font("Noto", "B" if index % 2 else "", 10.5)
                    self.write(height, part)
                self.ln(height)

    def signatures(self, *names: str) -> None:
        if self.y > self.h - 50:
            self.add_page()
        self.ln(10)
        width = self.epw / len(names)
        self.set_font("Noto", "B", 10)
        for name in names:
            self.cell(width, 6, name)
        self.ln(14)
        for index in range(len(names)):
            left = self.l_margin + index * width
            self.line(left, self.y, left + width * 0.8, self.y)
        self.ln(4)


def answer(paper: FPDF, name: str) -> Response:
    """Shown in the browser: from there it is printed or saved."""
    return Response(
        bytes(paper.output()),
        media_type=PDF,
        headers={
            "Content-Disposition": f'inline; filename="{name}.pdf"',
            "Cache-Control": "private, no-store",
        },
    )
