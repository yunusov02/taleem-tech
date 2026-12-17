"""What the demo centre is compared with. There are no other centres here, so the numbers
of the usual ones are made up."""

from apps.analytics.compare import last_months
from apps.analytics.models import Benchmark
from apps.crud import save
from apps.db.session import AsyncSessionLocal
from apps.types import ComparedBy

USUAL = {
    ComparedBy.ATTENDANCE: (78, 84, 90),
    ComparedBy.COLLECTED: (81, 88, 94),
    ComparedBy.LEFT: (4, 7, 11),
    ComparedBy.FILLED: (62, 73, 85),
    ComparedBy.LEADS: (18, 27, 38),
    ComparedBy.PER_STUDENT: (290_000, 360_000, 450_000),
}


async def make_up_the_others() -> None:
    figures = {
        name.value: dict(zip(("low", "middle", "high"), usual, strict=True))
        for name, usual in USUAL.items()
    }
    async with AsyncSessionLocal() as session:
        row = Benchmark(month=last_months()[-1], centres=14, figures=figures)
        await save(session, row)
