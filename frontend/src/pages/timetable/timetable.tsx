import { keepPreviousData } from '@tanstack/react-query';
import { ChevronLeft, ChevronRight, Search } from 'lucide-react';
import { useState, type CSSProperties } from 'react';
import { Link } from 'react-router';
import { $api, type Schema } from '@/api/client';
import { useBranch, useBranches, useRooms } from '@/api/lists';
import { useCan, useMe } from '@/api/me';
import { t } from '@/i18n';
import {
  addDays,
  addMonths,
  formatDay,
  formatDayMonth,
  formatMonth,
  formatTime,
  localDay,
  startOfMonth,
  startOfWeek,
  today,
  WEEKDAYS,
  weekdayOf,
} from '@/i18n/format';
import { Button, IconButton } from '@/ui/button';
import { toOptions } from '@/ui/form';
import { groupBy } from '@/ui/group-by';
import { Empty, FilterSelect, Load, Page, Segments, Sheet, useFilters } from '@/ui/page';
import { useTeacherOptions } from '@/pages/groups/group-form';
import { Agenda, isUnmarked, teacherOf } from '@/pages/lessons/parts';
import { FreeDialog } from './free';

type Lesson = Schema['LessonRead'];
const VIEWS = ['day', 'week', 'month'] as const;
type View = (typeof VIEWS)[number];

/** On a phone a week is a long list, and today would be somewhere in the middle. */
function usualView(): View {
  return matchMedia('(width < 760px)').matches ? 'day' : 'week';
}

/** The first and the last day on the screen. A month is shown in whole weeks. */
function rangeOf(view: View, day: string): [string, string] {
  if (view === 'day') return [day, day];
  if (view === 'week') return [startOfWeek(day), addDays(startOfWeek(day), 6)];
  const last = addDays(addMonths(day, 1), -1);
  return [startOfWeek(startOfMonth(day)), addDays(startOfWeek(last), 6)];
}

function step(view: View, day: string, direction: 1 | -1): string {
  if (view === 'month') return addMonths(day, direction);
  return addDays(day, direction * (view === 'week' ? 7 : 1));
}

function titleOf(view: View, day: string): string {
  if (view === 'day') return formatDay(day);
  if (view === 'month') return formatMonth(day);
  const [from, to] = rangeOf('week', day);
  return `${formatDayMonth(from)} – ${formatDayMonth(to)}`;
}

export function TimetablePage() {
  const filters = useFilters();
  const branch_id = useBranch();
  const rooms = useRooms(branch_id);
  const teachers = useTeacherOptions();
  const { own_groups_only } = useMe();
  const canManage = useCan()('groups.manage');
  const [isSearching, setSearching] = useState(false);
  const view = VIEWS.find((name) => name === filters.get('view')) ?? usualView();
  const day = /^\d{4}-\d\d-\d\d$/.test(filters.get('day')) ? filters.get('day') : today();
  const [day_from, day_to] = rangeOf(view, day);
  const query = $api.useQuery(
    'get',
    '/timetable/calendar',
    {
      params: {
        query: {
          day_from,
          day_to,
          branch_id,
          room_id: filters.sent('room'),
          teacher_id: filters.sent('teacher'),
        },
      },
    },
    { placeholderData: keepPreviousData },
  );
  const days: string[] = [];
  for (let next = day_from; next <= day_to; next = addDays(next, 1)) days.push(next);

  return (
    <Page
      title={titleOf(view, day)}
      actions={
        canManage && (
          <Button icon={Search} onClick={() => setSearching(true)}>
            {t('timetable.free')}
          </Button>
        )
      }
    >
      <div className="filters">
        <div className="stepper">
          <IconButton
            icon={ChevronLeft}
            label={t('timetable.previous')}
            onClick={() => filters.set({ day: step(view, day, -1) })}
          />
          <Button size="small" onClick={() => filters.set({ day: null })}>
            {t('timetable.today')}
          </Button>
          <IconButton
            icon={ChevronRight}
            label={t('timetable.next')}
            onClick={() => filters.set({ day: step(view, day, 1) })}
          />
        </div>
        <Segments
          label={t('timetable.view')}
          value={view}
          options={VIEWS.map((value) => ({ value, label: t(`timetable.${value}`) }))}
          onChange={(next) => filters.set({ view: next })}
        />
        <FilterSelect
          label={t('group.room')}
          value={filters.get('room')}
          options={toOptions(rooms)}
          onChange={(room) => filters.set({ room })}
        />
        {!own_groups_only && (
          <FilterSelect
            label={t('group.teacher')}
            value={filters.get('teacher')}
            options={teachers}
            onChange={(teacher) => filters.set({ teacher })}
          />
        )}
      </div>
      <Load query={query}>
        {(lessons) => {
          const byDay = groupBy(lessons, (lesson) => localDay(lesson.starts_at));
          if (view === 'day') return <Day lessons={byDay.get(day) ?? []} />;
          if (view === 'week') return <Week days={days} byDay={byDay} />;
          return (
            <Month
              days={days}
              month={day.slice(0, 7)}
              byDay={byDay}
              onOpen={(next) => filters.set({ view: 'day', day: next })}
            />
          );
        }}
      </Load>
      {isSearching && <FreeDialog onClose={() => setSearching(false)} />}
    </Page>
  );
}

type ByDay = Map<string, Lesson[]>;

function stateOf(lesson: Lesson) {
  return isUnmarked(lesson) ? 'unmarked' : lesson.status;
}

function LessonBlock({ lesson, style }: { lesson: Lesson; style?: CSSProperties }) {
  const state = stateOf(lesson);
  return (
    <Link
      to={`/lessons/${lesson.id}`}
      className="lesson-block"
      data-state={state}
      style={style}
      title={state === 'unmarked' ? t('lesson.unmarked') : t(`lessonStatus.${state}`)}
    >
      <span className="number">
        {formatTime(lesson.starts_at)}–{formatTime(lesson.ends_at)}
      </span>
      <strong>{lesson.group.name}</strong>
      <small>{[teacherOf(lesson), lesson.room?.name].filter(Boolean).join(', ')}</small>
    </Link>
  );
}

// --- week: seven lists next to each other ---------------------------------

function Week({ days, byDay }: { days: string[]; byDay: ByDay }) {
  const now = today();
  return (
    <div className="week">
      {days.map((day) => {
        const lessons = byDay.get(day) ?? [];
        return (
          <section key={day} data-today={day === now || undefined} data-empty={!lessons.length || undefined}>
            <h2>
              {t(`weekday.${weekdayOf(day)}`)}
              <small>{formatDayMonth(day)}</small>
            </h2>
            {lessons.map((lesson) => (
              <LessonBlock key={lesson.id} lesson={lesson} />
            ))}
          </section>
        );
      })}
    </div>
  );
}

// --- day: rooms next to each other, hours from top to bottom --------------

const MINUTE = 1.1; // pixels

function minutesOf(instant: string): number {
  const [hours = 0, minutes = 0] = formatTime(instant).split(':').map(Number);
  return hours * 60 + minutes;
}

function Day({ lessons }: { lessons: Lesson[] }) {
  const isEveryBranch = useBranch() === undefined && useBranches().length > 1;
  const branchOf = new Map(useRooms().map(({ id, branch }) => [id, branch.name]));
  if (!lessons.length)
    return (
      <Sheet>
        <Empty text={t('timetable.empty')} />
      </Sheet>
    );

  const first = Math.floor(Math.min(...lessons.map((l) => minutesOf(l.starts_at))) / 60);
  const last = Math.ceil(Math.max(...lessons.map((l) => minutesOf(l.ends_at))) / 60);
  const hours = Array.from({ length: last - first }, (_, index) => first + index);
  // Only the rooms where something happens; two branches may have the same names.
  const byRoom = lessons.toSorted((a, b) =>
    (a.room?.name ?? '\uffff').localeCompare(b.room?.name ?? '\uffff'),
  );
  const rooms = groupBy(byRoom, (lesson) => lesson.room?.id ?? lesson.id);

  return (
    <>
      <div className="day">
        <div className="day__hours" aria-hidden>
          <div className="day__room" />
          {hours.map((hour) => (
            <span key={hour} className="number" style={{ height: 60 * MINUTE }}>
              {hour}:00
            </span>
          ))}
        </div>
        {[...rooms].map(([key, inRoom]) => (
          <section key={key}>
            <h2 className="day__room">
              {inRoom[0]?.room?.name ?? t('timetable.noRoom')}
              {isEveryBranch && <small>{branchOf.get(key)}</small>}
            </h2>
            <div
              className="day__column"
              style={{
                height: hours.length * 60 * MINUTE,
                backgroundSize: `100% ${60 * MINUTE}px`,
              }}
            >
              {inRoom.map((lesson) => {
                const start = minutesOf(lesson.starts_at);
                return (
                  <LessonBlock
                    key={lesson.id}
                    lesson={lesson}
                    style={{
                      top: (start - first * 60) * MINUTE + 1,
                      height: (minutesOf(lesson.ends_at) - start) * MINUTE - 3,
                    }}
                  />
                );
              })}
            </div>
          </section>
        ))}
      </div>
      <div className="phone-only">
        <Sheet isFlush>
          <Agenda lessons={lessons} />
        </Sheet>
      </div>
    </>
  );
}

// --- month ----------------------------------------------------------------

const IN_CELL = 3;

function Month({
  days,
  month,
  byDay,
  onOpen,
}: {
  days: string[];
  month: string;
  byDay: ByDay;
  onOpen: (day: string) => void;
}) {
  const now = today();
  return (
    <div className="month">
      {WEEKDAYS.map((weekday) => (
        <span key={weekday} className="month__weekday">
          {t(`weekdayShort.${weekday}`)}
        </span>
      ))}
      {days.map((day) => {
        const lessons = byDay.get(day) ?? [];
        return (
          <div
            key={day}
            className="month__day"
            data-today={day === now || undefined}
            data-other={!day.startsWith(month) || undefined}
          >
            <button type="button" onClick={() => onOpen(day)} aria-label={formatDay(day)}>
              {Number(day.slice(8))}
              {lessons.length > 0 && (
                <small>{t('common.pieces', { count: lessons.length })}</small>
              )}
            </button>
            {lessons.slice(0, IN_CELL).map((lesson) => (
              <Link key={lesson.id} to={`/lessons/${lesson.id}`} data-state={stateOf(lesson)}>
                <span className="number">{formatTime(lesson.starts_at)}</span> {lesson.group.name}
              </Link>
            ))}
            {lessons.length > IN_CELL && (
              <button type="button" className="month__more" onClick={() => onOpen(day)}>
                {t('timetable.more', { count: lessons.length - IN_CELL })}
              </button>
            )}
          </div>
        );
      })}
    </div>
  );
}
