"""Cards for students who have no phone. The screen at the entrance reads them."""

from collections.abc import Sequence

from apps.centre.models import Centre
from apps.documents.paper import Paper
from apps.student.models import Student

WIDTH, HEIGHT = 85.6, 54.0  # a bank card
COLUMNS, ROWS = 2, 5
LEFT, TOP = (210 - COLUMNS * WIDTH) / 2, (297 - ROWS * HEIGHT) / 2
QR = 34


def draw_cards(centre: Centre, students: Sequence[Student]) -> Paper:
    paper = Paper(margin=10)
    paper.set_auto_page_break(False)
    paper.set_draw_color(190)  # where to cut
    for index, student in enumerate(students):
        place = index % (COLUMNS * ROWS)
        if index and place == 0:
            paper.add_page()
        x = LEFT + place % COLUMNS * WIDTH
        y = TOP + place // COLUMNS * HEIGHT
        paper.rect(x, y, WIDTH, HEIGHT)
        paper.qr(student.code, x=x + WIDTH - QR - 5, y=y + 7, size=QR)
        width = WIDTH - QR - 14
        for text, size, bold, offset in (
            (centre.name, 9, False, 7),
            (student.name, 13, True, 17),
        ):
            paper.set_xy(x + 5, y + offset)
            paper.set_font("Noto", "B" if bold else "", size)
            paper.multi_cell(width, size * 0.46, text, align="L", max_line_height=6)
        paper.set_font("Noto", size=9)
        paper.set_xy(x + WIDTH - QR - 5, y + 7 + QR + 2)
        paper.cell(QR, 5, student.code, align="C")
    return paper
