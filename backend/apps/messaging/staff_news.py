"""News for those who work in a centre. They read it in the browser or in Telegram."""

import uuid
from collections.abc import Iterable
from datetime import timedelta

from sqlalchemy import any_, literal, or_
from sqlalchemy.orm import aliased, joinedload
from sqlmodel import func, select

from apps import clock
from apps.auth.models import Membership, MembershipBranch, MembershipRole, Role
from apps.auth.permissions import Permission
from apps.calls.models import PhoneCall
from apps.calls.people import names_of
from apps.chat.models import Chat, ChatMember, ChatMessage
from apps.enrollment.models import Enrollment
from apps.group.models import Group
from apps.hiring.models import Candidate
from apps.lessons.models import Lesson
from apps.lessons.service import is_unmarked
from apps.marketing.models import Campaign, Lead
from apps.messaging.basis import (
    A_DAY,
    EVENING,
    FORGOTTEN,
    FORGOTTEN_WITHIN,
    GRACE,
    IN_TIME,
    MORNING,
    NEWS,
    UNREAD,
    Basis,
    when,
)
from apps.messaging.models import Message
from apps.messaging.templates import say_day
from apps.types import LeadSource, LeaveStatus, MessageKind, RoleCode
from apps.users.models import User
from apps.work.models import StaffDocument, StaffLeave

NEW_PAPER = timedelta(days=14)
Phones = list[tuple[str, list[uuid.UUID]]]


def _in_branch(people: Phones, branch_id: uuid.UUID | None) -> Iterable[str]:
    return [
        phone
        for phone, branches in people
        if branch_id is None or not branches or branch_id in branches
    ]


class StaffNews(Basis):
    async def _unmarked(self) -> None:
        """Nobody has said who came to a lesson: nobody is charged for it."""
        if not MORNING <= clock.local_time(self.now) < EVENING:
            return
        told = select(Message.id).where(
            Message.kind == MessageKind.UNMARKED, Message.lesson_id == Lesson.id
        )
        day = func.date(func.timezone(clock.TIMEZONE.key, Lesson.starts_at))
        expected = select(Enrollment.id).where(
            Enrollment.group_id == Lesson.group_id,
            Enrollment.deleted_at.is_(None),
            Enrollment.joined_on <= day,
            or_(Enrollment.left_on.is_(None), Enrollment.left_on > day),
        )
        statement = (
            select(Lesson, Group, User.phone_number)
            .join(Group, Group.id == Lesson.group_id)
            .join(
                Membership,
                Membership.id
                == func.coalesce(Lesson.substitute_teacher_id, Lesson.teacher_id),
            )
            .join(User, User.id == Membership.user_id)
            .where(
                *is_unmarked(),
                Lesson.ends_at > self.now - FORGOTTEN_WITHIN,
                Lesson.ends_at <= self.now - FORGOTTEN,
                Membership.is_active,
                expected.exists(),
                ~told.exists(),
            )
        )
        for lesson, group, phone in (await self.session.exec(statement)).all():
            self._add(
                MessageKind.UNMARKED,
                f"unmarked:{lesson.id}",
                [phone],
                {"group": group.name, **when(lesson)},
                expires_at=self.now + IN_TIME,
                branch_id=group.branch_id,
                lesson_id=lesson.id,
            )

    async def _new_leads(self) -> None:
        """Somebody has left a number by themselves: it is better to call soon."""
        told = select(Message.id).where(
            Message.kind == MessageKind.NEW_LEAD, Message.lead_id == Lead.id
        )
        statement = (
            select(Lead, Campaign.name)
            .outerjoin(Campaign, Campaign.id == Lead.campaign_id)
            .where(
                Lead.created_by_id.is_(None),
                # Somebody has talked to them already, or see `_missed_calls`.
                Lead.source != LeadSource.PHONE_CALL,
                Lead.created_at > self.now - NEWS,
                ~told.exists(),
            )
        )
        leads = (await self.session.exec(statement)).all()
        if not leads:
            return
        callers = await self._those_who_can(Permission.LEADS_MANAGE)
        for lead, campaign in leads:
            friend = "tanishi tavsiya qilgan" if lead.referred_by_id else "sayt"
            self._add(
                MessageKind.NEW_LEAD,
                f"new_lead:{lead.id}",
                _in_branch(callers, lead.branch_id),
                {
                    "name": lead.name or "ismi yozilmagan",
                    "phone": lead.phone_number,
                    "source": campaign or friend,
                },
                expires_at=self.now + A_DAY,
                branch_id=lead.branch_id,
                lead_id=lead.id,
            )

    async def _missed_calls(self) -> None:
        """Said once for each number, and not if somebody has called back at once."""
        key = func.concat("missed_call:", PhoneCall.id)
        told = select(Message.id).where(Message.key == key)
        statement = (
            select(PhoneCall)
            .where(
                PhoneCall.needs_call_back,
                PhoneCall.ended_at > self.now - NEWS,
                ~told.exists(),
            )
            .order_by(PhoneCall.started_at)
        )
        calls = (await self.session.exec(statement)).all()
        if not calls:
            return
        callers = await self._those_who_can(Permission.CALLS_READ)
        names = await names_of(self.session, {call.phone_number for call in calls})
        for call in calls:
            self._add(
                MessageKind.MISSED_CALL,
                f"missed_call:{call.id}",
                _in_branch(callers, call.branch_id),
                {
                    "name": names.get(call.phone_number, "notanish raqam"),
                    "phone": call.phone_number,
                    "time": f"{clock.local_time(call.started_at):%H:%M}",
                },
                expires_at=self.now + IN_TIME,
                branch_id=call.branch_id,
            )

    async def _new_candidates(self) -> None:
        """Somebody has filled in the form of a vacancy."""
        key = func.concat("new_candidate:", Candidate.id)
        told = select(Message.id).where(Message.key == key)
        statement = (
            select(Candidate)
            .where(
                Candidate.created_by_id.is_(None),
                Candidate.created_at > self.now - NEWS,
                ~told.exists(),
            )
            .options(joinedload(Candidate.vacancy))
        )
        candidates = (await self.session.exec(statement)).all()
        if not candidates:
            return
        managers = await self._those_who_can(Permission.STAFF_MANAGE)
        for candidate in candidates:
            branch_id = candidate.vacancy.branch_id
            self._add(
                MessageKind.NEW_CANDIDATE,
                f"new_candidate:{candidate.id}",
                _in_branch(managers, branch_id),
                {
                    "name": candidate.name,
                    "phone": candidate.phone_number,
                    "vacancy": candidate.vacancy.title,
                },
                expires_at=self.now + A_DAY,
                branch_id=branch_id,
            )

    async def _documents(self) -> None:
        """Two weeks are enough to get a new one."""
        key = func.concat("document:", StaffDocument.id, ":", StaffDocument.expires_on)
        told = select(Message.id).where(Message.key == key)
        statement = (
            select(StaffDocument)
            .join(Membership, Membership.id == StaffDocument.membership_id)
            .where(
                StaffDocument.expires_on.between(self.today, self.today + NEW_PAPER),
                Membership.is_active,
                Membership.deleted_at.is_(None),
                ~told.exists(),
            )
            .options(joinedload(StaffDocument.member).joinedload(Membership.user))
        )
        documents = (await self.session.exec(statement)).all()
        if not documents:
            return
        managers = await self._those_who_can(Permission.STAFF_MANAGE)
        for document in documents:
            self._add(
                MessageKind.DOCUMENT_ENDS,
                f"document:{document.id}:{document.expires_on}",
                [document.member.user.phone_number, *(phone for phone, _ in managers)],
                {
                    "staff": document.member.name,
                    "document": document.name,
                    "day": say_day(document.expires_on),
                },
                expires_at=self.now + A_DAY,
            )

    async def _leaves(self) -> None:
        """A question to those who decide, and their answer to the one who asked."""
        statement = (
            select(StaffLeave)
            .where(
                or_(
                    (StaffLeave.status == LeaveStatus.ASKED)
                    & (StaffLeave.created_at > self.now - NEWS),
                    (StaffLeave.status != LeaveStatus.ASKED)
                    & (StaffLeave.decided_by_id != StaffLeave.membership_id)
                    & (StaffLeave.decided_at > self.now - NEWS - GRACE)
                    # Nobody hears of an answer that is corrected at once.
                    & (StaffLeave.decided_at <= self.now - GRACE),
                )
            )
            .options(joinedload(StaffLeave.member).joinedload(Membership.user))
        )
        leaves = (await self.session.exec(statement)).all()
        asked = any(leave.status is LeaveStatus.ASKED for leave in leaves)
        managers = await self._those_who_can(Permission.STAFF_MANAGE) if asked else []
        for leave in leaves:
            days = {
                "from": say_day(leave.starts_on),
                "to": say_day(leave.ends_on),
                "staff": leave.member.name,
            }
            own = leave.member.user.phone_number
            if leave.status is LeaveStatus.ASKED:
                self._add(
                    MessageKind.LEAVE_ASKED,
                    f"leave_asked:{leave.id}",
                    [phone for phone, _ in managers if phone != own],
                    {**days, "reason": leave.reason or ""},
                    expires_at=self.now + A_DAY,
                )
            else:
                is_approved = leave.status is LeaveStatus.APPROVED
                self._add(
                    MessageKind.LEAVE_ANSWERED,
                    f"leave_answered:{leave.id}:{leave.status.value}",
                    [own],
                    {
                        **days,
                        "answer": "tasdiqlandi" if is_approved else "rad etildi",
                        "comment": leave.answer or "",
                    },
                    expires_at=self.now + A_DAY,
                )

    async def _chats(self) -> None:
        """Once for each chat until they have read it: a lively group is no alarm."""
        if not MORNING <= clock.local_time(self.now) < EVENING:
            return
        writer, writer_job = aliased(User), aliased(Membership)
        statement = (
            select(ChatMember, Chat, User.phone_number, writer)
            .join(Chat, Chat.id == ChatMember.chat_id)
            .join(Membership, Membership.id == ChatMember.membership_id)
            .join(User, User.id == Membership.user_id)
            .join(
                ChatMessage,
                (ChatMessage.chat_id == Chat.id)
                & (ChatMessage.number > ChatMember.read_number)
                & (ChatMessage.author_id != ChatMember.membership_id)
                & ChatMessage.erased_at.is_(None)
                & (ChatMessage.created_at <= self.now - UNREAD),
            )
            .join(writer_job, writer_job.id == ChatMessage.author_id)
            .join(writer, writer.id == writer_job.user_id)
            .where(
                ChatMember.left_at.is_(None),
                ~ChatMember.is_muted,
                ChatMember.told_number <= ChatMember.read_number,
                Membership.is_active,
                User.is_active,
            )
            .distinct(ChatMember.id)
            .order_by(ChatMember.id, ChatMessage.number.desc())
            # The writer may have left the centre a minute ago.
            .execution_options(include_deleted=True)
        )
        for member, chat, phone, author in (await self.session.exec(statement)).all():
            member.told_number = chat.last_number
            self._add(
                MessageKind.CHAT,
                f"chat:{chat.id}:{chat.last_number}",
                [phone],
                {"from": f"{author} («{chat.name}»)" if chat.name else str(author)},
                expires_at=self.now + A_DAY,
            )

    async def _those_who_can(self, permission: Permission) -> Phones:
        """Their phones, and in which branches they work (none: in all of them).

        The director can do everything too, but is asked only if there is nobody else.
        """
        branches = func.array_remove(
            func.array_agg(MembershipBranch.branch_id.distinct()), None
        )
        statement = (
            select(
                User.phone_number, branches, func.bool_and(Role.code == RoleCode.CEO)
            )
            .join(Membership, Membership.user_id == User.id)
            .join(MembershipRole, MembershipRole.membership_id == Membership.id)
            .join(Role, Role.id == MembershipRole.role_id)
            .outerjoin(
                MembershipBranch, MembershipBranch.membership_id == Membership.id
            )
            .where(
                Membership.is_active,
                User.is_active,
                literal(permission.value) == any_(Role.permissions),
            )
            .group_by(User.id)
        )
        rows = (await self.session.exec(statement)).all()
        others = [(phone, places) for phone, places, is_ceo in rows if not is_ceo]
        return others or [(phone, places) for phone, places, _ in rows]
