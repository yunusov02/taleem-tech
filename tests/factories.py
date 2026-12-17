"""Builds one complete centre: every table that the API exposes has a row."""

from dataclasses import dataclass, field
from datetime import date, time
from decimal import Decimal
from uuid import uuid4

from sqlmodel import select

from apps import clock
from apps.analytics.models import StudentContact
from apps.assistant.models import (
    AssistantCall,
    AssistantChat,
    AssistantConnection,
    AssistantTurn,
)
from apps.auth.models import Membership, MembershipRole, Role
from apps.auth.security import hash_password
from apps.branch.models import Branch
from apps.calls.models import PhoneCall, PhoneLine
from apps.centre.models import CustomField
from apps.centre.schemas import CentreInput, Owner
from apps.centre.service import create_centre
from apps.chat.models import Chat, ChatMember, ChatMessage, ChatPicture
from apps.coins.models import Prize, PrizeOrder
from apps.course.models import Course, Curriculum
from apps.db.session import AsyncSessionLocal, Scope, enter_centre
from apps.documents.models import Contract
from apps.enrollment.models import Discount, DiscountRule, Enrollment
from apps.finance.models import (
    CashEntry,
    CashShift,
    ExpenseTemplate,
    Payroll,
    PayrollLine,
)
from apps.group.models import Group, GroupTeacher, GroupTime, WaitlistEntry
from apps.hiring.models import Candidate, Vacancy
from apps.homes.models import StudentHome
from apps.hr.models import SalaryRule, StaffAttendance
from apps.lessons.models import Holiday, Lesson
from apps.marketing.models import (
    Campaign,
    Lead,
    LeadStage,
    LeadStageChange,
    LeadTask,
)
from apps.online.models import OnlinePayment, PaymentProvider
from apps.open.models import ApiKey, Webhook, WebhookDelivery
from apps.payments.models import LedgerEntry, Payment
from apps.room.models import Room
from apps.student.models import Guardian, Student, StudentGuardian
from apps.study.models import Certificate, Exam, ExamResult, Homework, Material
from apps.types import RoleCode
from apps.users.models import User
from apps.work.models import KpiGoal, Observation, StaffDocument, StaffLeave

# bcrypt is slow on purpose, so one hash is shared by all test users.
PASSWORD_HASH = hash_password("password")


@dataclass
class World:
    name: str
    centre_id: str = ""
    staff: dict[RoleCode, str] = field(default_factory=dict)  # membership ids
    roles: dict[RoleCode, str] = field(default_factory=dict)
    stages: list[str] = field(default_factory=list)
    ids: dict[str, str] = field(default_factory=dict)  # path parameter -> id
    other_branch: str = ""
    free_student: str = ""  # in no group


async def build_centre(name: str, number: int) -> World:
    w = World(name)
    async with AsyncSessionLocal() as session:
        owner = Owner(
            first_name="Ceo",
            last_name=name.capitalize(),
            phone_number=f"+99890{number}000000",
            username=f"{name}-ceo",
            password="password",
        )
        centre, ceo = await create_centre(session, CentreInput(name=name), owner)
        await session.commit()
        await enter_centre(session, Scope(centre.id, ceo.id))

        async def add(row):
            session.add(row)
            await session.flush()
            return row

        roles = {role.code: role for role in (await session.exec(select(Role))).all()}
        staff = {RoleCode.CEO: ceo}
        for index, code in enumerate(RoleCode):
            if code is RoleCode.CEO:
                continue
            user = await add(
                User(
                    first_name=code.value.capitalize(),
                    last_name=name.capitalize(),
                    phone_number=f"+99890{number}00000{index}",
                    username=f"{name}-{code.value}",
                    password_hash=PASSWORD_HASH,
                )
            )
            staff[code] = await add(
                Membership(user_id=user.id, hired_on=date(2026, 1, 1))
            )
            await add(
                MembershipRole(membership_id=staff[code].id, role_id=roles[code].id)
            )
        teacher = staff[RoleCode.TEACHER]

        branch = await add(
            Branch(name="Main", manager_id=ceo.id, latitude=41.31, longitude=69.25)
        )
        other_branch = await add(Branch(name="Second"))
        room = await add(Room(name="Room 1", capacity=12, branch_id=branch.id))
        course = await add(Course(name="English", price=Decimal(600_000)))
        student = await add(
            Student(
                first_name="Ali",
                last_name="Valiyev",
                phone_number="+998901112233",
                branch_id=branch.id,
            )
        )
        free = await add(
            Student(first_name="Vali", last_name="Aliyev", branch_id=branch.id)
        )
        await add(
            StudentContact(
                student_id=student.id,
                note="Kasal bo'lgan",
                quiet_until=date(2026, 12, 1),
                created_by_id=ceo.id,
            )
        )
        await add(
            StudentHome(
                student_id=student.id,
                latitude=41.35,
                longitude=69.25,
                agreed_by="Valijon",
                agreed_as="guardian",
            )
        )
        guardian = await add(
            Guardian(full_name="Valijon", phone_number="+998907778899")
        )
        await add(StudentGuardian(student_id=student.id, guardian_id=guardian.id))

        group = await add(
            Group(
                name="Group A",
                course_id=course.id,
                branch_id=branch.id,
                price=Decimal(600_000),
                started_on=date(2026, 9, 1),
            )
        )
        await add(
            GroupTeacher(
                group_id=group.id,
                membership_id=teacher.id,
                valid_from=date(2026, 9, 1),
            )
        )
        times = [
            await add(
                GroupTime(
                    group_id=group.id,
                    room_id=room.id,
                    weekday=weekday,
                    start_time=time(9),
                    end_time=time(10, 30),
                )
            )
            for weekday in ("monday", "wednesday", "friday")
        ]
        enrollment = await add(
            Enrollment(
                student_id=student.id, group_id=group.id, joined_on=date(2026, 9, 1)
            )
        )
        discount = await add(
            Discount(
                enrollment_id=enrollment.id,
                kind="percent",
                value=Decimal(10),
                valid_from=date(2026, 1, 1),
                valid_to=date(2026, 6, 1),
            )
        )
        discount_rule = await add(
            DiscountRule(
                reason="promo",
                name="Bahor",
                code="BAHOR",
                kind="percent",
                value=Decimal(5),
                is_active=False,
            )
        )
        contract = await add(
            Contract(
                number=1,
                student_id=student.id,
                enrollment_id=enrollment.id,
                text="# Shartnoma",
            )
        )
        lesson = await add(
            Lesson(
                group_id=group.id,
                starts_at=clock.at(date(2026, 12, 2), time(9)),
                ends_at=clock.at(date(2026, 12, 2), time(10, 30)),
                scheduled_for=clock.at(date(2026, 12, 2), time(9)),
                teacher_id=teacher.id,
            )
        )
        shift = await add(
            CashShift(branch_id=branch.id, cashier_id=staff[RoleCode.ADMIN].id)
        )
        payment = await add(
            Payment(
                student_id=free.id,
                branch_id=branch.id,
                amount=Decimal(100_000),
                method="cash",
                created_by_id=ceo.id,
            )
        )
        common = dict(branch_id=branch.id, amount=payment.amount, payment_id=payment.id)
        entry = await add(LedgerEntry(**common, student_id=free.id, kind="payment"))
        await add(CashEntry(**common, method="cash", category="student_payment"))
        expense = await add(
            CashEntry(
                branch_id=branch.id,
                amount=Decimal(-5_000),
                method="cash",
                category="rent",
            )
        )
        provider = await add(
            PaymentProvider(kind="uzum", service_id="1", login="uzum", secret="secret")
        )
        await add(
            OnlinePayment(
                provider_id=provider.id,
                student_id=student.id,
                external_id=f"begun-{name}",
                amount=Decimal(50_000),
                external_time=clock.now(),
            )
        )
        await add(
            PhoneLine(
                domain=f"{name}.onpbx.ru", secret="secret", hook_key=f"hook-{name}"
            )
        )
        phone_call = await add(
            PhoneCall(
                external_id=f"call-{name}",
                direction="in",
                state="missed",
                phone_number="+998907778899",
                branch_id=branch.id,
                started_at=clock.now(),
                needs_call_back=True,
            )
        )
        template = await add(
            ExpenseTemplate(
                branch_id=branch.id, name="Rent", amount=Decimal(5_000), category="rent"
            )
        )
        payroll = Payroll(membership_id=teacher.id, period=date(2026, 11, 1))
        payroll.lines = [PayrollLine(kind="base", amount=Decimal(1_000_000))]
        await add(payroll)
        rule = await add(
            SalaryRule(membership_id=teacher.id, kind="percent", value=Decimal(40))
        )
        await add(
            StaffAttendance(
                membership_id=teacher.id, day=date(2026, 12, 15), status="present"
            )
        )
        stages = (
            await session.exec(select(LeadStage).order_by(LeadStage.position))
        ).all()
        lead = await add(
            Lead(
                name="Lead",
                phone_number="+998901112233",
                created_by_id=staff[RoleCode.MANAGER].id,
                branch_id=branch.id,
                stage_id=stages[0].id,
            )
        )
        await add(LeadStageChange(lead_id=lead.id, to_stage_id=stages[0].id))
        campaign = await add(
            Campaign(
                name="Instagram",
                code=f"code-{name}",
                branch_id=branch.id,
                source="instagram",
            )
        )
        waiting = await add(WaitlistEntry(student_id=free.id, course_id=course.id))
        topic = await add(Curriculum(course_id=course.id, position=1, name="Alphabet"))
        await add(Homework(lesson_id=lesson.id, text="12-mashq"))
        exam = await add(
            Exam(
                group_id=group.id,
                name="Oraliq",
                kind="points",
                max_score=Decimal(100),
                held_on=date(2026, 12, 4),
            )
        )
        await add(
            ExamResult(
                exam_id=exam.id,
                student_id=student.id,
                parts={"score": "80"},
                score=Decimal(80),
            )
        )
        material = await add(
            Material(
                course_id=course.id,
                group_id=group.id,
                topic_id=topic.id,
                name="Kitob",
                link="https://example.com/book.pdf",
            )
        )
        certificate = await add(
            Certificate(
                number=1,
                student_id=student.id,
                group_id=group.id,
                student_name="Ali Valiyev",
                course_name="English",
            )
        )
        task = await add(
            LeadTask(
                lead_id=lead.id,
                assigned_to_id=staff[RoleCode.MARKETING].id,
                kind="call",
                due_at=clock.at(date(2026, 12, 16), time(15)),
            )
        )
        holiday = await add(
            Holiday(
                name="Yangi yil", starts_on=date(2027, 1, 1), ends_on=date(2027, 1, 2)
            )
        )
        prize = await add(Prize(name="Ruchka", price=20, stock=5))
        order = await add(
            PrizeOrder(
                student_id=student.id, prize_id=prize.id, name="Ruchka", price=20
            )
        )
        vacancy = await add(
            Vacancy(title="Teacher", code=f"job-{name}", branch_id=branch.id)
        )
        candidate = await add(
            Candidate(
                name="Nodira",
                phone_number="+998905556677",
                vacancy_id=vacancy.id,
                created_by_id=staff[RoleCode.HR].id,
            )
        )
        document = await add(
            StaffDocument(
                membership_id=teacher.id,
                name="Medical book",
                expires_on=date(2027, 6, 1),
            )
        )
        leave = await add(
            StaffLeave(
                membership_id=teacher.id,
                kind="vacation",
                starts_on=date(2026, 11, 2),
                ends_on=date(2026, 11, 6),
                status="approved",
            )
        )
        observation = await add(
            Observation(
                lesson_id=lesson.id,
                membership_id=teacher.id,
                observer_id=staff[RoleCode.HR].id,
                scores=dict.fromkeys(
                    (
                        "preparation",
                        "explanation",
                        "engagement",
                        "atmosphere",
                        "timing",
                        "result",
                    ),
                    4,
                ),
                average=Decimal(4),
            )
        )
        await add(KpiGoal(metric="attendance", value=Decimal(85)))
        chat = await add(
            AssistantChat(membership_id=staff[RoleCode.CEO].id, title="Qarzlar")
        )
        await add(AssistantTurn(chat_id=chat.id, question="Kim qarzdor?", answer="Ali"))
        connection = await add(
            AssistantConnection(
                membership_id=staff[RoleCode.MANAGER].id,
                client_id="https://program.example/about.json",
                name="Claude",
                site="program.example",
                refresh_hash="0" * 64,
            )
        )
        await add(
            AssistantCall(
                membership_id=staff[RoleCode.MANAGER].id,
                connection_id=connection.id,
                source="mcp",
                tool="today",
                milliseconds=5,
            )
        )
        api_key = await add(
            ApiKey(
                name="Sayt",
                starts_with="tizm_Ab3dE",
                key_hash=uuid4().hex * 2,
                permissions=["students.read"],
                created_by_id=staff[RoleCode.CEO].id,
            )
        )
        # Nothing is sent from tests: it listens to nothing that they do.
        hook = await add(
            Webhook(
                url="https://program.example/news",
                events=[],
                secret="whsec_secret",
                created_by_id=staff[RoleCode.CEO].id,
            )
        )
        delivery = await add(
            WebhookDelivery(webhook_id=hook.id, event="ping", state="delivered")
        )
        conversation = await add(Chat(name="Ustozlar", last_number=1))
        for code in (RoleCode.CEO, RoleCode.MANAGER):
            await add(
                ChatMember(
                    chat_id=conversation.id,
                    membership_id=staff[code].id,
                    is_admin=code is RoleCode.CEO,
                    read_number=1,
                )
            )
        chat_picture = await add(
            ChatPicture(chat_id=conversation.id, media_type="image/png", content=b"1")
        )
        chat_message = await add(
            ChatMessage(
                chat_id=conversation.id,
                number=1,
                author_id=staff[RoleCode.CEO].id,
                text="Salom",
                picture_id=chat_picture.id,
            )
        )
        custom_field = await add(
            CustomField(entity="student", key="school", label="Maktab", type="text")
        )
        await session.commit()

    w.centre_id = str(centre.id)
    w.staff = {code: str(member.id) for code, member in staff.items()}
    w.roles = {code: str(role.id) for code, role in roles.items()}
    w.stages = [str(stage.id) for stage in stages]
    w.other_branch = str(other_branch.id)
    w.free_student = str(free.id)
    w.ids = {
        "branch_id": str(branch.id),
        "room_id": str(room.id),
        "course_id": str(course.id),
        "role_id": str(roles[RoleCode.ADMIN].id),
        "field_id": str(custom_field.id),
        "staff_id": str(teacher.id),
        "salary_rule_id": str(rule.id),
        "student_id": str(student.id),
        "guardian_id": str(guardian.id),
        "group_id": str(group.id),
        "group_time_id": str(times[0].id),
        "enrollment_id": str(enrollment.id),
        "discount_id": str(discount.id),
        "contract_id": str(contract.id),
        "discount_rule_id": str(discount_rule.id),
        "lesson_id": str(lesson.id),
        "holiday_id": str(holiday.id),
        "payment_id": str(payment.id),
        "entry_id": str(entry.id),
        "cash_entry_id": str(expense.id),
        "shift_id": str(shift.id),
        "template_id": str(template.id),
        "provider_id": str(provider.id),
        "call_id": str(phone_call.id),
        "payroll_id": str(payroll.id),
        "line_id": str(payroll.lines[0].id),
        "lead_id": str(lead.id),
        "waitlist_entry_id": str(waiting.id),
        "task_id": str(task.id),
        "campaign_id": str(campaign.id),
        "prize_id": str(prize.id),
        "order_id": str(order.id),
        "exam_id": str(exam.id),
        "material_id": str(material.id),
        "certificate_id": str(certificate.id),
        "vacancy_id": str(vacancy.id),
        "candidate_id": str(candidate.id),
        "document_id": str(document.id),
        "leave_id": str(leave.id),
        "observation_id": str(observation.id),
        "connection_id": str(connection.id),
        "chat_id": str(chat.id),
        "conversation_id": str(conversation.id),
        "chat_message_id": str(chat_message.id),
        "chat_picture_id": str(chat_picture.id),
        "member_id": str(staff[RoleCode.MANAGER].id),
        "api_key_id": str(api_key.id),
        "hook_id": str(hook.id),
        "delivery_id": str(delivery.id),
    }
    return w
