"""How the parts of an exam become one score.

IELTS: the average of four bands, to the nearest half; a quarter goes up.
CEFR (the national certificate): the average of four parts out of 75.
DTM: right answers, each worth 1.1, 3.1 or 2.1 points, 189 at most.
"""

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

from apps.types import ExamKind

SKILLS = ("listening", "reading", "writing", "speaking")
HALF = Decimal("0.5")
WHOLE = Decimal(1)
CENT = Decimal("0.01")


@dataclass(frozen=True)
class Part:
    name: str
    highest: Decimal
    step: Decimal = WHOLE
    worth: Decimal = WHOLE  # points for one right answer


SCALES: dict[ExamKind, tuple[Part, ...]] = {
    ExamKind.IELTS: tuple(Part(name, Decimal(9), HALF) for name in SKILLS),
    ExamKind.CEFR: tuple(Part(name, Decimal(75), CENT) for name in SKILLS),
    ExamKind.DTM: (
        *(
            Part(name, Decimal(10), worth=Decimal("1.1"))
            for name in ("language", "maths", "history")
        ),
        Part("first", Decimal(30), worth=Decimal("3.1")),
        Part("second", Decimal(30), worth=Decimal("2.1")),
    ),
}
HIGHEST = {
    ExamKind.IELTS: Decimal(9),
    ExamKind.CEFR: Decimal(75),
    ExamKind.DTM: Decimal(189),
}
LEVELS = ((Decimal(65), "C1"), (Decimal(51), "B2"), (Decimal(38), "B1"))


def parts_of(kind: ExamKind, max_score: Decimal | None) -> tuple[Part, ...]:
    if kind is ExamKind.POINTS:
        return (Part("score", max_score or Decimal(0), CENT),)
    return SCALES[kind]


def in_order(kind: ExamKind, values: dict[str, str]) -> dict[str, str]:
    """The database keeps the parts in an order of its own."""
    names = [part.name for part in SCALES.get(kind, ())]
    return {name: values[name] for name in names} if names else values


def highest(kind: ExamKind, max_score: Decimal | None) -> Decimal:
    return max_score if kind is ExamKind.POINTS else HIGHEST[kind]


def fits(kind: ExamKind, max_score: Decimal | None, values: dict[str, Decimal]) -> bool:
    """Every part is there, and none is outside of its scale."""
    parts = parts_of(kind, max_score)
    return values.keys() == {part.name for part in parts} and all(
        0 <= values[part.name] <= part.highest and values[part.name] % part.step == 0
        for part in parts
    )


def count(
    kind: ExamKind, max_score: Decimal | None, values: dict[str, Decimal]
) -> tuple[Decimal, str | None]:
    """The score and, if the scale has them, the level."""
    total = sum(
        (values[part.name] * part.worth for part in parts_of(kind, max_score)),
        Decimal(0),
    )
    if kind is ExamKind.IELTS:
        halves = (total / 4 / HALF).quantize(WHOLE, ROUND_HALF_UP)
        return halves * HALF, None
    if kind is ExamKind.CEFR:
        # Not rounded to a whole number first: 50.75 is still B1.
        average = (total / 4).quantize(CENT, ROUND_HALF_UP)
        return average, next((name for least, name in LEVELS if average >= least), None)
    return total.quantize(CENT), None
