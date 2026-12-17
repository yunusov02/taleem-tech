import { CalendarClock, CheckCheck, MessageSquareText, Pencil, RotateCcw, Trash2 } from 'lucide-react';
import { useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router';
import { $api, api, type Schema } from '@/api/client';
import { useColleagues, useRooms } from '@/api/lists';
import { useCan, useMe } from '@/api/me';
import { isErrorBody, problem } from '@/api/problem';
import { send } from '@/api/query';
import { t } from '@/i18n';
import { formatDay, formatTime, instant, localDay, today } from '@/i18n/format';
import { putAside, remove, useWaiting, type Waiting } from '@/offline/outbox';
import { Button, IconButton } from '@/ui/button';
import { Dialog } from '@/ui/dialog';
import { CheckField, FormBody, orNull, SelectField, TextField, toOptions, useForm } from '@/ui/form';
import { ask, toast, useAction } from '@/ui/overlays';
import { Empty, Facts, Load, Page, Sheet } from '@/ui/page';
import { HomeworkCheck, LessonPlan } from '@/pages/study/lesson-study';
import { LessonObservations } from '@/pages/work/observations';
import { LessonState, teacherOf } from './parts';

type Lesson = Schema['LessonDetail'];
type Status = Schema['AttendanceStatus'];
type Marks = Record<string, { status: Status | null; note: string; grade: number | null }>;
const NOTHING: Marks[string] = { status: null, note: '', grade: null };
const GRADES = [5, 4, 3, 2, 1];
const canHaveGrade = (status: Status | null) => status === 'present' || status === 'late';

export const STATUSES: Status[] = ['present', 'late', 'absent', 'excused'];

export function LessonPage() {
  const { id = '' } = useParams();
  const query = $api.useQuery('get', '/lessons/{lesson_id}', {
    params: { path: { lesson_id: id } },
  });
  const canReadStaff = useCan()('staff.read');
  const waiting = useWaiting(useMe().membership_id).find(({ lesson }) => lesson === id);
  return (
    <Load query={query}>
      {(lesson) => (
        <Page
          title={lesson.group.name}
          back={{ to: '/lessons', label: t('menu.lessons') }}
          note={
            <>
              <span>
                {formatDay(localDay(lesson.starts_at))}, {formatTime(lesson.starts_at)}–
                {formatTime(lesson.ends_at)}
              </span>
              <LessonState lesson={lesson} />
            </>
          }
          actions={<Actions lesson={lesson} />}
        >
          <div className="columns">
            <div>
              {/* A new key: after saving, the form starts from what the server has. */}
              <Attendance
                key={`${rosterKey(lesson)} ${waiting?.savedAt}`}
                lesson={lesson}
                waiting={waiting}
              />
              <HomeworkCheck lesson={lesson} />
            </div>
            <div>
              <Sheet>
                <Facts
                  rows={[
                    [
                      t('lesson.group'),
                      <Link key="group" to={`/groups/${lesson.group.id}`}>
                        {lesson.group.name}
                      </Link>,
                    ],
                    [t('lesson.teacher'), teacherOf(lesson)],
                    [t('lesson.room'), lesson.room?.name],
                    [t('lesson.topic'), lesson.topic?.name],
                    [t('lesson.cancelReason'), lesson.cancel_reason],
                    [t('lesson.bonus'), lesson.is_bonus ? t('lesson.bonusHint') : null],
                  ]}
                />
              </Sheet>
              <LessonPlan lesson={lesson} />
              {canReadStaff && <LessonObservations lesson={lesson} />}
              {!!lesson.guests?.length && (
                <Sheet title={t('lesson.guests')}>
                  <ul className="plain-list">
                    {lesson.guests.map((guest, index) => (
                      <li key={index}>
                        <strong>{guest.name}</strong>
                        {guest.note && <small>{guest.note}</small>}
                      </li>
                    ))}
                  </ul>
                </Sheet>
              )}
            </div>
          </div>
        </Page>
      )}
    </Load>
  );
}

function rosterKey(lesson: Lesson): string {
  const marks = (lesson.roster ?? []).map((row) => `${row.student.id}${row.status}${row.note}${row.grade}`);
  return `${lesson.id} ${lesson.status} ${marks.join()}`;
}

// --- who came -------------------------------------------------------------

// A slow connection is no connection: the marks are kept and sent later.
const PATIENCE = 15_000;

function Attendance({ lesson, waiting }: { lesson: Lesson; waiting?: Waiting }) {
  const roster = lesson.roster ?? [];
  const canMark = useCan()('attendance.mark');
  const { membership_id } = useMe();
  const { run, isBusy } = useAction();
  const [marks, setMarks] = useState<Marks>(() =>
    Object.fromEntries(
      // What the entrance has seen is only a suggestion until it is saved.
      roster.map(({ student, status, suggested, note, grade }) => {
        const mine = waiting?.marks.find(({ student_id }) => student_id === student.id);
        if (mine) return [student.id, { ...NOTHING, ...mine, note: mine.note ?? '' }];
        const known = status ?? (canMark ? suggested : null) ?? null;
        return [student.id, { status: known, note: note ?? '', grade }];
      }),
    ),
  );
  const isCancelled = lesson.status === 'cancelled';
  const isEarly = localDay(lesson.starts_at) > today();
  const isOpen = canMark && !isCancelled && !isEarly;
  const marked = Object.values(marks).filter(({ status }) => status).length;
  const isChanged = roster.some(({ student, status, note, grade }) => {
    const mark = marks[student.id];
    return mark?.status !== status || mark?.note !== (note ?? '') || mark?.grade !== grade;
  });

  function mark(id: string, change: Partial<Marks[string]>) {
    setMarks((old) => {
      const mark = { ...NOTHING, ...old[id], ...change };
      if (!canHaveGrade(mark.status)) mark.grade = null;
      return { ...old, [id]: mark };
    });
  }

  function save() {
    const body = {
      marks: Object.entries(marks).flatMap(([student_id, { status, note, grade }]) =>
        status ? [{ student_id, status, note: orNull(note), grade }] : [],
      ),
    };
    return run(async () => {
      try {
        const params = { path: { lesson_id: lesson.id } };
        const signal = AbortSignal.timeout(PATIENCE);
        await send(api.PUT('/lessons/{lesson_id}/attendance', { params, body, signal }));
        remove(lesson.id);
        toast(t('lesson.marksSaved'));
      } catch (error) {
        if (isErrorBody(error)) throw error;
        putAside(lesson, body.marks, membership_id);
        toast(t('offline.saved'));
      }
    });
  }

  return (
    <Sheet
      isFlush
      title={t('lesson.roster')}
      actions={
        isOpen && marked < roster.length ? (
          <Button
            size="small"
            icon={CheckCheck}
            onClick={() => {
              for (const { student } of roster)
                if (!marks[student.id]?.status) mark(student.id, { status: 'present' });
            }}
          >
            {t('lesson.allPresent')}
          </Button>
        ) : undefined
      }
    >
      {waiting && <NotSent waiting={waiting} />}
      {isEarly && !isCancelled && <p className="note">{t('lesson.notYet')}</p>}
      {roster.length ? (
        <ul className="roster">
          {roster.map(({ student, arrived_at }) => (
            <RosterRow
              key={student.id}
              student={student}
              arrivedAt={arrived_at}
              mark={marks[student.id] ?? NOTHING}
              isOpen={isOpen}
              onMark={(change) => mark(student.id, change)}
            />
          ))}
        </ul>
      ) : (
        <Empty text={t('lesson.rosterEmpty')} />
      )}
      {isOpen && roster.length > 0 && (
        <footer className="save-bar">
          <span className="number">{t('lesson.marked', { marked, total: roster.length })}</span>
          <Button
            variant="primary"
            isBusy={isBusy}
            disabled={!marked || !isChanged}
            onClick={save}
          >
            {t('lesson.saveMarks')}
          </Button>
        </footer>
      )}
    </Sheet>
  );
}

function NotSent({ waiting }: { waiting: Waiting }) {
  const { problem: why, savedAt, lesson } = waiting;
  const time = formatTime(new Date(savedAt).toISOString());
  if (!why) return <p className="note">{t('offline.waitingHere', { time })}</p>;
  return (
    <div className="notice roster-notice">
      <strong>{t('offline.refusedHere', { time })}</strong>
      <p>{why === 'changed' ? t('offline.changed') : problem(why)}</p>
      <Button size="small" onClick={() => remove(lesson)}>
        {t('offline.drop')}
      </Button>
    </div>
  );
}

function RosterRow({
  student,
  arrivedAt,
  mark,
  isOpen,
  onMark,
}: {
  student: Schema['Reference'];
  arrivedAt?: string | null;
  mark: Marks[string];
  isOpen: boolean;
  onMark: (change: Partial<Marks[string]>) => void;
}) {
  const [isWriting, setWriting] = useState(false);
  const canOpen = useCan()('students.read');
  return (
    <li>
      <span className="roster__name">
        {canOpen ? <Link to={`/students/${student.id}`}>{student.name}</Link> : student.name}
        {arrivedAt && <small>{t('lesson.arrived', { time: formatTime(arrivedAt) })}</small>}
        {mark.note && !isWriting && <small>{mark.note}</small>}
      </span>
      {isOpen && (
        <IconButton
          icon={MessageSquareText}
          label={t('lesson.addNote')}
          onClick={() => setWriting(!isWriting)}
        />
      )}
      <div className="marks" role="radiogroup" aria-label={student.name}>
        {STATUSES.map((status) => (
          <button
            key={status}
            type="button"
            role="radio"
            aria-checked={mark.status === status}
            className={`mark mark--${status}`}
            disabled={!isOpen}
            onClick={() => onMark({ status })}
          >
            {t(`attendance.${status}`)}
          </button>
        ))}
      </div>
      <select
        className="roster__grade"
        aria-label={t('lesson.grade', { name: student.name })}
        value={mark.grade ?? ''}
        disabled={!isOpen || !canHaveGrade(mark.status)}
        onChange={(event) => onMark({ grade: Number(event.target.value) || null })}
      >
        <option value="">{t('lesson.gradeShort')}</option>
        {GRADES.map((grade) => (
          <option key={grade}>{grade}</option>
        ))}
      </select>
      {isWriting && (
        <input
          autoFocus
          className="roster__note"
          maxLength={200}
          aria-label={t('lesson.note', { name: student.name })}
          placeholder={t('lesson.addNote')}
          value={mark.note}
          onChange={(event) => onMark({ note: event.target.value })}
        />
      )}
    </li>
  );
}

// --- changing the lesson --------------------------------------------------

function Actions({ lesson }: { lesson: Lesson }) {
  const can = useCan();
  const navigate = useNavigate();
  const [opened, setOpened] = useState<'edit' | 'move' | 'cancel' | null>(null);
  const { run, isBusy } = useAction();
  if (!can('groups.manage')) return null;
  const path = { lesson_id: lesson.id };
  const close = () => setOpened(null);

  if (lesson.status === 'cancelled')
    return (
      <>
        <Button
          icon={RotateCcw}
          isBusy={isBusy}
          onClick={() =>
            run(
              () => send(api.POST('/lessons/{lesson_id}/restore', { params: { path } })),
              t('lesson.restored'),
            )
          }
        >
          {t('lesson.restore')}
        </Button>
        <IconButton
          icon={Trash2}
          label={t('action.delete')}
          onClick={async () => {
            const name = lesson.group.name;
            const isSure = await ask({
              title: t('common.deleteSure', { name }),
              action: t('action.delete'),
              isDangerous: true,
            });
            if (!isSure) return;
            const isDone = await run(
              () =>
                send(api.DELETE('/lessons/{lesson_id}', { params: { path } }), {
                  isLeaving: true,
                }),
              t('common.deleted'),
            );
            if (isDone) navigate('/lessons');
          }}
        />
      </>
    );
  return (
    <>
      <Button icon={Pencil} onClick={() => setOpened('edit')}>
        {t('action.edit')}
      </Button>
      {lesson.status === 'planned' && (
        <Button icon={CalendarClock} onClick={() => setOpened('move')}>
          {t('lesson.move')}
        </Button>
      )}
      <Button onClick={() => setOpened('cancel')}>{t('lesson.cancel')}</Button>
      {opened === 'edit' && <EditDialog lesson={lesson} onClose={close} />}
      {opened === 'move' && <MoveDialog lesson={lesson} onClose={close} />}
      {opened === 'cancel' && <CancelDialog lesson={lesson} onClose={close} />}
    </>
  );
}

type DialogProps = { lesson: Lesson; onClose: () => void };

function EditDialog({ lesson, onClose }: DialogProps) {
  const group = $api.useQuery('get', '/groups/{group_id}', {
    params: { path: { group_id: lesson.group.id } },
  }).data;
  const topics = $api.useQuery(
    'get',
    '/courses/{course_id}/topics',
    { params: { path: { course_id: group?.course.id ?? '' } } },
    { enabled: !!group },
  ).data;
  const rooms = useRooms(group?.branch.id);
  const colleagues = useColleagues();
  const form = useForm(
    {
      room_id: lesson.room?.id ?? '',
      substitute_teacher_id: lesson.substitute_teacher?.id ?? '',
      topic_id: lesson.topic?.id ?? '',
      is_bonus: lesson.is_bonus,
    },
    async (values) => {
      await send(
        api.PATCH('/lessons/{lesson_id}', {
          params: { path: { lesson_id: lesson.id } },
          body: {
            room_id: orNull(values.room_id),
            substitute_teacher_id: orNull(values.substitute_teacher_id),
            topic_id: orNull(values.topic_id),
            is_bonus: values.is_bonus,
          },
        }),
      );
      toast(t('common.saved'));
      onClose();
    },
  );
  return (
    <Dialog title={t('lesson.change')} onClose={onClose}>
      <FormBody form={form} action={t('action.save')} onCancel={onClose}>
        <SelectField
          form={form}
          name="topic_id"
          label={t('lesson.topic')}
          options={toOptions(topics ?? [])}
          empty={t('common.none')}
        />
        <SelectField
          form={form}
          name="room_id"
          label={t('lesson.room')}
          options={toOptions(rooms)}
          empty={t('common.none')}
        />
        <SelectField
          form={form}
          name="substitute_teacher_id"
          label={t('lesson.substitute')}
          options={toOptions(colleagues.filter(({ id }) => id !== lesson.teacher?.id))}
          empty={t('lesson.noSubstitute')}
        />
        <CheckField
          form={form}
          name="is_bonus"
          label={t('lesson.bonus')}
          hint={t('lesson.bonusHint')}
        />
      </FormBody>
    </Dialog>
  );
}

function MoveDialog({ lesson, onClose }: DialogProps) {
  const group = $api.useQuery('get', '/groups/{group_id}', {
    params: { path: { group_id: lesson.group.id } },
  }).data;
  const rooms = useRooms(group?.branch.id);
  const form = useForm(
    {
      day: localDay(lesson.starts_at),
      start: formatTime(lesson.starts_at),
      end: formatTime(lesson.ends_at),
      room_id: '',
    },
    async (values) => {
      await send(
        api.POST('/lessons/{lesson_id}/move', {
          params: { path: { lesson_id: lesson.id } },
          body: {
            starts_at: instant(values.day, values.start),
            ends_at: instant(values.day, values.end),
            room_id: orNull(values.room_id),
          },
        }),
      );
      toast(t('lesson.moved'));
      onClose();
    },
  );
  return (
    <Dialog title={t('lesson.move')} onClose={onClose}>
      <FormBody form={form} action={t('lesson.move')} onCancel={onClose}>
        <TextField form={form} name="day" label={t('common.date')} type="date" />
        <div className="form-row">
          <TextField form={form} name="start" label={t('lesson.start')} type="time" />
          <TextField form={form} name="end" label={t('lesson.end')} type="time" />
        </div>
        <SelectField
          form={form}
          name="room_id"
          label={t('lesson.room')}
          options={toOptions(rooms)}
          empty={t('lesson.sameRoom')}
        />
      </FormBody>
    </Dialog>
  );
}

function CancelDialog({ lesson, onClose }: DialogProps) {
  const form = useForm({ reason: '' }, async (body) => {
    await send(
      api.POST('/lessons/{lesson_id}/cancel', {
        params: { path: { lesson_id: lesson.id } },
        body,
      }),
    );
    toast(t('lesson.cancelled'));
    onClose();
  });
  return (
    <Dialog title={t('lesson.cancel')} onClose={onClose}>
      <p className="muted">{t('lesson.cancelText')}</p>
      <FormBody form={form} action={t('lesson.cancel')} isDangerous onCancel={onClose}>
        <TextField form={form} name="reason" label={t('lesson.cancelReason')} maxLength={255} />
      </FormBody>
    </Dialog>
  );
}
