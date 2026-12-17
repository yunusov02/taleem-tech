"""Finds out what has to be said, and to whom.

Runs every minute for each centre. Nothing in the rest of the code has to remember to
send a message: the reason for it is in the database (somebody is marked absent, a
lesson is not where the schedule puts it), and what has already been said is there too.
So a mark that is corrected within a few minutes never reaches a parent.
"""

import uuid
from collections.abc import Iterable
from dataclasses import dataclass

from sqlalchemy import and_, or_
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import joinedload
from sqlmodel import func, select
from sqlmodel.ext.asyncio.session import AsyncSession

from apps import clock
from apps.auth.models import Membership, MembershipRole, Role
from apps.centre.service import get_settings
from apps.crud import one_at_a_time
from apps.door.models import Arrival
from apps.enrollment.freezing import frozen_on
from apps.enrollment.models import Enrollment, Freeze
from apps.group.models import Group
from apps.instalments.state import read_plans
from apps.lessons.models import Lesson, LessonAttendance
from apps.marketing.models import Lead, LeadTask
from apps.messaging.basis import (
    A_DAY,
    EVENING,
    GRACE,
    NEWS,
    REMIND_AT,
    REMIND_DAYS,
    REPORT_AT,
    REPORT_WITHIN,
    when,
)
from apps.messaging.models import Message, MessageRule
from apps.messaging.report import write_report
from apps.messaging.staff_news import StaffNews
from apps.messaging.templates import say_day, say_money
from apps.payments.billing import balance_of
from apps.payments.models import LedgerEntry
from apps.student.models import Guardian, Student, StudentGuardian
from apps.types import (
    AttendanceStatus,
    EnrollmentStatus,
    FreezeReason,
    LeadTaskKind,
    LessonStatus,
    MessageKind,
    RoleCode,
    StudentStatus,
)
from apps.users.models import User


@dataclass(frozen=True)
class Contact:
    """A student and who answers for them."""

    name: str
    branch_id: uuid.UUID
    own: str | None
    guardian: str | None


# Lessons that are moved or cancelled, leave that is asked for or answered, a part of a
# debt that has to be paid or has not been.
PAIRS = (MessageKind.LESSON_MOVED, MessageKind.LEAVE_ASKED, MessageKind.INSTALMENT)


class Collector(StaffNews):
    """All new messages of one centre. The session is bound to it."""

    async def collect(self) -> int:
        """Puts them into the queue. The caller commits."""
        await one_at_a_time(self.session, "messages")
        self._rules = await get_rules(self.session)
        for kind, find in (
            (MessageKind.ARRIVED, self._arrivals),
            (MessageKind.ABSENCE, self._absences),
            (MessageKind.LESSON_MOVED, self._lessons),
            (MessageKind.TRIAL, self._trials),
            (MessageKind.DEBT, self._debts),
            (MessageKind.INSTALMENT, self._instalments),
            (MessageKind.FROZEN, self._frozen),
            (MessageKind.UNMARKED, self._unmarked),
            (MessageKind.NEW_LEAD, self._new_leads),
            (MessageKind.MISSED_CALL, self._missed_calls),
            (MessageKind.NEW_CANDIDATE, self._new_candidates),
            (MessageKind.DOCUMENT_ENDS, self._documents),
            (MessageKind.LEAVE_ASKED, self._leaves),
            (MessageKind.CHAT, self._chats),
            (MessageKind.DAILY_REPORT, self._reports),
        ):
            # Two kinds are looked for together: either of them may be on.
            if self._rules[kind].is_enabled or kind in PAIRS:
                await find()
        if self._rows:
            rows = [Message(**row).model_dump() for row in self._rows.values()]
            await self.session.exec(
                insert(Message).values(rows).on_conflict_do_nothing()
            )
        return len(self._rows)

    async def _contacts(
        self, student_ids: Iterable[uuid.UUID]
    ) -> dict[uuid.UUID, Contact]:
        statement = (
            select(Student, Guardian.phone_number)
            .outerjoin(StudentGuardian, StudentGuardian.student_id == Student.id)
            .outerjoin(
                Guardian,
                and_(
                    Guardian.id == StudentGuardian.guardian_id,
                    Guardian.deleted_at.is_(None),
                ),
            )
            .where(Student.id.in_(set(student_ids)))
            .order_by(StudentGuardian.is_primary.desc(), Guardian.created_at)
        )
        contacts: dict[uuid.UUID, Contact] = {}
        for student, guardian in await self.session.exec(statement):
            contacts.setdefault(
                student.id,
                Contact(
                    student.name, student.branch_id, student.phone_number, guardian
                ),
            )
        return contacts

    # --- somebody has come ---

    async def _arrivals(self) -> None:
        """Seen by the screen at the entrance. Old news interests nobody."""
        told = select(Message.id).where(
            Message.kind == MessageKind.ARRIVED,
            Message.lesson_id == Arrival.lesson_id,
            Message.student_id == Arrival.student_id,
        )
        statement = (
            select(Arrival, Lesson, Group.name)
            .join(Lesson, Lesson.id == Arrival.lesson_id)
            .join(Group, Group.id == Lesson.group_id)
            .where(Arrival.created_at >= self.now - NEWS, ~told.exists())
        )
        rows = (await self.session.exec(statement)).all()
        contacts = await self._contacts(row[0].student_id for row in rows)
        for arrival, lesson, group in rows:
            if contact := contacts.get(arrival.student_id):
                came_at = clock.local_time(arrival.created_at)
                self._add(
                    MessageKind.ARRIVED,
                    f"arrived:{lesson.id}:{arrival.student_id}",
                    [contact.guardian],
                    {
                        "student": contact.name,
                        "group": group,
                        "time": f"{came_at:%H:%M}",
                    },
                    expires_at=arrival.created_at + NEWS,
                    branch_id=contact.branch_id,
                    student_id=arrival.student_id,
                    lesson_id=lesson.id,
                )

    # --- somebody did not come ---

    async def _absences(self) -> None:
        told = select(Message.id).where(
            Message.kind == MessageKind.ABSENCE,
            Message.lesson_id == LessonAttendance.lesson_id,
            Message.student_id == LessonAttendance.student_id,
        )
        marked_at = func.coalesce(
            LessonAttendance.updated_at, LessonAttendance.created_at
        )
        statement = (
            select(LessonAttendance.student_id, Lesson, Group.name)
            .join(Lesson, Lesson.id == LessonAttendance.lesson_id)
            .join(Group, Group.id == Lesson.group_id)
            .where(
                LessonAttendance.status == AttendanceStatus.ABSENT,
                marked_at <= self.now - GRACE,
                Lesson.starts_at >= self.now - A_DAY,
                Lesson.status == LessonStatus.HELD,
                Lesson.deleted_at.is_(None),
                ~told.exists(),
            )
        )
        rows = (await self.session.exec(statement)).all()
        contacts = await self._contacts(row[0] for row in rows) if rows else {}
        for student_id, lesson, group in rows:
            if contact := contacts.get(student_id):
                self._add(
                    MessageKind.ABSENCE,
                    f"absence:{lesson.id}:{student_id}",
                    # Grown-up students know themselves where they were.
                    [contact.guardian],
                    {"student": contact.name, "group": group, **when(lesson)},
                    expires_at=lesson.starts_at + 1.5 * A_DAY,
                    branch_id=contact.branch_id,
                    student_id=student_id,
                    lesson_id=lesson.id,
                )

    # --- a lesson is not where it used to be ---

    async def _lessons(self) -> None:
        """The last thing that was said about a lesson must be true.

        So a lesson that is moved back, or held after all, is a new message too.
        """
        changes = (MessageKind.LESSON_MOVED, MessageKind.LESSON_CANCELLED)
        told = select(Message.id).where(
            Message.lesson_id == Lesson.id, Message.kind.in_(changes)
        )
        statement = (
            select(Lesson)
            .where(
                Lesson.starts_at > self.now,
                Lesson.updated_at <= self.now - GRACE,
                or_(
                    Lesson.starts_at != Lesson.scheduled_for,
                    # Holidays are announced to everybody in another way.
                    and_(
                        Lesson.status == LessonStatus.CANCELLED,
                        Lesson.holiday_id.is_(None),
                    ),
                    told.exists(),
                ),
            )
            .options(joinedload(Lesson.group))
        )
        lessons = (await self.session.exec(statement)).all()
        if not lessons:
            return
        said = select(Message.lesson_id, Message.key).where(
            Message.lesson_id.in_([lesson.id for lesson in lessons]),
            Message.kind.in_(changes),
        )
        history: dict[uuid.UUID, list[str]] = {}
        for lesson_id, key in await self.session.exec(
            said.group_by(Message.lesson_id, Message.key).order_by(
                func.min(Message.created_at)
            )
        ):
            history.setdefault(lesson_id, []).append(key)

        for lesson in lessons:
            is_cancelled = lesson.status is LessonStatus.CANCELLED
            state = "off" if is_cancelled else f"{lesson.starts_at.timestamp():.0f}"
            before = history.get(lesson.id, [])
            if before and before[-1].endswith(f":{state}"):
                continue
            await self._tell_group(
                lesson,
                (
                    MessageKind.LESSON_CANCELLED
                    if is_cancelled
                    else MessageKind.LESSON_MOVED
                ),
                f"lesson:{lesson.id}:{len(before)}:{state}",
            )

    async def _tell_group(self, lesson: Lesson, kind: MessageKind, key: str) -> None:
        day = clock.local_date(lesson.starts_at)
        statement = select(Enrollment.student_id).where(
            Enrollment.group_id == lesson.group_id,
            ~frozen_on(day),
            Enrollment.joined_on <= day,
            or_(Enrollment.left_on.is_(None), Enrollment.left_on >= day),
        )
        students = (await self.session.exec(statement)).all()
        about = {
            "expires_at": lesson.starts_at,
            "lesson_id": lesson.id,
        }
        values = {"group": lesson.group.name, **when(lesson)}
        for student_id, contact in (await self._contacts(students)).items():
            self._add(
                kind,
                key,
                [contact.guardian, contact.own],
                {"student": contact.name, **values},
                branch_id=contact.branch_id,
                student_id=student_id,
                **about,
            )
        if kind is MessageKind.LESSON_CANCELLED:
            # Guests of a trial lesson. If it only moves, their reminder moves too.
            guests = (
                select(Lead)
                .join(LeadTask, LeadTask.lead_id == Lead.id)
                .where(LeadTask.lesson_id == lesson.id, LeadTask.done_at.is_(None))
            )
            for lead in await self.session.exec(guests):
                self._add(
                    kind,
                    key,
                    [lead.phone_number],
                    {"student": lead.name or "", **values},
                    branch_id=lead.branch_id,
                    lead_id=lead.id,
                    **about,
                )

    # --- a trial lesson is near ---

    async def _trials(self) -> None:
        statement = (
            select(LeadTask, Lead, Lesson)
            .join(Lead, Lead.id == LeadTask.lead_id)
            .join(Lesson, Lesson.id == LeadTask.lesson_id)
            .where(
                LeadTask.kind == LeadTaskKind.TRIAL,
                LeadTask.done_at.is_(None),
                LeadTask.due_at > self.now,
                LeadTask.due_at <= self.now + A_DAY,
                Lead.deleted_at.is_(None),
                Lesson.deleted_at.is_(None),
                Lesson.status != LessonStatus.CANCELLED,
            )
            .options(joinedload(Lesson.group))
        )
        for task, lead, lesson in await self.session.exec(statement):
            self._add(
                MessageKind.TRIAL,
                f"trial:{task.id}:{lesson.starts_at.timestamp():.0f}",
                [lead.phone_number],
                {
                    "name": lead.name or "",
                    "group": lesson.group.name,
                    **when(lesson),
                },
                expires_at=lesson.starts_at,
                branch_id=lead.branch_id,
                lead_id=lead.id,
                lesson_id=lesson.id,
            )

    # --- it is time to pay ---

    async def _debts(self) -> None:
        """Once a month, on the day that the centre has chosen."""
        rules = await get_settings(self.session)
        month = clock.month_of(self.today)
        first = clock.at(month.replace(day=rules.payment_due_day), REMIND_AT)
        if not first <= self.now < first + REMIND_DAYS:
            return
        told = select(Message.student_id).where(
            Message.kind == MessageKind.DEBT,
            Message.created_at >= clock.at(month),
            Message.student_id.is_not(None),
        )
        statement = (
            select(LedgerEntry.student_id, func.sum(LedgerEntry.amount))
            .join(Student, Student.id == LedgerEntry.student_id)
            .where(
                LedgerEntry.student_id.not_in(told),
                # Old debts of those who have left are asked for by people.
                Student.status.in_((StudentStatus.ACTIVE, StudentStatus.FROZEN)),
            )
            .group_by(LedgerEntry.student_id)
            .having(func.sum(LedgerEntry.amount) < 0)
        )
        debts = dict((await self.session.exec(statement)).all())
        # What is agreed for a later day is not asked for now.
        plans = await read_plans(self.session, debts) if debts else {}
        for student_id, plan in plans.items():
            debts[student_id] = -plan.asked(clock.local_date(first))
        debts = {student_id: debt for student_id, debt in debts.items() if debt < 0}
        contacts = await self._contacts(debts) if debts else {}
        for student_id, contact in contacts.items():
            self._add(
                MessageKind.DEBT,
                f"debt:{student_id}:{month:%Y-%m}",
                [contact.guardian or contact.own],
                {"student": contact.name, "amount": say_money(-debts[student_id])},
                expires_at=first + REMIND_DAYS,
                branch_id=contact.branch_id,
                student_id=student_id,
            )

    async def _instalments(self) -> None:
        """The day before, and once more when the day is over without the money."""
        news = []
        for student_id, plan in (await read_plans(self.session)).items():
            for due in plan.parts:
                if not due.left:
                    continue
                before = clock.at(due.due_on - clock.DAY, REMIND_AT)
                after = clock.at(due.due_on + clock.DAY, REMIND_AT)
                # Whoever has agreed on it today does not have to be reminded.
                if plan.plan.created_at < before <= self.now < after - A_DAY:
                    until = clock.at(due.due_on, EVENING)
                    news.append((MessageKind.INSTALMENT, student_id, plan, due, until))
                elif after <= self.now < after + REMIND_DAYS:
                    until = after + REMIND_DAYS
                    late = MessageKind.INSTALMENT_LATE
                    news.append((late, student_id, plan, due, until))
        contacts = await self._contacts(row[1] for row in news) if news else {}
        for kind, student_id, plan, due, until in news:
            if contact := contacts.get(student_id):
                self._add(
                    kind,
                    f"{kind.value}:{plan.plan.id}:{due.due_on}",
                    [contact.guardian or contact.own],
                    {
                        "student": contact.name,
                        "day": say_day(due.due_on),
                        "amount": say_money(due.left),
                    },
                    expires_at=until,
                    branch_id=contact.branch_id,
                    student_id=student_id,
                )

    async def _frozen(self) -> None:
        """Places that were closed for a debt. Those who have paid since are not told."""
        statement = (
            select(Freeze.id, Enrollment.student_id, balance_of(Enrollment.student_id))
            .join(Enrollment, Enrollment.id == Freeze.enrollment_id)
            .where(
                Freeze.reason == FreezeReason.DEBT,
                Freeze.starts_on == self.today,
                Enrollment.status == EnrollmentStatus.FROZEN,
            )
        )
        rows = (await self.session.exec(statement)).all()
        contacts = await self._contacts({student_id for _, student_id, _ in rows})
        for _, student_id, balance in rows:
            contact = contacts[student_id]
            self._add(
                MessageKind.FROZEN,
                f"frozen:{student_id}:{self.today}",  # once, however many groups
                [contact.guardian or contact.own],
                {"student": contact.name, "amount": say_money(-balance)},
                expires_at=clock.at(self.today + clock.DAY, EVENING),
                branch_id=contact.branch_id,
                student_id=student_id,
            )

    # --- the day is over ---

    async def _reports(self) -> None:
        first = clock.at(self.today, REPORT_AT)
        key = f"report:{self.today}"
        told = select(Message.id).where(Message.key == key).limit(1)
        if not first <= self.now < first + REPORT_WITHIN:
            return
        if (await self.session.exec(told)).first():
            return
        directors = (
            select(Membership.id, User.phone_number)
            .join(User, User.id == Membership.user_id)
            .join(MembershipRole, MembershipRole.membership_id == Membership.id)
            .join(Role, Role.id == MembershipRole.role_id)
            .where(Role.code == RoleCode.CEO, Membership.is_active, User.is_active)
        )
        for membership_id, phone in (await self.session.exec(directors)).all():
            if report := await write_report(membership_id):
                self._add(
                    MessageKind.DAILY_REPORT,
                    key,
                    [phone],
                    {"report": report},
                    expires_at=first + 3 * REPORT_WITHIN,
                )


async def get_rules(session: AsyncSession) -> dict[MessageKind, MessageRule]:
    """What the centre has chosen, and for the rest what is usual.

    Telegram is free and only reaches those who have opened the bot themselves, so
    messages are on from the beginning. SMS has to be allowed.
    """
    rows = {row.kind: row for row in (await session.exec(select(MessageRule))).all()}
    return {
        kind: rows.get(kind) or MessageRule(kind=kind, is_enabled=True, use_sms=False)
        for kind in MessageKind
    }
