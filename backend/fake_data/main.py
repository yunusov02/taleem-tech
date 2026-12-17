"""Fills an empty database with a demo centre that has worked for three months.

    python -m fake_data.main

The same services are used as in the API, day by day, so balances, the cash book and
the audit log are as consistent as in a real centre.
"""

import asyncio
import random
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import date, time, timedelta
from decimal import ROUND_CEILING, Decimal
from itertools import count, product

from faker import Faker
from sqlmodel import select

import apps.models  # noqa: F401  (relationships refer to each other by name)
from apps import clock
from apps.analytics.backtest import check_risks
from apps.auth.models import Role
from apps.auth.tenancy import Tenant, load_tenant
from apps.branch.models import Branch
from apps.centre.models import Centre
from apps.centre.schemas import CentreInput, Owner
from apps.centre.service import create_centre, get_settings
from apps.coins.models import Prize
from apps.coins.schemas import GiveInput
from apps.coins.service import close, get_shelf, give, order
from apps.coins.service import get_balance as get_coins
from apps.course.models import Course, Curriculum
from apps.crud import save
from apps.db.session import AsyncSessionLocal, engine
from apps.enrollment.discounts import create_rule
from apps.enrollment.models import Enrollment
from apps.enrollment.schemas import (
    DiscountInput,
    DiscountRuleInput,
    EnrollmentInput,
)
from apps.enrollment.service import add_discount, enroll
from apps.finance.models import ExpenseTemplate, Payroll
from apps.finance.payroll import approve, count_month, pay
from apps.finance.report import set_plan
from apps.finance.schemas import (
    BudgetInput,
    CashEntryInput,
    PayInput,
    TransferInput,
)
from apps.finance.service import create_entry, get_summary, transfer
from apps.group.models import Group
from apps.group.schemas import GroupInput, WaitlistInput
from apps.group.service import create_group
from apps.group.waitlist import add as add_waiting
from apps.hr.models import SalaryRule
from apps.hr.schemas import StaffInput
from apps.hr.service import create_staff
from apps.lessons.models import Holiday, Lesson
from apps.lessons.planner import plan_centre
from apps.lessons.schemas import AttendanceInput
from apps.lessons.service import get_roster, mark_attendance
from apps.marketing.campaigns import create_campaign
from apps.marketing.models import Lead
from apps.marketing.schemas import (
    CampaignInput,
    ConvertInput,
    LeadInput,
    MoveInput,
    TaskInput,
    TaskUpdate,
)
from apps.marketing.service import convert_lead, create_lead, get_stages, move_lead
from apps.marketing.tasks import create_task, update_task
from apps.payments.billing import get_balance
from apps.payments.schemas import PaymentInput
from apps.payments.service import record
from apps.room.models import Room
from apps.student.models import Student
from apps.student.schemas import StudentInput
from apps.student.service import create_student
from apps.types import (
    EnrollmentStatus,
    LeadSource,
    LeadStageKind,
    LessonStatus,
    LostReason,
    OrderStatus,
    PaymentKind,
    RoleCode,
)
from fake_data.calls import connect_telephone
from fake_data.coming import get_tired, invite, join, talk
from fake_data.debts import divide_debts
from fake_data.homes import put_on_the_map, send_homes
from fake_data.others import make_up_the_others
from fake_data.site import publish_site
from fake_data.study import (
    TOPICS,
    add_materials,
    examine,
    give_certificates,
    grade,
    study,
)
from fake_data.talks import write_to_each_other
from fake_data.work import hire, look_after_staff, visit_lessons

PASSWORD = "password"
DAYS = 90
STUDENTS_PER_GROUP = 8

COURSES = [("Ingliz tili", 600_000), ("Matematika", 500_000), ("IT asoslari", 800_000)]
PAY_DAYS = (1, 3, 4, 5, 7, 10, 14, 20)
PRIZES = [
    ("Qalam va daftar", 50, 200),
    ("Stiker to'plami", 80, None),
    ("Termokrujka", 250, 15),
    ("Futbolka", 400, 20),
    ("Ryukzak", 900, 3),
]
CAMPAIGNS = [
    ("Instagram: bepul sinov darsi", "instagram", 1_200_000),
    ("Telegram kanaldagi e'lon", "telegram", 400_000),
]
STAFF = [
    ("menejer", RoleCode.MANAGER),
    ("admin", RoleCode.ADMIN),
    ("moliya", RoleCode.FINANCE),
    ("hr", RoleCode.HR),
    ("marketing", RoleCode.MARKETING),
    ("ustoz1", RoleCode.TEACHER),
    ("ustoz2", RoleCode.TEACHER),
    ("ustoz3", RoleCode.TEACHER),
]
DISCOUNTS = [
    ("sibling", "Aka-uka", Decimal(10), {}),
    ("prepayment", "3 oy oldindan", Decimal(10), {"months": 3}),
    ("prepayment", "6 oy oldindan", Decimal(15), {"months": 6}),
    ("promo", "Yangi yil", Decimal(20), {"code": "YANGIYIL", "months": 1}),
]
BILLS = [
    ("Ijara", "rent", 6_000_000),
    ("Internet", "internet", 250_000),
    ("Elektr", "electricity", 900_000),
]
PLAN = {
    "student_payment": 55_000_000,
    "salary": 35_000_000,
    "rent": 6_000_000,
    "electricity": 800_000,
    "internet": 250_000,
    "marketing": 1_500_000,
}
OFFICE_SALARY = [("fixed", 4_000_000)]
SALARIES = {
    "ustoz1": [("percent", 40)],
    "ustoz2": [("fixed", 2_000_000), ("per_student", 60_000)],
    "ustoz3": [("per_lesson", 90_000)],
}
ODD = ("monday", "wednesday", "friday")
EVEN = ("tuesday", "thursday", "saturday")
HOLIDAYS = [
    ("Yangi yil", 1, 1),
    ("Xotin-qizlar kuni", 3, 8),
    ("Navro'z", 3, 21),
    ("Xotira va qadrlash kuni", 5, 9),
    ("Mustaqillik kuni", 9, 1),
    ("O'qituvchi va murabbiylar kuni", 10, 1),
    ("Konstitutsiya kuni", 12, 8),
]
ATTENDANCE = {"present": 85, "late": 6, "absent": 6, "excused": 3}
TIRED = {"present": 25, "late": 10, "absent": 60, "excused": 5}

fake = Faker("uz_UZ")
phones = (f"+99890{number:07}" for number in count(1_000_001))


def travel(day: date, at: time = time(9)) -> None:
    """Everything that happens next is written down as if it were that day."""
    start, ticks = clock.at(day, at), count()
    clock._system_time = lambda: start + timedelta(milliseconds=next(ticks))


def pick(weights: dict[str, int]) -> str:
    return random.choices(list(weights), list(weights.values()))[0]


def person() -> dict[str, str]:
    return {"first_name": fake.first_name(), "last_name": fake.last_name()}


class Demo:
    def __init__(self, name: str, login: str):
        self.name, self.login = name, login
        self.staff = {}
        self.groups = []
        self.guardian: dict | None = None
        self.student_id = None  # the last one who has come
        self.campaigns = []
        self.tired = set()  # students who miss lessons more and more often

    @asynccontextmanager
    async def work(self) -> AsyncIterator[Tenant]:
        async with AsyncSessionLocal() as session:
            yield await load_tenant(session, self.staff[self.login])

    async def open(self) -> None:
        """Branches, rooms, courses and people."""
        owner = Owner(
            **person(),
            phone_number=next(phones),
            username=self.login,
            password=PASSWORD,
        )
        async with AsyncSessionLocal() as session:
            _, ceo = await create_centre(session, CentreInput(name=self.name), owner)
            await session.commit()
        self.staff[self.login] = ceo.id

        async with self.work() as tenant:
            self.branches = [Branch(name=name) for name in ("Markaziy", "Chilonzor")]
            put_on_the_map(self.branches)
            self.courses = [
                Course(name=name, price=Decimal(price)) for name, price in COURSES
            ]
            await save(tenant.session, *self.branches, *self.courses, commit=False)
            for course in self.courses:
                tenant.session.add_all(
                    Curriculum(course_id=course.id, position=n, name=name)
                    for n, name in enumerate(TOPICS[course.name], 1)
                )
            await add_materials(tenant, self.courses)
            for name, month, day in HOLIDAYS:
                for year in {clock.today().year, clock.today().year + 1}:
                    starts_on = date(year, month, day)
                    holiday = Holiday(name=name, starts_on=starts_on, ends_on=starts_on)
                    tenant.session.add(holiday)
            self.rooms = [
                Room(name=f"{number}-xona", capacity=12, branch_id=branch.id)
                for branch, number in product(self.branches, (1, 2))
            ]
            await save(tenant.session, *self.rooms)

            roles = await tenant.session.exec(select(Role))
            roles = {role.code: role.id for role in roles}
            for login, code in STAFF:
                login = f"{self.login}-{login}"
                data = StaffInput(
                    **person(),
                    phone_number=next(phones),
                    username=login,
                    password=PASSWORD,
                    role_ids=[roles[code]],
                )
                self.staff[login] = (await create_staff(tenant, data)).id
                for kind, value in SALARIES.get(login.split("-")[1], OFFICE_SALARY):
                    rule = SalaryRule(
                        membership_id=self.staff[login],
                        kind=kind,
                        value=Decimal(value),
                    )
                    await save(tenant.session, rule)

            for name, category, amount in BILLS:
                template = ExpenseTemplate(
                    branch_id=self.branches[0].id,
                    name=name,
                    category=category,
                    amount=Decimal(amount),
                )
                tenant.session.add(template)
            await save(tenant.session)

            for reason, name, value, extra in DISCOUNTS:
                rule = DiscountRuleInput(
                    reason=reason, name=name, kind="percent", value=value, **extra
                )
                await create_rule(tenant, rule)

            rules = await get_settings(tenant.session)
            rules.referral_bonus = Decimal(50_000)
            rules.referral_welcome = Decimal(30_000)
            rules.coins_per_lesson = 10
            rules.uses_assistant = True
            rules.shares_figures = self.login == "demo"
            rules.asks_home = True
            await save(tenant.session, rules)

            for name, price, stock in PRIZES:
                tenant.session.add(Prize(name=name, price=price, stock=stock))
            await save(tenant.session)

            for name, source, budget in CAMPAIGNS:
                data = CampaignInput(
                    name=name,
                    source=source,
                    branch_id=self.branches[0].id,
                    course_id=self.courses[0].id,
                    budget=Decimal(budget),
                    starts_on=clock.today(),
                )
                self.campaigns.append(await create_campaign(tenant, data))

    async def start_groups(self, number: int) -> None:
        """As many lessons at a time as there are teachers, so nothing clashes."""
        teachers = [key for key in self.staff if "ustoz" in key]
        rooms = self.rooms[: len(teachers)]
        places = list(product((ODD, EVEN), (9, 14, 17), rooms))
        for index, (days, hour, room) in enumerate(places[:number]):
            course = self.courses[index % len(self.courses)]
            times = [
                {
                    "weekday": day,
                    "start_time": time(hour),
                    "end_time": time(hour + 1, 30),
                    "room_id": room.id,
                }
                for day in days
            ]
            async with self.work() as tenant:
                group = GroupInput(
                    name=f"{course.name} {index + 1}",
                    branch_id=room.branch_id,
                    course_id=course.id,
                    max_students=12,
                    started_on=clock.today(),
                    teacher_id=self.staff[teachers[index % len(teachers)]],
                    times=times,
                )
                self.groups.append((await create_group(tenant, group)).id)
            for _ in range(STUDENTS_PER_GROUP):
                await self.add_student(self.groups[-1], room.branch_id)

    async def add_student(self, group_id, branch_id) -> None:
        # Some are brothers and sisters of the student before them.
        if self.guardian is None or random.random() > 0.12:
            self.guardian = {
                "full_name": fake.name(),
                "phone_number": next(phones),
                "relation": random.choice(["father", "mother"]),
                "is_primary": True,
            }
        data = StudentInput(
            **person(),
            phone_number=next(phones),
            branch_id=branch_id,
            birthday=fake.date_of_birth(minimum_age=9, maximum_age=22),
            gender=random.choice(["male", "female"]),
            guardians=[self.guardian],
        )
        if self.student_id and random.random() < 0.08:
            data.referred_by_id = self.student_id
        async with self.work() as tenant:
            student = await create_student(tenant, data)
            self.student_id = student.id
            place = EnrollmentInput(student_id=student.id, group_id=group_id)
            enrollment = await enroll(tenant, place)
            if random.random() < 0.05:
                discount = DiscountInput(
                    kind="percent", value=Decimal(10), reason="Direktor ruxsati"
                )
                await add_discount(tenant, enrollment, discount)
            # Most people pay for the first month when they join.
            if random.random() < 0.8:
                group = await tenant.session.get_one(Group, group_id)
                await self.take_money(tenant, student, group.price)

    async def take_money(self, tenant: Tenant, student, amount: Decimal) -> None:
        payment = PaymentInput(
            student_id=student.id,
            amount=amount,
            method=pick({"cash": 60, "terminal": 25, "click": 10, "payme": 5}),
        )
        await record(tenant, PaymentKind.PAYMENT, payment)

    # --- one day ----------------------------------------------------------

    async def plan(self) -> None:
        """What the worker does every night."""
        async with self.work() as tenant:
            await plan_centre(tenant.session)

    async def teach(self) -> None:
        today = clock.today()
        async with self.work() as tenant:
            lessons = await tenant.session.exec(
                select(Lesson.id).where(
                    Lesson.starts_at >= clock.at(today),
                    Lesson.starts_at < clock.at(today + clock.DAY),
                    Lesson.status == LessonStatus.PLANNED,
                )
            )
            ids = lessons.all()
        for lesson_id in ids:
            if random.random() < 0.01:
                continue  # forgotten: the first page reminds of it
            async with self.work() as tenant:
                await self.mark(tenant, await tenant.get(Lesson, lesson_id))

    async def mark(self, tenant: Tenant, lesson) -> None:
        marks = [
            {"student_id": row["student"].id, "status": status, "grade": grade(status)}
            for row in await get_roster(tenant, lesson)
            for status in [
                pick(TIRED if row["student"].id in self.tired else ATTENDANCE)
            ]
        ]
        if marks:
            await mark_attendance(tenant, lesson, AttendanceInput(marks=marks))
            await study(tenant, lesson)

    async def examine(self) -> None:
        async with self.work() as tenant:
            for group_id in self.groups:
                await examine(tenant, group_id)

    async def collect_payments(self) -> None:
        """Most pay in advance, some only what they owe, some not at all."""
        async with self.work() as tenant:
            statement = (
                select(Student, Group.price)
                .join(Enrollment, Enrollment.student_id == Student.id)
                .join(Group, Group.id == Enrollment.group_id)
                .where(Enrollment.status == EnrollmentStatus.ACTIVE)
            )
            for student, price in (await tenant.session.exec(statement)).all():
                debt = -await get_balance(tenant.session, student.id)
                # Not all on the same day, and nobody pays for a month twice.
                if debt <= -price / 2 or random.random() > 0.4:
                    continue
                habit = pick({"in advance": 75, "debt": 15, "nothing": 10})
                amount = debt + price if habit == "in advance" else debt
                # Nobody pays tiyins: the rest stays on the balance.
                amount = (amount / 1000).to_integral_value(ROUND_CEILING) * 1000
                if amount > 0 and habit != "nothing":
                    await self.take_money(tenant, student, amount)

    async def give_coins(self) -> None:
        """Now and then: for good work, and some of them are spent."""
        async with self.work() as tenant:
            students = (await tenant.session.exec(select(Student))).all()
            lucky = random.sample(students, min(5, len(students)))
            gift = GiveInput(
                student_ids=[student.id for student in lucky],
                amount=random.choice([10, 20, 50]),
                reason=random.choice(["Testda eng yaxshi natija", "Faol qatnashdi"]),
            )
            await give(tenant, gift)
            shelf = await get_shelf(tenant.session)
            for student in random.sample(students, min(4, len(students))):
                coins = await get_coins(tenant.session, student.id)
                prizes = [prize for prize in shelf if prize.price <= coins]
                if not prizes:
                    continue
                prize = random.choice(prizes)
                row = await order(tenant.session, student, prize.id)
                if random.random() < 0.7:
                    await close(tenant.session, row.id, OrderStatus.GIVEN, tenant.id)
                await save(tenant.session)

    async def pay_bills(self) -> None:
        async with self.work() as tenant:
            # The cash of the last month is taken to the bank.
            for row in (await get_summary(tenant, [], None))["balances"]:
                if row["method"] != "transfer" and row["amount"] > 0:
                    place = {"branch_id": row["branch_id"], "method": row["method"]}
                    bank = {"branch_id": self.branches[0].id, "method": "transfer"}
                    move = TransferInput(
                        source=place, target=bank, amount=row["amount"]
                    )
                    await transfer(tenant, move)
            for template in (await tenant.session.exec(select(ExpenseTemplate))).all():
                bill = CashEntryInput(
                    branch_id=template.branch_id,
                    category=template.category,
                    amount=template.amount,
                    method="transfer",
                    expense_template_id=template.id,
                )
                await create_entry(tenant, bill)
            advert = CashEntryInput(
                branch_id=self.branches[0].id,
                category="marketing",
                amount=Decimal(random.randint(8, 14) * 100_000),
                method="transfer",
                description="Instagram va Telegram reklamasi",
            )
            await create_entry(tenant, advert)
            lines = [
                {"category": category, "amount": Decimal(amount)}
                for category, amount in PLAN.items()
            ]
            plan = BudgetInput(month=clock.today(), lines=lines)
            await set_plan(tenant, plan)
            month = clock.month_of(clock.month_of(clock.today()) - clock.DAY)
            await count_month(tenant, month)
            statement = select(Payroll.id).where(Payroll.period == month)
            money = PayInput(branch_id=self.branches[0].id, method="transfer")
            for payroll_id in (await tenant.session.exec(statement)).all():
                await approve(tenant, payroll_id)
                await pay(tenant, payroll_id, money)

    async def receive_lead(self) -> None:
        campaign = random.choice([None, *self.campaigns])
        source = campaign.source if campaign else random.choice(list(LeadSource))
        async with self.work() as tenant:
            data = LeadInput(
                name=fake.name(),
                phone_number=next(phones),
                source=source,
                campaign_id=campaign.id if campaign else None,
                branch_id=random.choice(self.branches).id,
                course_id=random.choice(self.courses).id,
                assigned_to_id=self.staff[f"{self.login}-marketing"],
            )
            lead = await create_lead(tenant, data)
            for stage in (await get_stages(tenant))[1:]:
                if random.random() < 0.35:
                    await self.call_back(tenant, lead)
                    break
                if stage.kind is LeadStageKind.OPEN and random.random() < 0.4:
                    await invite(tenant, lead)
                if stage.kind is LeadStageKind.WON:
                    await self.sign_up(tenant, lead)
                    break
                lost = stage.kind is LeadStageKind.LOST
                reason = random.choice(list(LostReason)) if lost else None
                move = MoveInput(stage_id=stage.id, lost_reason=reason)
                await move_lead(tenant, lead.id, move)

    async def call_back(self, tenant: Tenant, lead: Lead) -> None:
        due_at = clock.at(clock.today() + clock.DAY, time(random.randint(10, 17)))
        kind = random.choice(["call", "message", "meeting"])
        task = await create_task(tenant, lead, TaskInput(kind=kind, due_at=due_at))
        if random.random() < 0.8:
            done = TaskUpdate(is_done=True, result="Gaplashildi")
            await update_task(tenant, task, done)

    async def sign_up(self, tenant: Tenant, lead: Lead) -> None:
        """Some begin at once, the others wait for a place in a group."""
        student = StudentInput(
            **person(), phone_number=lead.phone_number, branch_id=lead.branch_id
        )
        await convert_lead(tenant, lead.id, ConvertInput(student=student))
        await tenant.session.refresh(lead)
        if random.random() < 0.6:
            student = await tenant.session.get_one(Student, lead.student_id)
            group = await join(tenant, student, self.groups)
            if group is not None:
                return await self.take_money(tenant, student, group.price)
        waiting = WaitlistInput(student_id=lead.student_id, course_id=lead.course_id)
        await add_waiting(tenant, waiting)


async def main() -> None:
    random.seed(1)
    Faker.seed(1)
    async with AsyncSessionLocal() as session:
        if (await session.exec(select(Centre.id).limit(1))).first():
            raise SystemExit("The database is not empty. Nothing was changed.")

    real_time = clock._system_time
    first = clock.today() - timedelta(days=DAYS)
    travel(first)
    big, small = Demo("Demo Akademiya", "demo"), Demo("Kichik markaz", "kichik")
    for centre, groups in ((big, 12), (small, 3)):
        await centre.open()
        await centre.start_groups(groups)

    for offset in range(DAYS):
        day = first + timedelta(days=offset)
        print(f"\r{day}", end="", flush=True)
        for centre in (big, small):
            travel(day, time(0, 10))
            await centre.plan()
            travel(day, time(10))
            if day.day in PAY_DAYS:
                await centre.collect_payments()
            if day.day == 5:
                await centre.pay_bills()
            if centre is big or day.day % 4 == 0:
                await centre.receive_lead()
            travel(day, time(19))
            await centre.teach()
            if centre is big and day.day % 3 == 0:
                await centre.give_coins()
            if day.day == 12:
                await centre.examine()
            if day.weekday() in (1, 5):
                async with centre.work() as tenant:
                    await get_tired(tenant, centre.tired)

    clock._system_time = real_time
    for centre in (big, small):
        await centre.plan()  # today's attendance is left for you to try
        async with centre.work() as tenant:
            await give_certificates(tenant, centre.groups[0])
            teachers = [id for login, id in centre.staff.items() if "ustoz" in login]
            await look_after_staff(tenant, teachers)
            await visit_lessons(tenant, teachers)
            await hire(tenant)
            await talk(tenant)
            if centre is big:  # the small one shows an empty map
                await divide_debts(tenant)
                await send_homes(tenant, centre.branches)
                await publish_site(tenant)
                desks = {"101": "admin", "102": "menejer", "103": "marketing"}
                numbers = {
                    extension: centre.staff[f"{centre.login}-{name}"]
                    for extension, name in desks.items()
                }
                await connect_telephone(tenant, numbers)
                write_to_each_other(tenant, centre.login, centre.staff)
            await check_risks(tenant.session, tenant.centre.id)
            await save(tenant.session)
    await make_up_the_others()
    await engine.dispose()

    print(f"\n\nThe password of every account is '{PASSWORD}':")
    for centre in (big, small):
        print(f"  {centre.name}: {', '.join(centre.staff)}")


if __name__ == "__main__":
    asyncio.run(main())
