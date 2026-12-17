"""What advertising brings, how long students stay, who may leave, what comes next."""

from datetime import date, time, timedelta
from decimal import Decimal
from io import BytesIO
from uuid import UUID

import pytest
from openpyxl import load_workbook
from pypdf import PdfReader
from sqlmodel import select

from apps import clock
from apps.db.session import AsyncSessionLocal, Scope, enter_centre
from apps.enrollment.models import Enrollment
from apps.finance.models import CashEntry
from apps.marketing.models import Campaign, Lead
from apps.student.models import Student
from apps.study.models import Homework, HomeworkMark
from apps.types import EnrollmentStatus, RoleCode
from tests.conftest import TODAY
from tests.test_money import Office

LEFT, MOVED = EnrollmentStatus.LEFT, EnrollmentStatus.TRANSFERRED


class Analyst(Office):
    async def look(self, path: str, **kwargs) -> dict:
        return await self.call("GET", f"/analytics/{path}", **kwargs)

    async def write(self, *rows) -> None:
        async with AsyncSessionLocal() as session:
            await enter_centre(session, Scope(UUID(self.world.centre_id)))
            session.add_all(rows)
            await session.commit()

    async def stay(self, joined: date, left: date | None = None, status=LEFT) -> UUID:
        student = Student(
            first_name="Yangi",
            last_name=f"{joined}",
            branch_id=UUID(self.world.ids["branch_id"]),
        )
        await self.write(student)
        await self.write(
            Enrollment(
                student_id=student.id,
                group_id=UUID(self.world.ids["group_id"]),
                joined_on=joined,
                left_on=left,
                status=status if left else EnrollmentStatus.ACTIVE,
            )
        )
        return student.id


@pytest.fixture
async def office(ceo, own) -> Analyst:
    return Analyst(ceo, own)


# --- how long students stay -----------------------------------------------


async def test_who_came_and_who_left(office):
    await office.stay(date(2026, 10, 5))
    await office.stay(date(2026, 10, 20), date(2026, 11, 10))
    await office.stay(date(2026, 11, 2), date(2026, 11, 20))  # within one month
    moved = await office.stay(date(2026, 9, 10), date(2026, 11, 30), MOVED)
    await office.write(
        Enrollment(
            student_id=moved,
            group_id=UUID(office.world.ids["group_id"]),
            joined_on=date(2026, 12, 1),
        )
    )
    page = await office.look("students")
    months = [
        (row["month"][:7], row["studying"], row["came"], row["left"])
        for row in page["months"]
    ]
    assert months == [
        ("2026-09", 2, 2, 0),
        ("2026-10", 4, 2, 0),
        ("2026-11", 3, 1, 2),
        ("2026-12", 3, 0, 0),
    ]
    cohorts = [
        (row["month"][:7], row["students"], row["stayed"]) for row in page["cohorts"]
    ]
    assert cohorts == [
        ("2026-09", 2, [2, 2, 2, 2]),
        ("2026-10", 2, [2, 1, 1]),
        ("2026-11", 1, [0, 0]),
    ]
    # Nobody has been charged yet, so there is nothing to say about money.
    assert set(page["value"].values()) == {None}

    await office.teach([date(2026, 11, 4)])
    value = (await office.look("students"))["value"]
    # One of thirteen lessons of a month for 600 000; two of five have left.
    assert Decimal(value["per_month"]) == 46_154
    assert Decimal(value["left_percent"]) == 40
    assert Decimal(value["stays_months"]) == Decimal("2.5")
    assert Decimal(value["lifetime"]) == 115_385


async def test_a_branch_of_its_own(office, own, foreign):
    page = await office.look(f"students?branch_id={own.other_branch}")
    assert page["cohorts"] == []
    assert [row["studying"] for row in page["months"]] == [0]
    path = f"students?branch_id={foreign.ids['branch_id']}"
    await office.look(path, expected=404)


# --- advertising ----------------------------------------------------------


async def test_what_advertising_has_brought(office, own):
    branch_id = UUID(own.ids["branch_id"])
    campaign = Campaign(
        name="Yozgi",
        code="yozgi",
        source="instagram",
        branch_id=branch_id,
        budget=Decimal(200_000),
        starts_on=date(2026, 12, 1),
    )
    await office.write(campaign)
    stage_id = UUID(own.stages[0])

    def lead(number: int, **values) -> Lead:
        return Lead(
            phone_number=f"+99890222000{number}",
            source="instagram",
            branch_id=branch_id,
            stage_id=stage_id,
            campaign_id=campaign.id,
            **values,
        )

    friend = UUID(own.free_student)
    await office.write(lead(1), lead(2), lead(3), lead(4, student_id=friend))
    # The same person has written twice: one student, and their money once.
    await office.write(lead(5, student_id=friend))
    await office.write(
        CashEntry(
            branch_id=branch_id,
            amount=Decimal(-300_000),
            method="cash",
            category="marketing",
            occurred_at=clock.at(date(2026, 12, 5)),
        )
    )
    await office.pay(400_000, student=own.free_student)  # and 100 000 before
    refund = {"student_id": own.free_student, "amount": "50000", "method": "cash"}
    await office.call("POST", "/payments/refund", {**refund, "comment": "Ortiqcha"})
    await office.stay(date(2026, 12, 3))

    page = await office.look("marketing")
    row = next(row for row in page["campaigns"] if row["name"] == "Yozgi")
    assert (row["leads"], row["trials"], row["students"]) == (5, 0, 1)
    money = [Decimal(row[key]) for key in ("received", "per_lead", "per_student")]
    assert money == [450_000, 40_000, 200_000]
    assert row["roi_percent"] == 125
    (source,) = [row for row in page["sources"] if row["source"] == "instagram"]
    assert (source["leads"], source["students"]) == (5, 1)
    total = page["total"]
    assert (Decimal(total["spent"]), total["newcomers"]) == (300_000, 1)
    assert Decimal(total["per_student"]) == 300_000

    before = await office.look("marketing?day_from=2026-10-01&day_to=2026-10-31")
    assert before["sources"] == []
    assert Decimal(before["total"]["spent"]) == 0
    assert before["total"]["per_student"] is None
    assert "Yozgi" not in [row["name"] for row in before["campaigns"]]
    wrong = "marketing?day_from=2026-12-02&day_to=2026-12-01"
    await office.look(wrong, expected=400)


# --- forecast -------------------------------------------------------------


async def test_what_the_next_month_will_bring(office, travel):
    page = await office.look("forecast")
    assert page["students"] == 1
    assert page["this_month"]["month"] == "2026-12-01"
    # Six of thirteen lessons are still to come.
    assert Decimal(page["this_month"]["earned"]) == 0
    assert Decimal(page["this_month"]["expected"]) == 276_923
    following = page["next_month"]
    assert Decimal(following["if_nothing_changes"]) == 600_000
    assert Decimal(following["expected"]) == 600_000
    # Nothing is known about how this centre usually goes.
    assert following["to_receive"] is None
    assert page["usual"] == {
        "months": 0,
        "came": None,
        "left": None,
        "paid_percent": None,
    }

    await office.teach([date(2026, 11, 4)])
    travel(date(2026, 11, 10))
    await office.pay(23_077)
    travel(TODAY)
    await office.stay(date(2026, 11, 5), date(2026, 11, 25))
    page = await office.look("forecast")
    assert page["usual"]["paid_percent"] == 50
    assert (page["usual"]["came"], page["usual"]["left"]) == ("1.0", "1.0")
    assert Decimal(page["next_month"]["to_receive"]) == 300_000
    assert [Decimal(row["earned"]) for row in page["history"]] == [46_154]


async def test_the_first_month_is_not_a_usual_one(office, travel):
    """Everybody came in September, because the centre began to use Tizm then."""
    travel(date(2026, 10, 14))
    await office.teach([date(2026, 9, 2)])
    page = await office.look("forecast")
    assert page["usual"]["months"] == 1
    assert (page["usual"]["came"], page["usual"]["left"]) == (None, None)
    assert page["next_month"]["students"] == 1


async def test_prices_of_all_kinds(office):
    weekdays = ("tuesday",)
    january = Decimal(600_000)  # the group of the fixture
    await office.new_group(weekdays, price_type="lesson", price="50000")
    page = await office.look("forecast")
    january += 4 * 50_000  # 5, 12, 19 and 26 January
    assert Decimal(page["next_month"]["if_nothing_changes"]) == january
    assert page["students"] == 2


# --- who may leave --------------------------------------------------------

LESSONS = [date(2026, 12, day) for day in (2, 4, 7, 9, 11, 14)]


async def test_who_may_leave_and_why(office, own, log_in):
    page = await office.look("risks")
    assert (page["studying"], page["students"]) == (1, [])

    await office.teach(LESSONS[:3])
    await office.teach(LESSONS[3:], "absent")
    page = await office.look("risks")
    (row,) = page["students"]
    assert row["student"]["name"] == "Ali Valiyev"
    assert row["groups"] == ["Group A"]
    reasons = {reason["reason"]: Decimal(reason["value"]) for reason in row["reasons"]}
    # The debt is younger than a month, so it says nothing yet.
    assert reasons == {"missed_row": 3, "low_attendance": 50}
    assert (row["points"], row["is_high"]) == (65, True)
    assert (page["high"], page["medium"], page["quiet"]) == (1, 0, 0)

    teacher = await log_in(own, RoleCode.TEACHER)
    path = f"/analytics/risks/{office.student}/contacts"
    body = {"note": "Kasal ekan, dushanba keladi", "quiet_days": 5}
    assert (await teacher.post(path, json=body)).status_code == 204
    assert (await teacher.get("/analytics/risks")).json()["students"] == []
    page = await office.look("risks?with_quiet=true")
    (row,) = page["students"]
    assert row["is_quiet"] and page["quiet"] == 1
    assert row["contact"]["note"] == body["note"]
    assert row["contact"]["created_by"]["name"] == "Teacher Own"
    notes = [row["note"] for row in await office.call("GET", path)]
    assert notes == [body["note"], "Kasal bo'lgan"]


async def test_a_debt_is_for_those_who_see_money(office, own, log_in, travel):
    travel(date(2026, 11, 4))
    await office.teach([date(2026, 11, 2), date(2026, 11, 4)])
    travel(TODAY)
    (row,) = (await office.look("risks"))["students"]
    (reason,) = row["reasons"]
    assert (reason["reason"], Decimal(reason["value"])) == ("debt", 92_308)
    assert not row["is_high"]

    teacher = await log_in(own, RoleCode.TEACHER)
    assert (await teacher.get("/analytics/risks")).json()["medium"] == 0
    await office.pay(10_000)  # they are paying, though not everything
    assert (await office.look("risks"))["students"] == []


async def test_grades_homework_and_long_breaks(office, own, travel):
    student_id = UUID(office.student)
    for day in LESSONS[1:5]:  # the first one has homework already
        lesson = await office.lesson(day)
        marks = [{"student_id": office.student, "status": "present", "grade": 2}]
        await office.call("PUT", f"/lessons/{lesson}/attendance", {"marks": marks})
        homework = Homework(lesson_id=UUID(lesson), text="1-mashq")
        await office.write(homework)
        await office.write(
            HomeworkMark(
                homework_id=homework.id, student_id=student_id, status="missed"
            )
        )
    page = await office.look("risks")
    assert page["students"] == []  # 20 points: not yet worth a call

    async with AsyncSessionLocal() as session:
        await enter_centre(session, Scope(UUID(own.centre_id)))
        query = select(Enrollment.id).where(Enrollment.student_id == student_id)
        enrollment_id = await session.scalar(query)
    await office.call(
        "POST", f"/enrollments/{enrollment_id}/freeze", {"starts_on": str(TODAY)}
    )
    travel(TODAY + timedelta(days=40))
    (row,) = (await office.look("risks"))["students"]
    reasons = {reason["reason"]: Decimal(reason["value"]) for reason in row["reasons"]}
    assert set(reasons) == {"frozen_long", "debt"}
    assert reasons["frozen_long"] == 40


# --- files ----------------------------------------------------------------


async def rows_of(client, query: str) -> list[tuple]:
    response = await client.get(f"/reports/list?{query}")
    assert response.status_code == 200, response.text
    assert "attachment" in response.headers["content-disposition"]
    book = load_workbook(BytesIO(response.content))
    return list(book.worksheets[0].iter_rows(values_only=True))


async def test_lists_as_excel(office, ceo, own, travel):
    travel(TODAY, time(0, 30))  # in UTC it is still yesterday
    await office.pay(70_000, student=own.free_student)
    await office.teach([date(2026, 12, 9)])
    await office.teach([date(2026, 12, 11)], "absent")
    titles, *payments, total = await rows_of(ceo, "kind=payments")
    assert titles[:2] == ("Sana", "O'quvchi")
    assert payments[0][1:6] == ("Aliyev Vali", "Main", "To'lov", "Naqd", 70_000)
    assert payments[0][0].date() == TODAY
    assert (total[0], total[5]) == ("Jami", 170_000)

    attendance = await rows_of(ceo, "kind=attendance")
    assert attendance[1] == ("Group A", "Valiyev Ali", 2, 1, 0, 1, 0, 0.5)
    students = await rows_of(ceo, "kind=students&language=ru")
    assert students[0][1] == "Ученик"
    ali = next(row for row in students if row[1] == "Valiyev Ali")
    assert ali[2:6] == ("+998901112233", "Valijon +998907778899", "Main", "Group A")
    debtors = await rows_of(ceo, "kind=debtors")
    assert (debtors[1][0], debtors[1][5]) == ("Valiyev Ali", 92_308)
    cash = await rows_of(ceo, "kind=cash")
    assert (cash[-1][4], cash[-1][5]) == (170_000, 5_000)
    groups = await rows_of(ceo, "kind=groups")
    assert groups[1][0] == "Group A"

    nothing = await rows_of(ceo, "kind=payments&day_from=2026-10-01&day_to=2026-10-02")
    assert len(nothing) == 1  # only the titles


async def test_a_name_is_not_a_formula(office, ceo, own):
    lead = {
        "name": '=HYPERLINK("http://evil.example","Ali")',
        "phone_number": "+998901234567",
        "branch_id": own.ids["branch_id"],
        "source": "telegram",
    }
    await office.call("POST", "/leads", lead)
    response = await ceo.get("/reports/list?kind=leads")
    sheet = load_workbook(BytesIO(response.content)).worksheets[0]
    cells = {cell.value: cell for row in sheet.iter_rows() for cell in row}
    assert cells[lead["name"]].data_type == "s"


async def test_everybody_takes_only_their_own_lists(own, log_in):
    teacher = await log_in(own, RoleCode.TEACHER)
    for kind in ("students", "payments", "debtors", "cash", "groups", "leads"):
        answer = await teacher.get(f"/reports/list?kind={kind}")
        assert answer.status_code == 403, kind
    assert (await teacher.get("/reports/list?kind=attendance")).status_code == 200
    assert (await teacher.get("/reports/month")).status_code == 403
    accountant = await log_in(own, RoleCode.FINANCE)
    assert (await accountant.get("/reports/list?kind=cash")).status_code == 200


async def test_the_month_on_paper(office, ceo, own):
    await office.teach([date(2026, 12, 9)])
    await office.pay(50_000)
    for query, words in (
        ("", ("Oylik hisobot: dekabr 2026", "Group A", "Davomat", "Reklama")),
        (f"?branch_id={own.other_branch}&language=ru", ("Second", "Отчёт за месяц")),
    ):
        answer = await ceo.get(f"/reports/month{query}")
        assert answer.status_code == 200, answer.text
        assert answer.headers["content-type"] == "application/pdf"
        pages = PdfReader(BytesIO(answer.content)).pages
        text = "\n".join(page.extract_text() for page in pages)
        for word in words:
            assert word in text


async def test_a_loss_has_a_minus(office, ceo):
    """The rent has been paid, and there were no lessons."""
    answer = await ceo.get("/reports/month")
    text = PdfReader(BytesIO(answer.content)).pages[0].extract_text()
    line = next(line for line in text.splitlines() if line.startswith("FOYDA"))
    assert "–" in line.split()[1]
