"""What each kind of file contains and how one row of it becomes an object.

The objects are created by the same services that the forms use, so a file cannot do
anything that a person could not do by hand.
"""

import uuid
from collections.abc import Hashable, Iterable
from decimal import Decimal
from typing import Any, Generic, NamedTuple, TypeVar

from sqlalchemy.orm import joinedload
from sqlmodel import select

from apps import clock
from apps.auth.models import Membership, Role
from apps.auth.permissions import Permission
from apps.auth.tenancy import Tenant
from apps.branch.models import Branch
from apps.centre.models import CustomField
from apps.course.models import Course
from apps.enrollment.schemas import EnrollmentInput
from apps.enrollment.service import enroll
from apps.errors import ErrorCode
from apps.group.models import Group
from apps.group.schedule import RUNNING
from apps.group.schemas import GroupInput
from apps.group.service import create_group
from apps.hr.schemas import ImportedStaffInput
from apps.hr.service import find_accounts, import_staff
from apps.imports import cells
from apps.imports.cells import Choices, choices_of
from apps.imports.labels import GENDERS, METHODS, NO, RELATIONS, SOURCES, YES
from apps.imports.row import Row
from apps.imports.schemas import ImportKind, PaymentRow, StudentRow
from apps.imports.workbook import Column, Language
from apps.marketing.models import Lead, LeadStage
from apps.marketing.schemas import LeadInput
from apps.marketing.service import create_lead
from apps.payments.models import Payment
from apps.payments.schemas import CorrectionInput, PaymentInput
from apps.payments.service import correct, record
from apps.room.models import Room
from apps.schemas import Input
from apps.student.models import Guardian, Student, StudentGuardian
from apps.student.schemas import StudentInput
from apps.student.service import create_student
from apps.types import (
    CustomFieldEntity,
    CustomFieldType,
    GuardianRelation,
    LeadStageKind,
    LedgerKind,
    PaymentKind,
    PaymentStatus,
    RoleCode,
)

Data = TypeVar("Data", bound=Input)

MONEY, DATE, TIME, WHOLE = "#,##0", "DD.MM.YYYY", "HH:MM", "0"
OPENING_BALANCE = "Boshlang'ich qoldiq (Excel)"


class Place(NamedTuple):
    """A room or a group, and the branch it is in."""

    id: uuid.UUID
    branch_id: uuid.UUID


class Importer(Generic[Data]):
    permission: Permission
    title: dict[Language, str]

    def __init__(self, tenant: Tenant, language: Language = "uz"):
        self.tenant = tenant
        self.session = tenant.session
        self.language = language
        self.columns: list[Column] = []

    async def prepare(self) -> None:
        """Load what can be chosen, and describe the columns."""
        raise NotImplementedError

    def read(self, row: Row) -> Data | None:
        raise NotImplementedError

    # Columns that not everybody who may load this kind of file may fill in.
    needs: dict[str, Permission] = {}
    # What to say about a row that is already there.
    already = ErrorCode.ROW_LOADED

    def keys(self, data: Data) -> set[Hashable]:
        """What makes a row the same as another one."""
        raise NotImplementedError

    async def known(self, data: list[Data]) -> set[Hashable]:
        """Keys of what is already in the centre, so that no file is loaded twice."""
        raise NotImplementedError

    async def load(self, data: Data) -> None:
        raise NotImplementedError

    def sums(self, data: Iterable[Data]) -> dict[str, Decimal]:
        return {}

    # --- lists to choose from ---

    async def _load_branches(self) -> None:
        self.branches: Choices[uuid.UUID] = Choices()
        statement = self.tenant.select(Branch).order_by(Branch.name)
        for branch in (await self.session.exec(statement)).all():
            self.branches.add(branch.id, branch.name)
            self._only_branch = branch.id
        if len(self.branches) != 1:
            self._only_branch = None

    def _branch(self, row: Row) -> uuid.UUID | None:
        """Nobody has to write the name of the only branch."""
        return row.choose("branch_id", self.branches) or (
            None if row.has("branch_id") else self._only_branch
        )

    def _branch_column(self, hint: dict[str, str] | None = None) -> Column:
        """With a hint: another column can tell the branch too."""
        return Column(
            "branch_id",
            "Filial",
            "Филиал",
            is_required=self._only_branch is None and hint is None,
            options=tuple(self.branches.labels),
            hint=hint or {},
        )

    async def _load_courses(self) -> None:
        self.courses: Choices[uuid.UUID] = Choices()
        statement = select(Course.id, Course.name).order_by(Course.name)
        statement = statement.where(Course.deleted_at.is_(None))
        for course_id, name in await self.session.exec(statement):
            self.courses.add(course_id, name)

    async def _load_teachers(self) -> None:
        self.teachers: Choices[uuid.UUID] = Choices()
        statement = (
            self.tenant.select(Membership)
            .where(Membership.is_active)
            .options(joinedload(Membership.user))
        )
        for member in (await self.session.exec(statement)).all():
            user = member.user
            reverse = f"{user.last_name} {user.first_name}"
            self.teachers.add(member.id, member.name, reverse, user.phone_number)

    async def _load_groups(self) -> None:
        self.groups: Choices[Place] = Choices()
        statement = (
            self.tenant.select(Group)
            .where(Group.status.in_(RUNNING))
            .order_by(Group.name)
        )
        for group in (await self.session.exec(statement)).all():
            self.groups.add(Place(group.id, group.branch_id), group.name)

    # --- the centre's own fields ---

    async def _load_custom_fields(self, entity: CustomFieldEntity) -> None:
        statement = (
            select(CustomField)
            .where(CustomField.entity == entity)
            .order_by(CustomField.position, CustomField.created_at)
        )
        self.custom_fields = (await self.session.exec(statement)).all()

    def _custom_columns(self) -> list[Column]:
        formats = {CustomFieldType.DATE: DATE, CustomFieldType.NUMBER: "General"}
        words = (YES[self.language], NO[self.language])
        return [
            Column(
                f"custom_values.{field.key}",
                field.label,
                field.label,
                is_required=field.is_required,
                number_format=formats.get(field.type, "@"),
                options=(
                    words
                    if field.type is CustomFieldType.BOOLEAN
                    else tuple(field.options)
                ),
            )
            for field in self.custom_fields
        ]

    def _custom_values(self, row: Row) -> dict[str, Any]:
        values = {}
        for field in self.custom_fields:
            key = f"custom_values.{field.key}"
            match field.type:
                case CustomFieldType.NUMBER:
                    value = row.read(key, lambda cell: float(cells.number(cell)))
                case CustomFieldType.BOOLEAN:
                    value = row.read(key, cells.yes_or_no)
                case CustomFieldType.DATE:
                    value = row.read(key, lambda cell: cells.day(cell).isoformat())
                case CustomFieldType.SELECT:
                    options: Choices[str] = Choices()
                    for option in field.options:
                        options.add(option, option)
                    value = row.choose(key, options)
                case _:
                    value = row.text(key)
            if value is not None:
                values[field.key] = value
            elif field.is_required:
                row.problem(key, "missing")
        return values


# --- teachers -------------------------------------------------------------


class Teachers(Importer[ImportedStaffInput]):
    permission = Permission.ACCOUNTS_MANAGE
    title = {"uz": "O'qituvchilar", "ru": "Преподаватели"}

    async def prepare(self) -> None:
        await self._load_branches()
        statement = select(Role.id).where(Role.code == RoleCode.TEACHER)
        self._role_id = (await self.session.exec(statement)).one()
        self.columns = [
            Column("first_name", "Ism", "Имя", True, "Dilnoza"),
            Column("last_name", "Familiya", "Фамилия", True, "Karimova"),
            Column("phone_number", "Telefon", "Телефон", True, "90 123 45 67"),
            Column(
                "branch_ids",
                "Filiallar",
                "Филиалы",
                options=tuple(self.branches.labels),
                is_open=True,
                hint={
                    "uz": "Bir nechta bo'lsa, nuqtali vergul bilan. Bo'sh: hammasi.",
                    "ru": "Несколько через точку с запятой. Пусто: все филиалы.",
                },
            ),
            Column(
                "hired_on",
                "Ishga kirgan",
                "Принят на работу",
                example="01.09.2026",
                number_format=DATE,
            ),
        ]

    def read(self, row: Row) -> ImportedStaffInput | None:
        return row.build(
            ImportedStaffInput,
            {
                "first_name": row.text("first_name"),
                "last_name": row.text("last_name"),
                "phone_number": row.text("phone_number"),
                "branch_ids": row.choose_many("branch_ids", self.branches) or None,
                "hired_on": row.read("hired_on", cells.day),
                "role_ids": [self._role_id],
            },
        )

    def keys(self, data: ImportedStaffInput) -> set[Hashable]:
        return {data.phone_number}

    async def known(self, data: list[ImportedStaffInput]) -> set[Hashable]:
        phones = [row.phone_number for row in data]
        self._accounts = await find_accounts(phones)
        statement = select(Membership.user_id).where(
            Membership.user_id.in_(self._accounts.values())
        )
        here = set((await self.session.exec(statement)).all())
        return {phone for phone, user_id in self._accounts.items() if user_id in here}

    async def load(self, data: ImportedStaffInput) -> None:
        await import_staff(self.tenant, data, self._accounts.get(data.phone_number))


# --- groups ---------------------------------------------------------------


class Groups(Importer[GroupInput]):
    permission = Permission.GROUPS_MANAGE
    title = {"uz": "Guruhlar", "ru": "Группы"}

    async def prepare(self) -> None:
        await self._load_branches()
        await self._load_courses()
        await self._load_teachers()
        self._rooms: Choices[Place] = Choices()
        statement = self.tenant.select(Room).order_by(Room.name)
        for room in (await self.session.exec(statement)).all():
            self._rooms.add(Place(room.id, room.branch_id), room.name)

        self.columns = [
            Column("name", "Guruh nomi", "Название группы", True, "Ingliz A1"),
            self._branch_column(),
            Column(
                "course_id",
                "Kurs",
                "Курс",
                is_required=True,
                options=tuple(self.courses.labels),
                hint={
                    "uz": "Kurs oldin Tizm'da ochilgan bo'lishi kerak.",
                    "ru": "Курс должен быть уже создан в Tizm.",
                },
            ),
            Column(
                "teacher_id",
                "O'qituvchi",
                "Преподаватель",
                options=tuple(self.teachers.labels),
                hint={
                    "uz": "Ism va familiya yoki telefon raqami.",
                    "ru": "Имя и фамилия или номер телефона.",
                },
            ),
            Column(
                "weekdays",
                "Kunlar",
                "Дни",
                example="Du, Cho, Ju",
                hint={
                    "uz": "Vergul bilan: Du, Cho, Ju. Yoki: toq, juft.",
                    "ru": "Через запятую: Пн, Ср, Пт. Или: чётные, нечётные.",
                },
            ),
            Column(
                "start_time",
                "Dars boshlanadi",
                "Начало урока",
                example="14:00",
                number_format=TIME,
                hint={
                    "uz": "Hamma kunlar uchun bitta vaqt. Boshqacha kunlar bo'lsa, "
                    "keyin guruh sahifasida qo'shing.",
                    "ru": "Одно время для всех дней. Другое время добавьте потом на "
                    "странице группы.",
                },
            ),
            Column(
                "end_time",
                "Dars tugaydi",
                "Конец урока",
                example="15:30",
                number_format=TIME,
            ),
            Column("room_id", "Xona", "Кабинет", options=tuple(self._rooms.labels)),
            Column(
                "price",
                "Narxi",
                "Цена",
                example="600 000",
                number_format=MONEY,
                hint={
                    "uz": "Bo'sh: kursning narxi.",
                    "ru": "Пусто: цена курса.",
                },
            ),
            Column(
                "max_students",
                "Nechta joy bor",
                "Сколько мест",
                example="12",
                number_format=WHOLE,
            ),
            Column(
                "started_on",
                "Guruh boshlanishi",
                "Начало группы",
                example="01.09.2026",
                number_format=DATE,
            ),
            Column(
                "ends_on",
                "Guruh tugashi",
                "Конец группы",
                example="31.05.2027",
                number_format=DATE,
            ),
        ]

    def _times(self, row: Row, branch_id: uuid.UUID | None) -> list[dict[str, Any]]:
        days = row.read("weekdays", cells.weekdays) or []
        start = row.read("start_time", cells.clock_time)
        end = row.read("end_time", cells.clock_time)
        room = row.choose(
            "room_id", self._rooms, lambda room: room.branch_id == branch_id
        )
        keys = ("weekdays", "start_time", "end_time")
        if any(map(row.has, (*keys, "room_id"))):
            for key in keys:
                if not row.has(key):
                    row.problem(key, "missing")
        if start and end and end <= start:
            row.problem("end_time", "time_order")
        if not (start and end):
            return []
        room_id = room.id if room else None
        times = {"start_time": start, "end_time": end, "room_id": room_id}
        return [{"weekday": day, **times} for day in days if start < end]

    def read(self, row: Row) -> GroupInput | None:
        branch_id = self._branch(row)
        return row.build(
            GroupInput,
            {
                "name": row.text("name"),
                "branch_id": branch_id,
                "course_id": row.choose("course_id", self.courses),
                "teacher_id": row.choose("teacher_id", self.teachers),
                "times": self._times(row, branch_id),
                "price": row.read("price", cells.number),
                "max_students": row.read("max_students", cells.whole_number),
                "started_on": row.read("started_on", cells.day),
                "ends_on": row.read("ends_on", cells.day),
            },
        )

    def keys(self, data: GroupInput) -> set[Hashable]:
        return {(data.branch_id, data.name.casefold())}

    async def known(self, data: list[GroupInput]) -> set[Hashable]:
        statement = select(Group.branch_id, Group.name).where(
            Group.status.in_(RUNNING), Group.deleted_at.is_(None)
        )
        rows = (await self.session.exec(statement)).all()
        return {(branch_id, name.casefold()) for branch_id, name in rows}

    async def load(self, data: GroupInput) -> None:
        await create_group(self.tenant, data, commit=False)


# --- students -------------------------------------------------------------


class Students(Importer[StudentRow]):
    permission = Permission.STUDENTS_MANAGE
    needs = {
        "group_ids": Permission.GROUPS_MANAGE,
        "joined_on": Permission.GROUPS_MANAGE,
        "price": Permission.PRICES_MANAGE,
        "balance": Permission.PRICES_MANAGE,
    }
    title = {"uz": "O'quvchilar", "ru": "Ученики"}

    async def prepare(self) -> None:
        await self._load_branches()
        await self._load_groups()
        await self._load_custom_fields(CustomFieldEntity.STUDENT)
        self._genders = choices_of(GENDERS, self.language)
        self._relations = choices_of(RELATIONS, self.language)
        self.columns = [
            Column("first_name", "Ism", "Имя", True, "Ali"),
            Column("last_name", "Familiya", "Фамилия", True, "Valiyev"),
            Column("phone_number", "Telefon", "Телефон", example="90 123 45 67"),
            Column(
                "guardians.0.phone_number",
                "Ota-onasining telefoni",
                "Телефон родителя",
                example="91 765 43 21",
                hint={
                    "uz": "Bitta raqam. Aka-ukalarda bir xil bo'lishi mumkin.",
                    "ru": "Один номер. У братьев и сестёр может совпадать.",
                },
            ),
            Column(
                "guardians.0.full_name",
                "Ota-onasining ismi",
                "Имя родителя",
                example="Nodira Valiyeva",
            ),
            Column(
                "guardians.0.relation",
                "Kimi",
                "Кем приходится",
                options=tuple(self._relations.labels),
            ),
            self._branch_column(
                {"uz": "Bo'sh: guruhning filiali.", "ru": "Пусто: филиал группы."}
            ),
            Column(
                "group_ids",
                "Guruh",
                "Группа",
                options=tuple(self.groups.labels),
                is_open=True,
                hint={
                    "uz": "Guruh oldin yuklangan bo'lsin. Bir nechta bo'lsa, nuqtali "
                    "vergul bilan.",
                    "ru": "Группа должна быть уже загружена. Несколько через точку с "
                    "запятой.",
                },
            ),
            Column(
                "joined_on",
                "Guruhga qo'shilgan kuni",
                "В группе с",
                example="01.09.2026",
                number_format=DATE,
                hint={
                    "uz": "Bo'sh: bugun. O'tgan darslar uchun pul hisoblanmaydi.",
                    "ru": "Пусто: сегодня. За прошедшие уроки деньги не начисляются.",
                },
            ),
            *self._money_columns(),
            Column("birthday", "Tug'ilgan kuni", "День рождения", number_format=DATE),
            Column("gender", "Jinsi", "Пол", options=tuple(self._genders.labels)),
            Column("address", "Manzil", "Адрес"),
            Column("notes", "Izoh", "Комментарий"),
            *self._custom_columns(),
        ]

    def _money_columns(self) -> list[Column]:
        return [
            Column(
                "price",
                "Kelishilgan narx",
                "Договорная цена",
                example="500 000",
                number_format=MONEY,
                hint={
                    "uz": "Bo'sh: guruhning narxi.",
                    "ru": "Пусто: цена группы.",
                },
            ),
            Column(
                "balance",
                "Hisobi (qarz minus bilan)",
                "Баланс (долг с минусом)",
                example="-300 000",
                number_format=MONEY,
                hint={
                    "uz": "Bugungi holat. Qarzi bo'lsa: -300 000. Oldindan "
                    "to'lagan bo'lsa, ishlatilmagan qismi: 200 000.",
                    "ru": "На сегодня. Если есть долг: -300 000. Если заплатил вперёд, "
                    "неиспользованная часть: 200 000.",
                },
            ),
        ]

    def _guardians(self, row: Row) -> list[dict[str, Any]]:
        keys = ("phone_number", "full_name", "relation")
        if not any(row.has(f"guardians.0.{key}") for key in keys):
            return []
        relation = row.choose("guardians.0.relation", self._relations)
        relation = relation or GuardianRelation.OTHER
        guardian = {
            "phone_number": row.text("guardians.0.phone_number"),
            # Old tables often have only the number.
            "full_name": row.text("guardians.0.full_name") or "Ota-ona",
            "relation": relation,
            "is_primary": True,
        }
        return [{key: value for key, value in guardian.items() if value is not None}]

    def read(self, row: Row) -> StudentRow | None:
        written = row.choose("branch_id", self.branches)
        groups = row.choose_many(
            "group_ids",
            self.groups,
            lambda group: group.branch_id == (written or self._only_branch),
        )
        if len(groups) > 1 and row.has("price"):
            row.problem("price", ErrorCode.PRICE_FOR_ONE_GROUP)
        if not groups:
            for key in ("joined_on", "price"):
                if row.has(key) and not row.has("group_ids"):
                    row.problem("group_ids", "missing")
        branch_id = written or self._only_branch
        if branch_id is None and groups and not row.has("branch_id"):
            branch_id = groups[0].branch_id

        texts = ("first_name", "last_name", "phone_number", "address", "notes")
        return row.build(
            StudentRow,
            {
                **{key: row.text(key) for key in texts},
                "guardians": self._guardians(row),
                "branch_id": branch_id,
                "birthday": row.read("birthday", cells.day),
                "gender": row.choose("gender", self._genders),
                "custom_values": self._custom_values(row),
                "group_ids": [group.id for group in groups],
                "joined_on": row.read("joined_on", cells.day),
                "price": row.read("price", cells.number),
                "balance": row.read("balance", cells.number),
            },
        )

    def keys(self, data: StudentRow) -> set[Hashable]:
        """Namesakes are different people if their phone numbers are different."""
        phones = [data.phone_number, *(g.phone_number for g in data.guardians)]
        return _student_keys(data.first_name, data.last_name, phones)

    async def known(self, data: list[StudentRow]) -> set[Hashable]:
        # The whole centre: a student may have been entered in another branch.
        people: dict[uuid.UUID, tuple[str, str, list[str | None]]] = {}
        rows = await self.session.exec(_students_with_phones())
        for student_id, _, first, last, own, guardian in rows:
            people.setdefault(student_id, (first, last, [own]))[2].append(guardian)
        return {key for person in people.values() for key in _student_keys(*person)}

    async def load(self, data: StudentRow) -> None:
        student = await create_student(
            self.tenant,
            StudentInput.model_validate(
                data.model_dump(include=set(StudentInput.model_fields))
            ),
            commit=False,
        )
        for group_id in data.group_ids:
            terms = EnrollmentInput(
                student_id=student.id,
                group_id=group_id,
                joined_on=data.joined_on,
                price=data.price,
            )
            await enroll(self.tenant, terms, commit=False)
        if data.balance:
            opening = CorrectionInput(
                kind=LedgerKind.ADJUSTMENT,
                amount=data.balance,
                description=OPENING_BALANCE,
            )
            await correct(self.tenant, student, opening, commit=False)

    def sums(self, data: Iterable[StudentRow]) -> dict[str, Decimal]:
        balances = [row.balance for row in data if row.balance]
        return {
            "debt": -sum((b for b in balances if b < 0), Decimal(0)),
            "prepaid": sum((b for b in balances if b > 0), Decimal(0)),
        }


def _students_with_phones() -> Any:
    """One row for each guardian of each student."""
    return (
        select(
            Student.id,
            Student.code,
            Student.first_name,
            Student.last_name,
            Student.phone_number,
            Guardian.phone_number,
        )
        .outerjoin(StudentGuardian, StudentGuardian.student_id == Student.id)
        .outerjoin(Guardian, Guardian.id == StudentGuardian.guardian_id)
        .where(Student.deleted_at.is_(None))
    )


def _student_keys(
    first_name: str, last_name: str, phones: Iterable[str | None]
) -> set[Hashable]:
    name = (cells.normalise(first_name), cells.normalise(last_name))
    return {(*name, phone) for phone in set(filter(None, phones)) or {None}}


# --- payments -------------------------------------------------------------


class Payments(Importer[PaymentRow]):
    # Not `payments.create`: this money goes around the cash shift.
    permission = Permission.FINANCE_MANAGE
    title = {"uz": "To'lovlar", "ru": "Оплаты"}

    async def prepare(self) -> None:
        self._methods = choices_of(METHODS, self.language)
        self._students: Choices[uuid.UUID] = Choices()
        statement = _students_with_phones().where(*self.tenant.visible(Student))
        for student_id, code, first, last, *phones in await self.session.exec(
            statement
        ):
            name = f"{first} {last}"
            self._students.add(student_id, name, f"{last} {first}", code, *phones)
        self.columns = [
            Column(
                "student_id",
                "O'quvchi",
                "Ученик",
                is_required=True,
                example="Ali Valiyev",
                hint={
                    "uz": "Ism va familiya, telefon raqami yoki o'quvchi kodi.",
                    "ru": "Имя и фамилия, номер телефона или код ученика.",
                },
            ),
            Column(
                "amount",
                "Summa",
                "Сумма",
                is_required=True,
                example="600 000",
                number_format=MONEY,
            ),
            Column(
                "method",
                "To'lov turi",
                "Способ оплаты",
                is_required=True,
                options=tuple(self._methods.labels),
            ),
            Column(
                "paid_on",
                "Sana",
                "Дата",
                is_required=True,
                example="05.12.2026",
                number_format=DATE,
                hint={
                    "uz": "Faqat o'quvchining hisobiga kirmagan to'lovlarni yozing, "
                    "aks holda pul ikki marta hisoblanadi.",
                    "ru": "Только оплаты, которые ещё не учтены в балансе ученика, иначе "
                    "деньги будут учтены дважды.",
                },
            ),
            Column("comment", "Izoh", "Комментарий"),
        ]

    def read(self, row: Row) -> PaymentRow | None:
        paid_on = row.read("paid_on", cells.day)
        if paid_on is not None and paid_on > clock.today():
            row.problem("paid_on", ErrorCode.IN_THE_FUTURE)
        return row.build(
            PaymentRow,
            {
                "student_id": row.choose("student_id", self._students),
                "amount": row.read("amount", cells.number),
                "method": row.choose("method", self._methods),
                "paid_on": paid_on,
                "comment": row.text("comment"),
            },
        )

    def keys(self, data: PaymentRow) -> set[Hashable]:
        return {(data.student_id, data.paid_on, data.amount, data.method)}

    async def known(self, data: list[PaymentRow]) -> set[Hashable]:
        first = min(row.paid_on for row in data)
        statement = select(
            Payment.student_id, Payment.paid_at, Payment.amount, Payment.method
        ).where(
            Payment.paid_at >= clock.at(first),
            Payment.kind == PaymentKind.PAYMENT,
            Payment.status == PaymentStatus.APPROVED,
        )
        return {
            (student_id, clock.local_date(paid_at), amount, method)
            for student_id, paid_at, amount, method in await self.session.exec(
                statement
            )
        }

    async def load(self, data: PaymentRow) -> None:
        payment = PaymentInput.model_validate(data.model_dump(exclude={"paid_on"}))
        await record(
            self.tenant,
            PaymentKind.PAYMENT,
            payment,
            paid_on=data.paid_on,
            commit=False,
        )

    def sums(self, data: Iterable[PaymentRow]) -> dict[str, Decimal]:
        return {"paid": sum((row.amount for row in data), Decimal(0))}


# --- leads ----------------------------------------------------------------


class Leads(Importer[LeadInput]):
    permission = Permission.LEADS_MANAGE
    title = {"uz": "Lidlar", "ru": "Лиды"}
    already = ErrorCode.LEAD_EXISTS

    async def prepare(self) -> None:
        await self._load_branches()
        await self._load_courses()
        await self._load_custom_fields(CustomFieldEntity.LEAD)
        self._sources = choices_of(SOURCES, self.language)
        self.columns = [
            Column("name", "Ismi", "Имя", example="Nodira"),
            Column("phone_number", "Telefon", "Телефон", True, "90 123 45 67"),
            Column(
                "source",
                "Manba",
                "Источник",
                is_required=True,
                options=tuple(self._sources.labels),
            ),
            self._branch_column(),
            Column("course_id", "Kurs", "Курс", options=tuple(self.courses.labels)),
            Column("notes", "Izoh", "Комментарий"),
            *self._custom_columns(),
        ]

    def read(self, row: Row) -> LeadInput | None:
        return row.build(
            LeadInput,
            {
                "name": row.text("name"),
                "phone_number": row.text("phone_number"),
                "source": row.choose("source", self._sources),
                "branch_id": self._branch(row),
                "course_id": row.choose("course_id", self.courses),
                "notes": row.text("notes"),
                "custom_values": self._custom_values(row),
                # Checked here for the whole file at once.
                "allow_duplicate": True,
            },
        )

    def keys(self, data: LeadInput) -> set[Hashable]:
        return {data.phone_number}

    async def known(self, data: list[LeadInput]) -> set[Hashable]:
        statement = (
            select(Lead.phone_number)
            .join(LeadStage, LeadStage.id == Lead.stage_id)
            .where(Lead.deleted_at.is_(None), LeadStage.kind == LeadStageKind.OPEN)
        )
        return set((await self.session.exec(statement)).all())

    async def load(self, data: LeadInput) -> None:
        await create_lead(self.tenant, data, commit=False)


IMPORTERS: dict[ImportKind, type[Importer]] = {
    ImportKind.TEACHERS: Teachers,
    ImportKind.GROUPS: Groups,
    ImportKind.STUDENTS: Students,
    ImportKind.PAYMENTS: Payments,
    ImportKind.LEADS: Leads,
}
