"""What has come of the work of each person in a month.

Everything is counted from what is in the system already, nobody types anything in. A
metric is left out if there was nothing to count it from: no exams, no visits.
"""

import uuid
from collections import defaultdict
from collections.abc import Iterable
from datetime import date
from decimal import Decimal
from typing import Any

from sqlalchemy import and_, case, or_
from sqlalchemy.orm import joinedload
from sqlmodel import func, select

from apps import clock
from apps.auth.models import Membership
from apps.auth.tenancy import Tenant
from apps.crud import save
from apps.enrollment.models import Enrollment
from apps.finance.pay import CAME, TEACHER
from apps.group.models import GroupTeacher
from apps.lessons.models import Lesson, LessonAttendance
from apps.marketing.models import Lead, LeadStage, LeadTask
from apps.schemas import Reference
from apps.study.models import Exam, ExamResult, Homework
from apps.study.scores import HIGHEST
from apps.types import (
    AttendanceStatus,
    EnrollmentStatus,
    ExamKind,
    KpiMetric,
    LeadStageKind,
    LessonStatus,
)
from apps.work.models import KpiGoal, Observation
from apps.work.schemas import KpiRead, PersonKpi

Values = dict[uuid.UUID, dict[KpiMetric, Decimal]]


def _count(condition: Any) -> Any:
    return func.count(case((condition, 1)))


def _day(moment: Any) -> Any:
    return func.date(func.timezone(clock.TIMEZONE.key, moment))


class _Month:
    def __init__(self, tenant: Tenant, month: date, staff_id: uuid.UUID | None):
        self.session = tenant.session
        self.staff_id = staff_id
        self.first = month
        self.last = min(clock.months_later(month, 1) - clock.DAY, clock.today())
        self.start, self.end = clock.at(month), clock.at(self.last + clock.DAY)
        self.values: Values = defaultdict(dict)

    def _of(self, person: Any) -> list[Any]:
        return [person == self.staff_id] if self.staff_id else [person.is_not(None)]

    def _percent(self, who: uuid.UUID, metric: KpiMetric, part: Any, all_: Any) -> None:
        if all_:
            self.values[who][metric] = round(Decimal(part) * 100 / Decimal(all_))

    async def count(self) -> Values:
        for step in (
            self._lessons,
            self._attendance,
            self._students,
            self._exams,
            self._observations,
            self._leads,
            self._tasks,
        ):
            await step()
        return self.values

    def _in_month(self) -> list[Any]:
        return [
            Lesson.starts_at >= self.start,
            Lesson.starts_at < self.end,
            Lesson.deleted_at.is_(None),
        ]

    async def _lessons(self) -> None:
        marked = (
            select(
                LessonAttendance.lesson_id,
                func.min(LessonAttendance.created_at).label("at"),
            )
            .group_by(LessonAttendance.lesson_id)
            .subquery()
        )
        held = Lesson.status == LessonStatus.HELD
        statement = (
            select(
                TEACHER,
                func.count(),
                _count(held),
                _count(held & (_day(marked.c.at) == _day(Lesson.starts_at))),
                _count(held & Homework.id.is_not(None)),
            )
            .select_from(Lesson)
            .outerjoin(marked, marked.c.lesson_id == Lesson.id)
            .outerjoin(
                Homework,
                and_(Homework.lesson_id == Lesson.id, Homework.deleted_at.is_(None)),
            )
            .where(
                *self._in_month(),
                *self._of(TEACHER),
                Lesson.status != LessonStatus.CANCELLED,
                Lesson.ends_at < clock.now(),
            )
            .group_by(TEACHER)
        )
        for who, over, held_, prompt, homework in await self.session.exec(statement):
            self.values[who][KpiMetric.LESSONS] = Decimal(held_)
            self._percent(who, KpiMetric.PROMPT, prompt, over)
            self._percent(who, KpiMetric.HOMEWORK, homework, held_)

    async def _attendance(self) -> None:
        """Without those who had a reason: the teacher can do nothing about it."""
        statement = (
            select(TEACHER, _count(LessonAttendance.status.in_(CAME)), func.count())
            .select_from(LessonAttendance)
            .join(Lesson, Lesson.id == LessonAttendance.lesson_id)
            .where(
                *self._in_month(),
                *self._of(TEACHER),
                LessonAttendance.status != AttendanceStatus.EXCUSED,
            )
            .group_by(TEACHER)
        )
        for who, came, all_ in await self.session.exec(statement):
            self._percent(who, KpiMetric.ATTENDANCE, came, all_)

    async def _students(self) -> None:
        """Moving to another group of the centre and finishing are not a loss."""
        left = (Enrollment.status == EnrollmentStatus.LEFT) & (
            Enrollment.left_on <= self.last
        )
        statement = (
            select(GroupTeacher.membership_id, _count(left), func.count())
            .select_from(Enrollment)
            .join(
                GroupTeacher,
                and_(
                    GroupTeacher.group_id == Enrollment.group_id,
                    GroupTeacher.valid_from <= self.last,
                    or_(
                        GroupTeacher.valid_to.is_(None),
                        # Whoever taught them when they left answers for it.
                        GroupTeacher.valid_to
                        >= func.least(
                            func.coalesce(Enrollment.left_on, self.last), self.last
                        ),
                    ),
                ),
            )
            .where(
                *self._of(GroupTeacher.membership_id),
                Enrollment.deleted_at.is_(None),
                Enrollment.joined_on <= self.last,
                or_(Enrollment.left_on.is_(None), Enrollment.left_on >= self.first),
            )
            .group_by(GroupTeacher.membership_id)
        )
        for who, gone, all_ in await self.session.exec(statement):
            self._percent(who, KpiMetric.KEPT, all_ - gone, all_)

    async def _exams(self) -> None:
        highest = case(
            *(
                (Exam.kind == kind, HIGHEST[kind])
                for kind in ExamKind
                if kind is not ExamKind.POINTS
            ),
            else_=Exam.max_score,
        )
        statement = (
            select(
                GroupTeacher.membership_id, func.avg(ExamResult.score * 100 / highest)
            )
            .select_from(ExamResult)
            .join(Exam, Exam.id == ExamResult.exam_id)
            .join(
                GroupTeacher,
                and_(
                    GroupTeacher.group_id == Exam.group_id,
                    GroupTeacher.valid_from <= Exam.held_on,
                    or_(
                        GroupTeacher.valid_to.is_(None),
                        GroupTeacher.valid_to >= Exam.held_on,
                    ),
                ),
            )
            .where(
                *self._of(GroupTeacher.membership_id),
                Exam.deleted_at.is_(None),
                Exam.held_on.between(self.first, self.last),
            )
            .group_by(GroupTeacher.membership_id)
        )
        for who, average in await self.session.exec(statement):
            self._percent(who, KpiMetric.EXAMS, average, 100)

    async def _observations(self) -> None:
        statement = (
            select(Observation.membership_id, func.avg(Observation.average))
            .join(Lesson, Lesson.id == Observation.lesson_id)
            .where(
                *self._in_month(),
                *self._of(Observation.membership_id),
                Observation.deleted_at.is_(None),
            )
            .group_by(Observation.membership_id)
        )
        for who, average in await self.session.exec(statement):
            self.values[who][KpiMetric.OBSERVATION] = round(average, 1)

    async def _leads(self) -> None:
        """Of those who came in this month."""
        statement = (
            select(
                Lead.assigned_to_id,
                _count(LeadStage.kind == LeadStageKind.WON),
                func.count(),
            )
            .join(LeadStage, LeadStage.id == Lead.stage_id)
            .where(
                *self._of(Lead.assigned_to_id),
                Lead.deleted_at.is_(None),
                Lead.created_at >= self.start,
                Lead.created_at < self.end,
            )
            .group_by(Lead.assigned_to_id)
        )
        for who, won, all_ in await self.session.exec(statement):
            self._percent(who, KpiMetric.LEADS_WON, won, all_)

    async def _tasks(self) -> None:
        in_time = _day(LeadTask.done_at) <= _day(LeadTask.due_at)
        statement = (
            select(LeadTask.assigned_to_id, _count(in_time), func.count())
            .where(
                *self._of(LeadTask.assigned_to_id),
                LeadTask.deleted_at.is_(None),
                LeadTask.due_at >= self.start,
                # A task of today can still be done in time.
                LeadTask.due_at < min(self.end, clock.at(clock.today())),
            )
            .group_by(LeadTask.assigned_to_id)
        )
        for who, done, all_ in await self.session.exec(statement):
            self._percent(who, KpiMetric.TASKS_DONE, done, all_)


async def get_goals(tenant: Tenant) -> dict[KpiMetric, Decimal]:
    rows = (await tenant.session.exec(select(KpiGoal))).all()
    return {row.metric: row.value for row in rows}


async def set_goals(tenant: Tenant, goals: dict[KpiMetric, Decimal]) -> None:
    rows = {row.metric: row for row in await tenant.session.exec(select(KpiGoal))}
    for metric, row in rows.items():
        if metric not in goals:
            await tenant.session.delete(row)
    changed = []
    for metric, value in goals.items():
        row = rows.get(metric) or KpiGoal(metric=metric, value=value)
        row.value = value
        changed.append(row)
    await save(tenant.session, *changed)


async def read_kpi(
    tenant: Tenant, month: date, staff_id: uuid.UUID | None = None
) -> KpiRead:
    """Everybody, or only one person (then nobody checks whether they may be seen)."""
    values = await _Month(tenant, month, staff_id).count()
    goals = await get_goals(tenant)
    visible = [Membership.id == staff_id] if staff_id else tenant.visible(Membership)
    statement = (
        select(Membership)
        .where(Membership.id.in_(values), *visible)
        .options(joinedload(Membership.user))
    )
    members: Iterable[Membership] = (await tenant.session.exec(statement)).all()
    return KpiRead(
        month=month,
        goals=goals,
        people=[
            _describe(member, values[member.id], goals)
            for member in sorted(members, key=lambda member: member.name)
        ],
    )


def _describe(
    member: Membership, values: dict[KpiMetric, Decimal], goals: dict[KpiMetric, Any]
) -> PersonKpi:
    counted = [metric for metric in goals if metric in values]
    return PersonKpi(
        staff=Reference(id=member.id, name=member.name),
        values=values,
        met=sum(values[metric] >= goals[metric] for metric in counted),
        goals=len(counted),
    )
