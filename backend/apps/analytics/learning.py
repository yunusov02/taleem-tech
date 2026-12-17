"""Learning from those who have left: plain logistic regression.

Nothing but arithmetic, no database. A dozen of features and a few thousand rows need no
library, and every weight can be read by a person.
"""

import math
from collections.abc import Sequence
from dataclasses import asdict, dataclass

from apps.analytics.facts import Facts

Row = list[float]

RIDGE = 1.0  # keeps the weights small where there is little to learn from
STEPS = 25


def features(one: Facts) -> dict[str, float | None]:
    """None: not known. Everything grows with the danger, as far as we can guess."""
    fell = None
    if one.share is not None and one.share_before is not None:
        fell = max(one.share_before - one.share, 0) / 100
    return {
        "missed": float(min(one.missed, 6)),
        "absent": None if one.share is None else 1 - one.share / 100,
        "fell": fell,
        "grade": None if one.grade is None else 5 - float(one.grade),
        "debt": float(one.debt > 0),
        "homework": float(min(one.homework_missed, 6)),
        "frozen": min(one.frozen_days, 90) / 30,
        "new": math.exp(-one.months / 2),  # the first months are the hardest
        "one_group": float(one.groups == 1),
    }


NAMES = tuple(features(Facts()))


@dataclass
class Model:
    """What is kept of the learning. Numbers of a whole centre, nobody's name."""

    means: Row
    spreads: Row
    weights: Row  # the first one belongs to nothing: how often anybody leaves

    def chance(self, one: Facts) -> float:
        """From 0 to 1: that they will have left a month from now."""
        return _sigmoid(_dot(self.weights, self._scaled(one)))

    def _scaled(self, one: Facts) -> Row:
        values = features(one).values()
        return _scale(values, self.means, self.spreads)

    def to_json(self) -> dict:
        return {name: [round(x, 6) for x in row] for name, row in asdict(self).items()}


def learn(people: Sequence[Facts], has_left: Sequence[bool]) -> Model:
    rows = [list(features(one).values()) for one in people]
    means, spreads = [], []
    for column in zip(*rows, strict=True):
        known = [value for value in column if value is not None]
        mean = sum(known) / len(known) if known else 0.0
        variance = sum((value - mean) ** 2 for value in known) / max(len(known), 1)
        means.append(mean)
        spreads.append(math.sqrt(variance) or 1.0)
    scaled = [_scale(row, means, spreads) for row in rows]
    return Model(means, spreads, _fit(scaled, has_left))


def _scale(row, means: Row, spreads: Row) -> Row:
    """What is not known counts as usual."""
    return [1.0] + [
        0.0 if value is None else (value - mean) / spread
        for value, mean, spread in zip(row, means, spreads, strict=True)
    ]


def _dot(a: Row, b: Row) -> float:
    return sum(x * y for x, y in zip(a, b, strict=True))


def _sigmoid(x: float) -> float:
    return 1 / (1 + math.exp(-max(min(x, 35.0), -35.0)))


def _fit(rows: Sequence[Row], answers: Sequence[bool]) -> Row:
    """Newton's method: a handful of steps is enough."""
    size = len(rows[0])
    weights = [0.0] * size
    for _ in range(STEPS):
        slope = [-RIDGE * w if i else 0.0 for i, w in enumerate(weights)]
        curve = [[0.0] * size for _ in range(size)]
        for i in range(size):
            curve[i][i] = RIDGE if i else 1e-9
        for row, answer in zip(rows, answers, strict=True):
            guess = _sigmoid(_dot(weights, row))
            error, weight = answer - guess, guess * (1 - guess)
            for i, x in enumerate(row):
                slope[i] += error * x
                line, scaled = curve[i], weight * x
                for j in range(i + 1):
                    line[j] += scaled * row[j]
        for i in range(size):
            for j in range(i):
                curve[j][i] = curve[i][j]
        step = _solve(curve, slope)
        weights = [w + s for w, s in zip(weights, step, strict=True)]
        if max(map(abs, step)) < 1e-6:
            break
    return weights


def _solve(matrix: list[Row], right: Row) -> Row:
    size = len(right)
    lines = [[*row, value] for row, value in zip(matrix, right, strict=True)]
    for i in range(size):
        best = max(range(i, size), key=lambda k: abs(lines[k][i]))
        lines[i], lines[best] = lines[best], lines[i]
        for k in range(i + 1, size):
            factor = lines[k][i] / lines[i][i]
            for j in range(i, size + 1):
                lines[k][j] -= factor * lines[i][j]
    found = [0.0] * size
    for i in reversed(range(size)):
        rest = sum(lines[i][j] * found[j] for j in range(i + 1, size))
        found[i] = (lines[i][size] - rest) / lines[i][i]
    return found
