import { ChevronLeft, ChevronRight, Pencil, Plus, Trash2 } from 'lucide-react';
import { useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router';
import { $api, api, type Schema } from '@/api/client';
import { useRooms } from '@/api/lists';
import { useCan, useMe } from '@/api/me';
import { send } from '@/api/query';
import { t } from '@/i18n';
import {
  addMonths,
  formatDate,
  formatDay,
  formatMonth,
  formatTime,
  instant,
  localDay,
  startOfMonth,
  today,
  WEEKDAYS,
  weekdayOf,
} from '@/i18n/format';
import { Button, IconButton } from '@/ui/button';
import { Dialog } from '@/ui/dialog';
import {
  ChoiceField,
  FormBody,
  orNull,
  SelectField,
  TextField,
  toOptions,
  useForm,
} from '@/ui/form';
import { Menu } from '@/ui/menu';
import { ask, toast, useAction } from '@/ui/overlays';
import { Empty, Facts, Load, Page, Segments, Sheet, useFilters } from '@/ui/page';
import { openPaper } from '@/ui/paper';
import { GroupCoins } from '@/pages/coins/coins';
import { EnrollDialog, EnrollmentList } from '@/pages/enrollments/enrollments';
import { GroupCertificatesDialog } from '@/pages/study/certificates';
import { GroupExams } from '@/pages/study/exams';
import { Materials } from '@/pages/study/materials';
import { GroupDialog, useTeacherOptions } from './group-form';
import { GroupStatusChip, priceOf } from './groups';

type Group = Schema['GroupDetail'];
type GroupTime = Schema['GroupTimeRead'];

export function GroupPage() {
  const { id = '' } = useParams();
  const query = $api.useQuery('get', '/groups/{group_id}', { params: { path: { group_id: id } } });
  return <Load query={query}>{(group) => <GroupCard group={group} />}</Load>;
}

function GroupCard({ group }: { group: Group }) {
  const can = useCan();
  const canManage = can('groups.manage');
  const navigate = useNavigate();
  const filters = useFilters();
  const { run } = useAction();
  const [opened, setOpened] = useState<'edit' | 'teacher' | 'close' | 'lesson' | 'certificates' | null>(null);
  const close = () => setOpened(null);
  const isRunning = group.status === 'active' || group.status === 'forming';
  const { uses_coins } = useMe().centre;
  const tabs = [
    { value: 'students', label: t('group.students') },
    { value: 'journal', label: t('group.journal') },
    { value: 'exams', label: t('exam.many') },
    { value: 'materials', label: t('material.many') },
    ...(uses_coins ? [{ value: 'coins', label: t('coins.title') }] : []),
  ];
  const shown = tabs.find(({ value }) => value === filters.get('tab'))?.value ?? 'students';
  const params = { path: { group_id: group.id } };

  async function remove() {
    const isSure = await ask({
      title: t('common.deleteSure', { name: group.name }),
      action: t('action.delete'),
      isDangerous: true,
    });
    if (!isSure) return;
    const isDone = await run(
      () => send(api.DELETE('/groups/{group_id}', { params }), { isLeaving: true }),
      t('common.deleted'),
    );
    if (isDone) navigate('/groups');
  }

  const certificates = {
    label: t('certificate.many'),
    onSelect: () => setOpened('certificates'),
  };
  const actions = isRunning
    ? [
        { label: t('action.edit'), icon: Pencil, onSelect: () => setOpened('edit') },
        { label: t('group.changeTeacher'), onSelect: () => setOpened('teacher') },
        { label: t('lesson.extra'), onSelect: () => setOpened('lesson') },
        ...(can('students.manage')
          ? [
              { label: t('card.ofGroup'), onSelect: () => openPaper(`/groups/${group.id}/cards`) },
              certificates,
            ]
          : []),
        { label: t('group.close'), isDangerous: true, onSelect: () => setOpened('close') },
        { label: t('action.delete'), icon: Trash2, isDangerous: true, onSelect: remove },
      ]
    : [
        ...(can('students.manage') ? [certificates] : []),
        {
          label: t('group.reopen'),
          onSelect: () =>
            run(
              () =>
                send(api.PATCH('/groups/{group_id}', { params, body: { status: 'active' } })),
              t('group.reopened'),
            ),
        },
      ];

  return (
    <Page
      title={group.name}
      back={{ to: '/groups', label: t('menu.groups') }}
      note={
        <>
          <span>{group.course.name}</span>
          <GroupStatusChip status={group.status} />
        </>
      }
      actions={canManage && <Menu label={t('action.manage')} actions={actions} />}
    >
      <div className="columns">
        <div>
          <div className="filters">
            <Segments
              label={t('menu.groups')}
              value={shown}
              options={tabs}
              onChange={(tab) => filters.set({ tab })}
            />
          </div>
          {shown === 'students' && <Students group={group} canAdd={canManage && isRunning} />}
          {shown === 'journal' && <Journal groupId={group.id} />}
          {shown === 'exams' && <GroupExams groupId={group.id} />}
          {shown === 'materials' && (
            <Materials courseId={group.course.id} groupId={group.id} />
          )}
          {shown === 'coins' && <GroupCoins groupId={group.id} />}
        </div>
        <div>
          <Times group={group} canChange={canManage && isRunning} />
          <Sheet>
            <Facts
              rows={[
                [t('group.teacher'), group.teacher?.name ?? t('group.noTeacher')],
                [t('group.price'), priceOf(group)],
                [
                  t('group.places'),
                  group.max_students
                    ? t('group.placesOf', {
                        count: group.students_count ?? 0,
                        max: group.max_students,
                      })
                    : (group.students_count ?? 0),
                ],
                [t('common.branch'), group.branch.name],
                [t('group.startedOn'), group.started_on && formatDate(group.started_on)],
                [t('group.endsOn'), group.ends_on && formatDate(group.ends_on)],
                [t('group.lessonsTotal'), group.lessons_total],
              ]}
            />
          </Sheet>
        </div>
      </div>
      {opened === 'edit' && <GroupDialog group={group} onClose={close} />}
      {opened === 'teacher' && <TeacherDialog group={group} onClose={close} />}
      {opened === 'close' && <CloseDialog group={group} onClose={close} />}
      {opened === 'certificates' && (
        <GroupCertificatesDialog groupId={group.id} onClose={close} />
      )}
      {opened === 'lesson' && <ExtraLessonDialog group={group} onClose={close} />}
    </Page>
  );
}

// --- students -------------------------------------------------------------

function Students({ group, canAdd }: { group: Group; canAdd: boolean }) {
  const [isAdding, setAdding] = useState(false);
  const query = $api.useQuery('get', '/enrollments', {
    params: { query: { group_id: group.id, limit: 100 } },
  });
  return (
    <>
      <Sheet
        isFlush
        title={t('group.students')}
        actions={
          canAdd && (
            <Button size="small" icon={Plus} onClick={() => setAdding(true)}>
              {t('enroll.add')}
            </Button>
          )
        }
      >
        <Load query={query}>
          {({ items }) => {
            const now = items.filter(({ status }) => status === 'active' || status === 'frozen');
            const former = items.filter((place) => !now.includes(place));
            return (
              <>
                {now.length ? (
                  <EnrollmentList items={now} shows="student" />
                ) : (
                  <Empty text={t('group.noStudents')} />
                )}
                {former.length > 0 && (
                  <details className="more">
                    <summary>{t('group.former', { count: former.length })}</summary>
                    <EnrollmentList items={former} shows="student" />
                  </details>
                )}
              </>
            );
          }}
        </Load>
      </Sheet>
      {canAdd && !!group.waiting_count && <Waiting group={group} />}
      {isAdding && <EnrollDialog group={group} onClose={() => setAdding(false)} />}
    </>
  );
}

function Waiting({ group }: { group: Group }) {
  const { run, isBusy } = useAction();
  const query = $api.useQuery('get', '/waitlist', {
    params: { query: { group_id: group.id, status: 'waiting', limit: 100 } },
  });
  return (
    <Sheet isFlush title={t('group.waiting')}>
      <Load query={query}>
        {({ items }) => (
          <ul className="places">
            {items.map(({ id, student, note, created_at }) => (
              <li key={id}>
                <div className="places__text">
                  <span>
                    <Link to={`/students/${student.id}`}>{student.name}</Link>
                  </span>
                  <small>{[formatDate(created_at), note].filter(Boolean).join(', ')}</small>
                </div>
                <div className="row-actions">
                  <Button
                    size="small"
                    isBusy={isBusy}
                    onClick={() =>
                      run(
                        () =>
                          send(
                            api.POST('/enrollments', {
                              body: { student_id: student.id, group_id: group.id },
                            }),
                          ),
                        t('enroll.added'),
                      )
                    }
                  >
                    {t('wait.enroll')}
                  </Button>
                  <IconButton
                    icon={Trash2}
                    label={t('wait.remove')}
                    disabled={isBusy}
                    onClick={() =>
                      run(
                        () =>
                          send(
                            api.PATCH('/waitlist/{waitlist_entry_id}', {
                              params: { path: { waitlist_entry_id: id } },
                              body: { status: 'cancelled' },
                            }),
                          ),
                        t('wait.removed'),
                      )
                    }
                  />
                </div>
              </li>
            ))}
          </ul>
        )}
      </Load>
    </Sheet>
  );
}

// --- journal: who came on which day of the month --------------------------

const SIGN = { present: '+', late: '±', absent: '−', excused: '○' } as const;

function Journal({ groupId }: { groupId: string }) {
  const [month, setMonth] = useState(() => startOfMonth(today()));
  const query = $api.useQuery('get', '/groups/{group_id}/journal', {
    params: { path: { group_id: groupId }, query: { month } },
  });
  return (
    <Sheet
      isFlush
      title={formatMonth(month)}
      actions={
        <>
          <IconButton
            icon={ChevronLeft}
            label={t('timetable.previous')}
            onClick={() => setMonth(addMonths(month, -1))}
          />
          <IconButton
            icon={ChevronRight}
            label={t('timetable.next')}
            onClick={() => setMonth(addMonths(month, 1))}
          />
        </>
      }
    >
      <Load query={query}>
        {({ students, lessons }) =>
          lessons.length && students.length ? (
            <>
              <div className="journal">
                <table>
                  <thead>
                    <tr>
                      <td />
                      {lessons.map((lesson) => {
                        const day = localDay(lesson.starts_at);
                        return (
                          <th key={lesson.id} scope="col" data-status={lesson.status}>
                            <Link to={`/lessons/${lesson.id}`} title={formatDay(day)}>
                              {Number(day.slice(8))}
                              <small>{t(`weekdayShort.${weekdayOf(day)}`)}</small>
                            </Link>
                          </th>
                        );
                      })}
                    </tr>
                  </thead>
                  <tbody>
                    {students.map((student) => (
                      <tr key={student.id}>
                        <th scope="row">{student.name}</th>
                        {lessons.map((lesson) => {
                          const mark = lesson.attendance.find(
                            ({ student_id }) => student_id === student.id,
                          );
                          const status = mark?.status;
                          return (
                            <td key={lesson.id} data-mark={status} data-status={lesson.status}>
                              {status && (
                                <span title={t(`attendance.${status}`)}>
                                  <span aria-hidden>{SIGN[status]}</span>
                                  <span className="visually-hidden">
                                    {t(`attendance.${status}`)}
                                  </span>
                                  {mark.grade && <sup>{mark.grade}</sup>}
                                </span>
                              )}
                            </td>
                          );
                        })}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <p className="journal__legend">
                {(Object.keys(SIGN) as (keyof typeof SIGN)[]).map((status) => (
                  <span key={status} data-mark={status}>
                    <b aria-hidden>{SIGN[status]}</b> {t(`attendance.${status}`)}
                  </span>
                ))}
              </p>
            </>
          ) : (
            <Empty text={t('group.noLessons')} />
          )
        }
      </Load>
    </Sheet>
  );
}

// --- weekly times ---------------------------------------------------------

function Times({ group, canChange }: { group: Group; canChange: boolean }) {
  const [opened, setOpened] = useState<GroupTime | 'new' | null>(null);
  const { run } = useAction();
  const times = group.times.toSorted(
    (a, b) => WEEKDAYS.indexOf(a.weekday) - WEEKDAYS.indexOf(b.weekday),
  );

  async function remove(time: GroupTime) {
    const name = `${t(`weekday.${time.weekday}`)}, ${formatTime(time.start_time)}`;
    const isSure = await ask({
      title: t('common.deleteSure', { name }),
      text: t('group.timeText'),
      action: t('action.delete'),
      isDangerous: true,
    });
    if (isSure)
      await run(
        () =>
          send(
            api.DELETE('/group-times/{group_time_id}', {
              params: { path: { group_time_id: time.id } },
            }),
          ),
        t('common.deleted'),
      );
  }

  return (
    <Sheet
      title={t('group.times')}
      actions={
        canChange && (
          <Button size="small" icon={Plus} onClick={() => setOpened('new')}>
            {t('action.add')}
          </Button>
        )
      }
    >
      {times.length ? (
        <ul className="people">
          {times.map((time) => (
            <li key={time.id}>
              <div>
                <strong>{t(`weekday.${time.weekday}`)}</strong>
                <span className="number">
                  {formatTime(time.start_time)}–{formatTime(time.end_time)}
                </span>
                <small>{time.room?.name ?? t('group.noRoom')}</small>
              </div>
              {canChange && (
                <Menu
                  label={t('action.manage')}
                  actions={[
                    { label: t('action.edit'), icon: Pencil, onSelect: () => setOpened(time) },
                    {
                      label: t('action.delete'),
                      icon: Trash2,
                      isDangerous: true,
                      onSelect: () => remove(time),
                    },
                  ]}
                />
              )}
            </li>
          ))}
        </ul>
      ) : (
        <p className="muted">{t('group.noTimes')}</p>
      )}
      {opened && (
        <TimeDialog
          group={group}
          time={opened === 'new' ? undefined : opened}
          onClose={() => setOpened(null)}
        />
      )}
    </Sheet>
  );
}

type DialogProps = { group: Group; onClose: () => void };

function TimeDialog({ group, time, onClose }: DialogProps & { time?: GroupTime }) {
  const rooms = useRooms(group.branch.id);
  const form = useForm(
    {
      weekday: time?.weekday ?? ('monday' as Schema['Weekday']),
      start_time: formatTime(time?.start_time ?? '14:00'),
      end_time: formatTime(time?.end_time ?? '15:30'),
      room_id: time?.room?.id ?? group.times[0]?.room?.id ?? '',
    },
    async ({ room_id, ...values }) => {
      const body = { ...values, room_id: orNull(room_id) };
      await send(
        time
          ? api.PATCH('/group-times/{group_time_id}', {
              params: { path: { group_time_id: time.id } },
              body,
            })
          : api.POST('/groups/{group_id}/times', {
              params: { path: { group_id: group.id } },
              body,
            }),
      );
      toast(t('common.saved'));
      onClose();
    },
  );
  return (
    <Dialog title={time ? t('action.edit') : t('group.addTime')} onClose={onClose}>
      <p className="muted">{t('group.timeText')}</p>
      <FormBody form={form} action={t('action.save')} onCancel={onClose}>
        <SelectField
          form={form}
          name="weekday"
          label={t('group.weekday')}
          options={WEEKDAYS.map((value) => ({ value, label: t(`weekday.${value}`) }))}
        />
        <div className="form-row">
          <TextField form={form} name="start_time" label={t('group.start')} type="time" />
          <TextField form={form} name="end_time" label={t('group.end')} type="time" />
        </div>
        <SelectField
          form={form}
          name="room_id"
          label={t('group.room')}
          options={toOptions(rooms)}
          empty={t('group.noRoom')}
        />
      </FormBody>
    </Dialog>
  );
}

// --- other dialogs --------------------------------------------------------

function TeacherDialog({ group, onClose }: DialogProps) {
  const teachers = useTeacherOptions();
  const form = useForm({ teacher_id: group.teacher?.id ?? '', since: today() }, async (body) => {
    await send(
      api.PUT('/groups/{group_id}/teacher', { params: { path: { group_id: group.id } }, body }),
    );
    toast(t('group.teacherChanged'));
    onClose();
  });
  return (
    <Dialog title={t('group.changeTeacher')} onClose={onClose}>
      <FormBody form={form} action={t('group.changeTeacher')} onCancel={onClose}>
        <SelectField
          form={form}
          name="teacher_id"
          label={t('group.teacher')}
          options={teachers}
        />
        <TextField form={form} name="since" label={t('enroll.since')} type="date" />
      </FormBody>
    </Dialog>
  );
}

function CloseDialog({ group, onClose }: DialogProps) {
  const form = useForm(
    { status: 'completed' as 'completed' | 'cancelled', last_day: today() },
    async (body) => {
      await send(
        api.POST('/groups/{group_id}/close', { params: { path: { group_id: group.id } }, body }),
      );
      toast(t('group.closed'));
      onClose();
    },
  );
  return (
    <Dialog title={t('group.close')} onClose={onClose}>
      <p className="muted">{t('group.closeText')}</p>
      <FormBody form={form} action={t('group.close')} isDangerous onCancel={onClose}>
        <ChoiceField
          form={form}
          name="status"
          label={t('group.closeHow')}
          options={[
            { value: 'completed', label: t('group.closeCompleted') },
            { value: 'cancelled', label: t('group.closeCancelled') },
          ]}
        />
        <TextField
          form={form}
          name="last_day"
          label={t('group.lastDay')}
          type="date"
          max={today()}
        />
      </FormBody>
    </Dialog>
  );
}

function ExtraLessonDialog({ group, onClose }: DialogProps) {
  const navigate = useNavigate();
  const rooms = useRooms(group.branch.id);
  const usual = group.times[0];
  const form = useForm(
    {
      day: today(),
      start: formatTime(usual?.start_time ?? '14:00'),
      end: formatTime(usual?.end_time ?? '15:30'),
      room_id: usual?.room?.id ?? '',
    },
    async ({ day, start, end, room_id }) => {
      const lesson = await send(
        api.POST('/lessons', {
          body: {
            group_id: group.id,
            starts_at: instant(day, start),
            ends_at: instant(day, end),
            room_id: orNull(room_id),
          },
        }),
      );
      toast(t('common.added'));
      navigate(`/lessons/${lesson.id}`);
    },
  );
  return (
    <Dialog title={t('lesson.extra')} onClose={onClose}>
      <FormBody form={form} action={t('action.add')} onCancel={onClose}>
        <TextField form={form} name="day" label={t('common.date')} type="date" />
        <div className="form-row">
          <TextField form={form} name="start" label={t('group.start')} type="time" />
          <TextField form={form} name="end" label={t('group.end')} type="time" />
        </div>
        <SelectField
          form={form}
          name="room_id"
          label={t('group.room')}
          options={toOptions(rooms)}
          empty={t('group.noRoom')}
        />
      </FormBody>
    </Dialog>
  );
}
