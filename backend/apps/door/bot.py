"""What the bot answers to somebody who has scanned the screen at the entrance."""

from sqlmodel.ext.asyncio.session import AsyncSession

from apps import clock
from apps.db.session import AsyncSessionLocal, Scope, enter_centre
from apps.door import service
from apps.door.code import OldCode, read_code

TEXTS = {
    "uz": {
        "old": "Bu kod eskirgan. Ekrandagi yangi kodni skanerlang.",
        "closed": "Bu ekran o'chirilgan. Administratorga murojaat qiling.",
        "nobody": (
            "Raqamingiz «{centre}» markazida topilmadi. Administratorga "
            "murojaat qiling."
        ),
        "came": "{name} keldi: {group}, {time}.",
        "free": "{name}: yaqin bir soatda dars yo'q.",
        "in": "Ishga kelgan vaqtingiz: {time}.",
        "out": "Ketgan vaqtingiz: {time}.",
    },
    "ru": {
        "old": "Этот код устарел. Отсканируйте новый код на экране.",
        "closed": "Этот экран выключен. Обратитесь к администратору.",
        "nobody": (
            "Вашего номера нет в центре «{centre}». Обратитесь к администратору."
        ),
        "came": "{name} здесь: {group}, {time}.",
        "free": "{name}: в ближайший час занятий нет.",
        "in": "Вы пришли на работу в {time}.",
        "out": "Вы ушли в {time}.",
    },
}


async def scan(
    session: AsyncSession, code: str, phone_number: str, language: str
) -> str:
    """`session` is not bound to a centre."""
    texts = TEXTS[language]
    try:
        branch_id = read_code(code)
    except OldCode:
        return texts["old"]
    found = branch_id and await service.find_branch(session, branch_id=branch_id)
    if not found:
        return texts["closed"]
    centre = found[1]

    lines = []
    async with AsyncSessionLocal() as own:
        await enter_centre(own, Scope(centre.id))
        row = await service.clock_in(own, phone_number)
        if row is not None:
            at = row.check_out or row.check_in
            lines.append(
                texts["out" if row.check_out else "in"].format(
                    time=f"{at.astimezone(clock.TIMEZONE):%H:%M}"
                )
            )
        students = await service.students_of(own, phone_number)
        for came in await service.let_in(own, students) if students else []:
            lesson = came.lesson
            values = {"name": came.student.first_name}
            if lesson is not None:
                starts_at = lesson.starts_at.astimezone(clock.TIMEZONE)
                values |= {"group": lesson.group.name, "time": f"{starts_at:%H:%M}"}
            lines.append(texts["came" if lesson else "free"].format(**values))
        await own.commit()
    return "\n".join(lines) or texts["nobody"].format(centre=centre.name)
