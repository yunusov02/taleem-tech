"""The screen at the entrance: who has come to a lesson, and who to work."""

from datetime import date, time
from uuid import UUID

import pytest
from sqlmodel import select

from apps.door.code import OldCode, new_code, read_code
from apps.messaging.models import Message
from apps.settings import settings
from apps.types import MessageKind, RoleCode
from apps.worker import send_all
from tests.conftest import TODAY
from tests.test_documents import words_of
from tests.test_messages import world  # noqa: F401
from tests.test_money import Office
from tests.test_telegram import bot, contact, message, tell  # noqa: F401

MOTHER = "+998907778899"
STRANGER = "+998935554433"


class Entrance(Office):
    key: str
    lesson_id: str

    @property
    def branch(self) -> str:
        return self.world.ids["branch_id"]

    async def open(self) -> str:
        opened = await self.call("POST", f"/branches/{self.branch}/door")
        self.key = opened["link"].rpartition("/")[2]
        return self.key

    async def row(self) -> dict:
        lesson = await self.call("GET", f"/lessons/{self.lesson_id}")
        return next(r for r in lesson["roster"] if r["student"]["id"] == self.student)


@pytest.fixture
async def office(ceo, own, travel, monkeypatch) -> Entrance:
    monkeypatch.setattr(settings, "TELEGRAM_BOT_NAME", "tizm_bot")
    office = Entrance(ceo, own)
    await office.open()
    office.lesson_id = await office.lesson(TODAY, hour=15, room_id=None)
    travel(TODAY, time(14, 50))
    return office


@pytest.fixture
def screen(anonymous, office):
    async def screen() -> str:
        """What is shown now."""
        shown = (await anonymous.get(f"/doors/{office.key}")).json()
        return shown["code"].rpartition("start=")[2]

    return screen


@pytest.fixture
def scan(tell, screen):  # noqa: F811
    async def scan(code=None, telegram_id=77) -> str:
        text = f"/start {code or await screen()}"
        return (await tell(message=message(telegram_id, text=text)))["text"]

    return scan


# --- the code -------------------------------------------------------------


async def test_code_is_short_and_soon_old(own, travel):
    branch = UUID(own.ids["branch_id"])
    travel(TODAY, time(9))
    code = new_code(branch)
    assert len(code) <= 64 and code.replace("-", "").replace("_", "").isalnum()
    assert read_code(code) == branch
    travel(TODAY, time(9, 2))
    assert read_code(code) == branch and new_code(branch) != code
    travel(TODAY, time(9, 10))
    with pytest.raises(OldCode):
        read_code(code)


async def test_code_cannot_be_made_up(own):
    code = new_code(UUID(own.ids["branch_id"]))
    other = new_code(UUID(own.other_branch))
    forged = code[:24] + other[24:]
    for wrong in (forged, code[:-1], code + "A", "d-", "d-" + "я" * 46, "x" + code):
        assert read_code(wrong) is None


# --- students -------------------------------------------------------------


async def test_mother_scans_the_screen(office, scan, tell):  # noqa: F811
    await tell(message=contact(MOTHER))
    assert "Ali keldi" in await scan()
    row = await office.row()
    assert row["status"] is None  # the teacher decides
    assert row["suggested"] == "present" and row["arrived_at"].startswith("2026-12-16")
    # Nothing has been charged for it.
    assert all(r["kind"] != "charge" for r in (await office.ledger())["items"])


async def test_late(office, scan, tell, travel):  # noqa: F811
    await tell(message=contact(MOTHER))
    travel(TODAY, time(15, 20))
    await scan()
    assert (await office.row())["suggested"] == "late"


async def test_first_scan_counts(office, scan, tell, travel):  # noqa: F811
    await tell(message=contact(MOTHER))
    await scan()
    came = (await office.row())["arrived_at"]
    travel(TODAY, time(15, 30))
    await scan()
    assert (await office.row())["arrived_at"] == came


async def test_no_lesson_now(office, scan, tell, travel):  # noqa: F811
    await tell(message=contact(MOTHER))
    travel(TODAY, time(20))
    assert "dars yo'q" in await scan()
    assert (await office.row())["arrived_at"] is None


async def test_stranger_is_asked_for_the_number(office, scan, tell):  # noqa: F811
    assert "telefon raqamingizni yuboring" in await scan()
    await tell(message=contact(STRANGER))
    assert "topilmadi" in await scan()


async def test_old_code_and_closed_screen(
    office, scan, screen, tell, travel  # noqa: F811
):
    await tell(message=contact(MOTHER))
    code = await screen()
    travel(TODAY, time(14, 58))
    assert "eskirgan" in await scan(code)
    code = await screen()
    await office.call("DELETE", f"/branches/{office.branch}/door")
    assert "o'chirilgan" in await scan(code)
    assert (await office.row())["arrived_at"] is None


async def test_parent_hears_that_the_child_has_come(
    office, scan, tell, session, world  # noqa: F811
):
    await tell(message=contact(MOTHER))
    await scan()
    await send_all()
    await send_all()
    statement = select(Message).where(Message.kind == MessageKind.ARRIVED)
    (sent,) = (await session.exec(statement)).all()
    assert sent.phone_number == MOTHER and "darsga keldi" in sent.text
    assert "14:50" in sent.text


# --- cards ----------------------------------------------------------------


async def test_card(office, anonymous):
    student = await office.call("GET", f"/students/{office.student}")
    path = f"/doors/{office.key}/arrivals"
    came = (await anonymous.post(path, json={"code": student["code"].lower()})).json()
    assert came["name"] == "Ali" and came["group"]
    assert (await office.row())["suggested"] == "present"
    assert "last_name" not in came


async def test_codes_cannot_be_guessed(office, anonymous):
    path = f"/doors/{office.key}/arrivals"
    answers = [
        (await anonymous.post(path, json={"code": f"AAA{n:06}"})).status_code
        for n in range(42)
    ]
    assert answers[0] == 404 and answers[-1] == 429


async def test_other_centre_is_not_let_in(office, anonymous, foreign, log_in):
    other = await log_in(foreign)
    student = (await other.get(f"/students/{foreign.ids['student_id']}")).json()
    path = f"/doors/{office.key}/arrivals"
    answer = await anonymous.post(path, json={"code": student["code"]})
    assert answer.status_code == 404


async def test_new_link_closes_the_old_one(office, anonymous, own, log_in):
    old = office.key
    assert (await anonymous.get(f"/doors/{old}")).status_code == 200
    await office.open()
    assert (await anonymous.get(f"/doors/{old}")).status_code == 404
    assert (await anonymous.get(f"/doors/{office.key}")).status_code == 200
    teacher = await log_in(own, RoleCode.TEACHER)
    path = f"/branches/{office.branch}/door"
    assert (await teacher.get(path)).status_code == 403


async def test_cards_are_printed(office, ceo):
    student = await office.call("GET", f"/students/{office.student}")
    for path in (
        f"/groups/{office.group}/cards",
        f"/students/{office.student}/card",
    ):
        words = await words_of(ceo, path)
        assert student["code"] in words and student["first_name"] in words


# --- staff ----------------------------------------------------------------


async def staff_day(office, day: date = TODAY) -> list[tuple]:
    path = f"/staff-attendance?day_from={day}&day_to={day}"
    rows = (await office.call("GET", path))["items"]
    return [
        (row["status"], *(str(row[x])[11:16] for x in ("check_in", "check_out")))
        for row in rows
        if row["check_in"]
    ]


async def test_teacher_comes_and_goes(
    office, scan, tell, travel, own, ceo  # noqa: F811
):
    members = (await ceo.get("/staff?limit=100")).json()["items"]
    teacher = next(m for m in members if m["id"] == own.ids["staff_id"])
    await tell(message=contact(teacher["phone_number"]))
    before = len(await staff_day(office))
    assert "kelgan vaqtingiz: 14:50" in await scan()
    travel(TODAY, time(14, 55))
    assert "kelgan vaqtingiz: 14:50" in await scan()  # once more by mistake
    travel(TODAY, time(18, 5))
    assert "Ketgan vaqtingiz: 18:05" in await scan()
    assert len(await staff_day(office)) == max(before, 1)


async def test_codes_on_cards_are_ordinary_qr_codes(monkeypatch):
    """A micro code has one large square instead of three. Few cameras know it."""
    import segno

    from apps.documents.paper import Paper

    made = []
    make = segno.make_qr
    monkeypatch.setattr(
        segno, "make_qr", lambda *a, **k: made.append(make(*a, **k)) or made[-1]
    )
    Paper().qr("ABC123456", x=10, y=10, size=30)
    assert len(made) == 1 and not made[0].is_micro


async def test_staff_is_late_by_the_working_hours(
    office, scan, tell, travel, own, ceo  # noqa: F811
):
    members = (await ceo.get("/staff?limit=100")).json()["items"]
    member = next(m for m in members if m["id"] != own.ids["staff_id"])
    hours = [{"weekday": "wednesday", "start_time": "14:00", "end_time": "18:00"}]
    path = f"/staff/{member['id']}/work-hours"
    await office.call("PUT", path, {"days": hours})
    await tell(message=contact(member["phone_number"]))
    await scan()
    path = f"/staff-attendance?staff_id={member['id']}&day_from={TODAY}"
    (row,) = (await office.call("GET", path))["items"]
    assert row["status"] == "late"
