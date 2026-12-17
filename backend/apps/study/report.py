"""The progress of a student as a printed page, for a meeting with the parents."""

from decimal import Decimal
from typing import Any

from apps.auth.tenancy import Tenant
from apps.documents.paper import Paper
from apps.documents.words import Language
from apps.student.models import Student
from apps.types import AttendanceStatus


def _short(score: Decimal | str) -> str:
    return f"{Decimal(score).normalize():f}"


def draw(
    tenant: Tenant, student: Student, progress: dict[str, Any], language: Language
) -> Paper:
    paper = Paper(language)
    paper.line_of(tenant.centre.name, size=10)
    paper.ln(3)
    paper.line_of(paper.say("progress"), bold=True, size=17, height=9)
    paper.line_of(student.name, bold=True, size=13, height=7)
    paper.line_of(f"{progress['first']:%d.%m.%Y} – {progress['last']:%d.%m.%Y}")
    if not progress["groups"] and not progress["exams"]:
        paper.ln(6)
        paper.line_of(paper.say("nothing"))

    for row in progress["groups"]:
        paper.ln(6)
        title = f"{row['group'].name} ({row['course']})"
        paper.line_of(title, bold=True, size=12.5, height=7)
        _line(paper, "lessons", str(row["lessons"]))
        for status in AttendanceStatus:
            if count := row[status.value]:
                share = round(100 * count / row["lessons"])
                _line(paper, status.value, f"{count} ({share}%)")
        if row["grade"] is not None:
            _line(paper, "grade", _short(row["grade"]))
        if any(row["homework"].values()):
            _line(paper, "homework", paper.say("homework_counts", **row["homework"]))
        if row["topics"]:
            _line(paper, "topics", "; ".join(row["topics"]))

    if progress["exams"]:
        paper.ln(7)
        paper.line_of(paper.say("exams"), bold=True, size=12.5, height=7)
        paper.ln(1)
        _exams(paper, progress["exams"])
    return paper


def _line(paper: Paper, word: str, value: str) -> None:
    top, name = paper.y, 50
    paper.set_font("Noto", size=10)
    paper.set_text_color(96, 104, 124)
    paper.cell(name, 6, paper.say(word))
    paper.set_text_color(0)
    paper.set_xy(paper.l_margin + name, top)
    paper.multi_cell(0, 6, value, new_x="LMARGIN", new_y="NEXT", align="L")


def _exams(paper: Paper, exams: list[dict[str, Any]]) -> None:
    paper.set_font("Noto", size=9.5)
    with paper.table(
        col_widths=(22, 38, 66, 22, 16),
        line_height=5.5,
        text_align="LEFT",
        padding=1,
        borders_layout="HORIZONTAL_LINES",
    ) as table:
        heading = table.row()
        for word in ("day", "exam", "parts", "score", "level"):
            heading.cell(paper.say(word))
        for exam in exams:
            parts = ", ".join(
                f"{paper.say(name)} {_short(value)}"
                for name, value in exam["parts"].items()
                if name != "score"
            )
            row = table.row()
            row.cell(f"{exam['held_on']:%d.%m.%Y}")
            row.cell(exam["name"])
            row.cell(parts)
            row.cell(f"{_short(exam['score'])} / {_short(exam['highest'])}")
            row.cell(exam["level"] or "")
