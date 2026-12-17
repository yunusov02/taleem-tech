"""Excel files: what people write in cells, all rows or none, nothing twice."""

import uuid
from datetime import date, datetime, time
from decimal import Decimal
from io import BytesIO

import pytest
from openpyxl import Workbook, load_workbook
from sqlmodel import func, select

from apps import clock
from apps.auth.models import Membership
from apps.enrollment.models import Enrollment
from apps.finance.models import CashEntry
from apps.group.models import Group
from apps.imports import cells
from apps.imports.cells import CellError, Choices
from apps.lessons.models import Lesson
from apps.marketing.models import Lead
from apps.payments.models import LedgerEntry, Payment
from apps.student.models import Guardian, Student
from apps.types import RoleCode
from apps.types import Weekday as W
from apps.users.models import User
from tests.test_queries import counted


def excel(*rows) -> bytes:
    book = Workbook()
    for row in rows:
        book.active.append(row)
    content = BytesIO()
    book.save(content)
    return content.getvalue()


async def send(client, kind, *rows, load=True, expected=200, content=None) -> dict:
    response = await client.post(
        "/imports",
        params={"kind": kind, "check_only": not load},
        files={"file": ("table.xlsx", content or excel(*rows))},
    )
    assert response.status_code == expected, response.text
    return response.json()


async def loaded(client, kind, *rows) -> dict:
    result = await send(client, kind, *rows)
    assert result["errors"] == []
    assert result["created"] == result["total"] == len(rows) - 1
    return result


def problems(result) -> list[tuple]:
    return [(e["row"], e["column"], e["code"]) for e in result["errors"]]


async def amount(session, model) -> int:
    return (await session.exec(select(func.count()).select_from(model))).one()


# --- cells ----------------------------------------------------------------


@pytest.mark.parametrize(
    "written, value",
    [
        (600_000, 600_000),
        (600_000.5, "600000.5"),
        ("600 000", 600_000),
        ("600\N{NO-BREAK SPACE}000 so'm", 600_000),
        ("600.000", 600_000),
        ("1,200,000 сум", 1_200_000),
        ("-300 000", -300_000),
        ("\N{MINUS SIGN}300000", -300_000),
        ("12,5", "12.5"),
    ],
)
def test_amounts(written, value):
    assert cells.number(written) == Decimal(value)


@pytest.mark.parametrize("written", ["600 ming", "bepul", "1.2.3", "--5", True])
def test_wrong_amounts(written):
    with pytest.raises(CellError, match="decimal_parsing"):
        cells.number(written)


@pytest.mark.parametrize(
    "written",
    ["05.09.2026", "5.9.2026", "2026-09-05", "05/09/2026", "05.09.26", 46270]
    + [datetime(2026, 9, 5), date(2026, 9, 5)],
)
def test_days(written):
    assert cells.day(written) == date(2026, 9, 5)


@pytest.mark.parametrize("written", ["31.02.2026", "sentabr", 2026, "2026", "9/2026"])
def test_wrong_days(written):
    with pytest.raises(CellError, match="date_parsing"):
        cells.day(written)


@pytest.mark.parametrize(
    "written",
    ["14:00", "14.00", "14-00", "14:00:00", "14", 14, 14 / 24, time(14)]
    + [datetime(1900, 1, 1, 14)],
)
def test_clock_times(written):
    assert cells.clock_time(written) == time(14)


@pytest.mark.parametrize("written", ["25:00", "14:75", "ikkida", 14.3])
def test_wrong_clock_times(written):
    with pytest.raises(CellError, match="time_parsing"):
        cells.clock_time(written)


@pytest.mark.parametrize(
    "written",
    ["Du, Cho, Ju", "du/chor/juma", "Dushanba Chorshanba Juma", "ДУ, ЧО, ЖУ"]
    + ["Пн-Ср-Пт", "Du va Cho va Ju", "toq kunlar", "Нечётные дни", "Ju, Du, Cho"],
)
def test_weekdays(written):
    assert cells.weekdays(written) == [W.MONDAY, W.WEDNESDAY, W.FRIDAY]


def test_even_days():
    assert cells.weekdays("juft") == cells.weekdays("чётные")
    assert cells.weekdays("juft") == [W.TUESDAY, W.THURSDAY, W.SATURDAY]


@pytest.mark.parametrize("written", ["Du-Sha", "har kuni", "Du, 3", "-"])
def test_unclear_weekdays(written):
    with pytest.raises(CellError, match="weekdays"):
        cells.weekdays(written)


def test_names_are_found_in_any_spelling():
    courses = Choices()
    courses.add(1, "Ingliz tili B1")
    courses.add(2, "Ingliz tili B1+")
    courses.add(3, "Oʻzbek tili", "+998901234567")
    assert courses.find("ingliz tili b1") == 1
    assert courses.find("Ingliz tili B1+") == 2
    assert courses.find("O'zbek  tili") == courses.find("ЎЗБЕК ТИЛИ") == 3
    assert courses.find(901234567) == courses.find("90 123-45-67") == 3
    with pytest.raises(CellError, match="not_in_list"):
        courses.find("Fizika")
    with pytest.raises(CellError, match="several_match"):
        courses.find("Инглиз тили Б1")  # with or without the plus?
    assert courses.find("Инглиз тили Б1", lambda number: number == 2) == 2


# --- the template ---------------------------------------------------------


@pytest.mark.parametrize("language", ["uz", "ru"])
@pytest.mark.parametrize(
    "kind", ["teachers", "groups", "students", "payments", "leads"]
)
async def test_template_is_understood(ceo, own, kind, language):
    """What we hand out must come back without a single unknown column."""
    query = {"kind": kind, "language": language}
    response = await ceo.get("/imports/template", params=query)
    assert response.status_code == 200
    book = load_workbook(BytesIO(response.content))
    titles = [cell.value for cell in book.worksheets[0][1]]
    assert book.worksheets[0].max_row == 1  # no example that could be loaded

    result = await send(ceo, kind, titles, ["?"] * len(titles), load=False)
    assert result["ignored_columns"] == []
    assert result["errors"]


async def test_template_offers_what_the_centre_has(ceo, own):
    # A name that Excel would take for a formula.
    await ceo.post("/rooms", json={"name": "=1+1", "branch_id": own.other_branch})
    response = await ceo.get("/imports/template", params={"kind": "groups"})
    book = load_workbook(BytesIO(response.content))
    values = {cell for row in book["lists"].iter_rows(values_only=True) for cell in row}
    assert {"Main", "Second", "English", "Room 1", "=1+1"} <= values
    cell = next(c for row in book["lists"] for c in row if c.value == "=1+1")
    assert cell.data_type == "s"


# --- a centre moves in ----------------------------------------------------

TEACHERS = ["Ism *", "Familiya *", "Telefon *", "Filiallar"]
GROUPS = ["Guruh nomi", "Filial", "Kurs", "O'qituvchi", "Kunlar", "Dars boshlanadi"]
GROUPS += ["Dars tugaydi", "Xona", "Narxi"]
DEBT = "Hisobi (qarz minus bilan)"
STUDENTS = ["Ism", "Familiya", "Telefon", "Ota-onasining telefoni", "Guruh", DEBT]
PAYMENTS = ["O'quvchi", "Summa", "To'lov turi", "Sana"]


async def test_whole_centre_from_excel(ceo, own, session):
    await loaded(
        ceo,
        "teachers",
        TEACHERS,
        ["Dilnoza", "Karimova", "90 555 01 01", None],
        ["Bobur", "Aliyev", 905550102, "Main; Second"],
    )
    await loaded(
        ceo,
        "groups",
        GROUPS,
        ["IELTS 1", "Main", "English", "Dilnoza Karimova", "Du Cho Ju"]
        + ["14:00", "15:30", "Room 1", 700_000],
        ["IELTS 2", "Main", "English", "905550102", "juft"]
        + [time(14), time(15, 30), "Room 1", None],
    )
    result = await loaded(
        ceo,
        "students",
        [*STUDENTS, "Filial"],
        ["Aziza", "Nurova", "90 777 01 01", "90 777 02 02", "IELTS 1", "-300 000"],
        ["Jasur", "Nurov", None, "90 777 02 02", "IELTS 1; IELTS 2", 200_000],
        ["Kamol", "Sodiqov", "90 777 03 03", None, None, None, "Second"],
    )
    assert result["sums"] == {"debt": "300000.00", "prepaid": "200000.00"}
    result = await loaded(
        ceo,
        "payments",
        PAYMENTS,
        ["Nurova Aziza", "300 000", "Naqd", "05.12.2026"],
        ["90 777 03 03", 700_000, "click", date(2026, 12, 1)],
    )
    assert result["sums"] == {"paid": "1000000.00"}

    balances = {
        student["first_name"]: student["balance"]
        for student in (await ceo.get("/students")).json()["items"]
    }
    assert balances["Aziza"] == "0.00"
    assert balances["Jasur"] == "200000.00"
    assert balances["Kamol"] == "700000.00"

    group = (await session.exec(select(Group).where(Group.name == "IELTS 1"))).one()
    assert group.price == 700_000
    second = (await session.exec(select(Group).where(Group.name == "IELTS 2"))).one()
    assert second.price == 600_000  # of the course
    statement = select(func.count()).where(Lesson.group_id == group.id)
    assert (await session.exec(statement)).one() > 10  # in the calendar at once
    siblings = select(Guardian).where(Guardian.phone_number == "+998907770202")
    assert len((await session.exec(siblings)).all()) == 1


async def test_check_changes_nothing(ceo, own, session):
    before = await amount(session, Student), await amount(session, LedgerEntry)
    row = ["Aziza", "Nurova", None, "90 777 02 02", "Group A", -5]
    result = await send(ceo, "students", STUDENTS, row, load=False)
    assert (result["total"], result["created"], result["errors"]) == (1, 0, [])
    await session.rollback()
    assert before == (
        await amount(session, Student),
        await amount(session, LedgerEntry),
    )


async def test_one_wrong_row_stops_the_file(ceo, own, session):
    before = await amount(session, Student)
    result = await send(
        ceo,
        "students",
        STUDENTS,
        ["Aziza", "Nurova", "90 777 01 01", None, None, None],
        [None] * 6,  # an empty row keeps the numbers of the rows
        ["B", None, "12345", "90 777 02 02", "Group Z", "ko'p"],
    )
    assert result["created"] == 0
    assert problems(result) == [
        (2, "Filial", "missing"),  # the centre has two, and no group tells which
        (4, "Ism", "string_too_short"),
        (4, "Familiya", "missing"),
        (4, "Telefon", "phone"),
        (4, "Filial", "missing"),
        (4, "Guruh", "not_in_list"),
        (4, DEBT, "decimal_parsing"),
    ]
    wrong = next(e for e in result["errors"] if e["column"] == "Guruh")
    assert wrong["value"] == "Group Z" and wrong["details"] == {"value": "Group Z"}
    assert await amount(session, Student) == before


async def test_same_file_is_not_loaded_twice(ceo, own):
    """Every kind recognises its own rows. The last value makes a new object."""
    files = {
        "teachers": (
            ["Ism", "Familiya", "Telefon"],
            ["Dilnoza", "Karimova", "90 555 01 01"],
            "90 555 01 02",
        ),
        "groups": (
            ["Filial", "Kurs", "Guruh nomi"],
            ["Main", "English", "IELTS"],
            "IELTS 2",
        ),
        "students": (
            ["Ism", "Familiya", "Filial", "Telefon"],
            ["Aziza", "Nurova", "Main", "90 777 01 01"],
            "90 777 01 02",
        ),
        "payments": (
            ["O'quvchi", "To'lov turi", "Sana", "Summa"],
            ["Ali Valiyev", "Naqd", "01.12.2026", 5000],
            7000,
        ),
        "leads": (
            ["Manba", "Filial", "Telefon"],
            ["Instagram", "Main", "90 777 01 01"],
            "90 777 01 02",
        ),
    }
    for kind, (titles, row, another) in files.items():
        await loaded(ceo, kind, titles, row)
        again = await send(ceo, kind, titles, row)
        code = "lead_exists" if kind == "leads" else "row_loaded"
        assert problems(again) == [(2, None, code)], kind

        new = [*row[:-1], another]
        repeated = await send(ceo, kind, titles, new, new)
        assert problems(repeated) == [(3, None, "row_repeated")], kind
        assert repeated["errors"][0]["details"] == {"row": 2}


async def test_namesakes_are_different_people(ceo, own):
    titles = ["Ism", "Familiya", "Filial", "Telefon", "Ota-onasining telefoni"]
    await loaded(
        ceo,
        "students",
        titles,
        ["Ali", "Valiyev", "Main", "90 777 01 01", None],
        ["Ali", "Valiyev", "Main", "90 777 01 02", None],
        ["Ali", "Valiyev", "Main", None, "90 777 01 03"],
    )
    result = await send(
        ceo,
        "payments",
        PAYMENTS,
        ["Ali Valiyev", 5000, "Naqd", "01.12.2026"],
        ["907770103", 5000, "Naqd", "01.12.2026"],  # the number of a parent
    )
    assert problems(result) == [(2, "O'quvchi", "several_match")]


# --- the rules of the centre apply to files too ---------------------------


async def test_rules_are_checked_row_by_row(ceo, own):
    titles = [
        "Guruh nomi",
        "Filial",
        "Kurs",
        "Kunlar",
        "Dars boshlanadi",
        "Dars tugaydi",
    ]
    titles += ["Xona", "Nechta joy bor"]
    result = await send(
        ceo,
        "groups",
        titles,
        ["G1", "Main", "English", "Se", "09:00", "10:00", "Room 1", 1],
        ["G2", "Main", "English", "Se", "09:30", "10:30", "Room 1", 1],
        ["G3", "Second", "English", "Pa", "09:30", "10:30", "Room 1", 1],
        ["G4", "Main", "English", "Pa", "10:30", "09:30", None, 1],
        ["G5", "Main", "English", "Pa", "10:30", None, None, 1.5],
        load=False,
    )
    assert problems(result) == [
        (3, None, "time_taken"),
        (4, None, "room_in_another_branch"),
        (5, "Dars tugaydi", "time_order"),
        (6, "Dars tugaydi", "missing"),
        (6, "Nechta joy bor", "int_parsing"),
    ]
    taken = next(e for e in result["errors"] if e["code"] == "time_taken")
    assert taken["details"]["group"] == "G1"  # a row of the same file


async def test_full_group(ceo, own, session):
    titles = ["Guruh nomi", "Filial", "Kurs", "Nechta joy bor"]
    await loaded(ceo, "groups", titles, ["Small", "Main", "English", 1])
    result = await send(
        ceo,
        "students",
        ["Ism", "Familiya", "Guruh"],
        ["Aziza", "Nurova", "Small"],
        ["Jasur", "Nurov", "Small"],
        ["Kamol", "Nurov", "Group A"],
    )
    assert problems(result) == [(3, None, "group_full")]


async def test_enrollment_terms(ceo, own, session):
    titles = ["Ism", "Familiya", "Guruh", "Guruhga qo'shilgan kuni", "Kelishilgan narx"]
    await loaded(
        ceo, "students", titles, ["Aziza", "Nurova", "Group A", "01.10.2026", 450_000]
    )
    statement = (
        select(Enrollment)
        .join(Student, Student.id == Enrollment.student_id)
        .where(Student.first_name == "Aziza")
    )
    enrollment = (await session.exec(statement)).one()
    assert enrollment.joined_on == date(2026, 10, 1)
    assert enrollment.price == 450_000
    # Lessons that were held before are not charged: the opening balance knows them.
    ledger = select(LedgerEntry).where(LedgerEntry.student_id == enrollment.student_id)
    assert (await session.exec(ledger)).all() == []

    await loaded(
        ceo,
        "groups",
        ["Guruh nomi", "Filial", "Kurs"],
        ["Group B", "Second", "English"],
    )
    wrong = await send(
        ceo,
        "students",
        titles,
        ["Jasur", "Nurov", "Group A; Group B", None, 450_000],
        ["Kamol", "Nurov", None, "01.10.2026", None],
    )
    assert problems(wrong) == [
        (2, "Kelishilgan narx", "price_for_one_group"),
        (3, "Filial", "missing"),
        (3, "Guruh", "missing"),
    ]


async def test_old_payment_is_in_the_books_of_its_day(ceo, own, session):
    """The admin has an open shift; money of the past is not in that cash box."""
    await ceo.post("/cash-shifts", json={"branch_id": own.ids["branch_id"]})
    row = ["Ali Valiyev", 5000, "Naqd", "20.11.2026"]
    await loaded(ceo, "payments", PAYMENTS, row)
    payment = (await session.exec(select(Payment).where(Payment.amount == 5000))).one()
    assert clock.local_date(payment.paid_at) == date(2026, 11, 20)
    assert payment.shift_id is None
    of_payment = LedgerEntry.payment_id == payment.id
    entry = (await session.exec(select(LedgerEntry).where(of_payment))).one()
    assert entry.occurred_on == date(2026, 11, 20)
    of_payment = CashEntry.payment_id == payment.id
    cash = (await session.exec(select(CashEntry).where(of_payment))).one()
    assert cash.occurred_at == payment.paid_at and cash.shift_id is None

    tomorrow = ["Ali Valiyev", 5000, "Naqd", "17.12.2026"]
    result = await send(ceo, "payments", PAYMENTS, tomorrow)
    assert problems(result) == [(2, "Sana", "in_the_future")]


async def test_teacher_of_another_centre(ceo, own, foreign, session):
    """One account, two jobs. The name in the file does not change the account."""
    phone = "+998902000003"
    user = (await session.exec(select(User).where(User.phone_number == phone))).one()
    name = str(user)
    await loaded(ceo, "teachers", TEACHERS, ["Other", "Name", phone, None])
    await session.refresh(user)
    assert str(user) == name
    jobs = select(Membership).where(Membership.user_id == user.id)
    centres = {str(m.centre_id) for m in (await session.exec(jobs)).all()}
    assert centres == {own.centre_id, foreign.centre_id}


async def test_a_broken_database_rule_is_an_error_of_its_row(ceo, own, session):
    """The rows after it are still checked, and the row before it is not lost."""
    closed = User(first_name="Old", last_name="Account", phone_number="+998905550102")
    closed.deleted_at = clock.now()
    session.add(closed)
    await session.commit()
    rows = [["Dilnoza", "Karimova", f"90 555 01 0{i}", None] for i in range(1, 4)]
    result = await send(ceo, "teachers", TEACHERS, *rows, rows[0])
    assert problems(result) == [(3, None, "already_exists"), (5, None, "row_repeated")]


async def test_imported_teacher_needs_a_password(ceo, own, anonymous):
    await loaded(
        ceo, "teachers", TEACHERS, ["Dilnoza", "Karimova", "90 555 01 01", None]
    )
    form = {"username": "+998905550101", "password": ""}
    assert (await anonymous.post("/auth/token", data=form)).status_code in (401, 422)
    form["password"] = "new-password"
    assert (await anonymous.post("/auth/token", data=form)).status_code == 401

    people = (await ceo.get("/staff", params={"q": "Karimova"})).json()["items"]
    path = f"/staff/{people[0]['id']}/password"
    response = await ceo.put(path, json={"password": "new-password"})
    assert response.is_success, response.text
    assert (await anonymous.post("/auth/token", data=form)).status_code == 200


# --- the centre's own fields ----------------------------------------------


async def test_custom_fields_are_columns(ceo, own, session):
    for body in (
        {"key": "grade", "label": "Sinf", "type": "number", "is_required": True},
        {"key": "bus", "label": "Avtobus", "type": "boolean"},
        {"key": "contract", "label": "Shartnoma kuni", "type": "date"},
        {"key": "goal", "label": "Maqsad", "type": "select", "options": ["IELTS"]},
    ):
        response = await ceo.post("/custom-fields", json={"entity": "student", **body})
        assert response.status_code == 201, response.text

    titles = ["Ism", "Familiya", "Filial", "Maktab", "Sinf", "Avtobus"]
    titles += ["Shartnoma kuni", "Maqsad"]
    wrong = await send(
        ceo,
        "students",
        titles,
        ["Aziza", "Nurova", "Main", None, None, "balki", "kecha", "SAT"],
    )
    assert problems(wrong) == [
        (2, "Sinf", "missing"),
        (2, "Avtobus", "not_in_list"),
        (2, "Shartnoma kuni", "date_parsing"),
        (2, "Maqsad", "not_in_list"),
    ]
    await loaded(
        ceo,
        "students",
        titles,
        ["Aziza", "Nurova", "Main", 12, 7, "Ha", "01.09.2026", "ielts"],
    )
    student = select(Student).where(Student.first_name == "Aziza")
    assert (await session.exec(student)).one().custom_values == {
        "school": "12",
        "grade": 7.0,
        "bus": True,
        "contract": "2026-09-01",
        "goal": "IELTS",
    }


# --- who may do it --------------------------------------------------------


async def test_each_kind_has_its_permission(own, log_in):
    admin = await log_in(own, RoleCode.ADMIN)
    marketing = await log_in(own, RoleCode.MARKETING)
    teacher = await log_in(own, RoleCode.TEACHER)
    row = ["Ali Valiyev", 5000, "Naqd", "01.12.2026"]
    error = await send(admin, "payments", PAYMENTS, row, expected=403)
    assert error["code"] == "forbidden"
    await send(admin, "teachers", TEACHERS, ["A"] * 4, expected=403)
    await send(marketing, "students", STUDENTS, ["A"] * 6, expected=403)
    await send(teacher, "leads", ["Telefon"], ["1"], expected=403)
    query = {"kind": "payments"}
    assert (await admin.get("/imports/template", params=query)).status_code == 403


async def test_admin_cannot_give_money_through_a_file(own, log_in):
    """Balances and agreed prices need the same permission as by hand."""
    admin = await log_in(own, RoleCode.ADMIN)
    titles = [*STUDENTS, "Kelishilgan narx"]
    row = ["Aziza", "Nurova", None, None, "Group A", 200_000, 1]
    result = await send(admin, "students", titles, row)
    assert problems(result) == [
        (2, "Kelishilgan narx", "forbidden"),
        (2, DEBT, "forbidden"),
    ]
    template = await admin.get("/imports/template", params={"kind": "students"})
    sheet = load_workbook(BytesIO(template.content)).worksheets[0]
    shown = [cell.value for cell in sheet[1]]
    assert "Guruh" in shown and "Hisobi (qarz minus bilan)" not in shown


async def test_branch_borders(ceo, own, log_in):
    """Somebody from the second branch sees neither Main nor its groups."""
    admin_id = own.staff[RoleCode.ADMIN]
    await ceo.patch(f"/staff/{admin_id}", json={"branch_ids": [own.other_branch]})
    admin = await log_in(own, RoleCode.ADMIN)
    titles = ["Ism", "Familiya", "Filial", "Guruh"]
    result = await send(
        admin, "students", titles, ["Aziza", "Nurova", "Main", "Group A"]
    )
    assert problems(result) == [
        (2, "Filial", "not_in_list"),
        (2, "Guruh", "not_in_list"),
    ]
    # Their only branch does not have to be written.
    await loaded(admin, "students", titles, ["Aziza", "Nurova", None, None])


async def test_foreign_names_are_unknown(ceo, own, foreign, log_in):
    other = await log_in(foreign)
    await other.post("/courses", json={"name": "Secret", "price": "1"})
    titles = ["Guruh nomi", "Filial", "Kurs", "O'qituvchi"]
    row = ["IELTS", "Main", "Secret", "Teacher Foreign"]
    result = await send(ceo, "groups", titles, row)
    assert problems(result) == [
        (2, "Kurs", "not_in_list"),
        (2, "O'qituvchi", "not_in_list"),
    ]


# --- bad files ------------------------------------------------------------


async def test_unreadable_files(ceo, own):
    for content in (b"not a file", b"PK\x03\x04 broken", excel(["Ism"])[:500]):
        error = await send(ceo, "students", content=content, expected=400)
        assert error["code"] == "file_unreadable"


async def test_files_without_the_right_rows(ceo, own):
    cases = {
        "file_empty": [STUDENTS],
        "columns_missing": [["Tel", "FIO"], ["1", "2"]],
        "too_many_rows": [STUDENTS, *[["Ali", "Valiyev"]] * 1001],
    }
    for code, rows in cases.items():
        error = await send(ceo, "students", *rows, expected=400)
        assert error["code"] == code
    error = await send(ceo, "students", [], expected=400)
    assert error["code"] == "file_empty"


async def test_unknown_columns_are_named(ceo, own):
    titles = ["Familiya", "Ism", "Filial", "Sinfi", "telefon raqam"]
    row = ["Nurova", "Aziza", "Main", 7, "90 777 01 01"]
    result = await loaded(ceo, "students", titles, row)
    assert result["ignored_columns"] == ["Sinfi", "telefon raqam"]


async def test_lead_goes_to_the_first_stage(ceo, own, session):
    await loaded(
        ceo,
        "leads",
        ["Имя", "Телефон", "Источник", "Филиал", "Курс"],
        ["Nodira", "90 777 01 01", "Пришёл сам", "Main", "English"],
    )
    lead = (await session.exec(select(Lead).where(Lead.name == "Nodira"))).one()
    assert str(lead.stage_id) == own.stages[0]
    assert lead.source.value == "walk_in" and lead.course_id == uuid.UUID(
        own.ids["course_id"]
    )


async def test_cost_per_row(ceo, own):
    """Loading a student costs the same at the end of a long file."""

    def people(count):
        return [["Aziza", "Nurova", None, f"90777{i:04}", "Group A", -5] for i in count]

    costs = []
    for rows in (people(range(5)), people(range(50))):
        with counted() as statements:
            result = await send(ceo, "students", STUDENTS, *rows, load=False)
        assert result["errors"] == []
        costs.append(len(statements))
    per_row = (costs[1] - costs[0]) / 45
    assert per_row <= 22, per_row  # two of them tell the webhook of this centre
