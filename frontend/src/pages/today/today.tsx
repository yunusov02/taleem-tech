import { PhoneMissed } from 'lucide-react';
import { useEffect, type ReactNode } from 'react';
import { Link } from 'react-router';
import { $api, type Schema } from '@/api/client';
import { useBranch } from '@/api/lists';
import { useCan, useMe } from '@/api/me';
import { queryClient } from '@/api/query';
import { t } from '@/i18n';
import { formatDay, formatMoment, formatMoney, formatNumber, today } from '@/i18n/format';
import { Empty, Load, Page, Sheet } from '@/ui/page';
import { Agenda } from '@/pages/lessons/parts';
import { TaskList } from '@/pages/leads/tasks';

export function TodayPage() {
  const branch_id = useBranch();
  const can = useCan();
  const query = $api.useQuery('get', '/dashboard', { params: { query: { branch_id } } });
  const sees = can('groups.read') || can('leads.read');
  return (
    <Page title={formatDay(today())}>
      <Load query={query}>
        {(data) => (
          <>
            <Numbers data={data} />
            {data.calls && data.calls.to_call_back > 0 && (
              <Link to="/calls?show=missed" className="reminder reminder--line">
                <PhoneMissed aria-hidden />
                <strong>{t('today.callBack', { count: data.calls.to_call_back })}</strong>
                <span>{t('today.callBackNote')}</span>
              </Link>
            )}
            {data.lessons && data.lessons.unmarked > 0 && <Unmarked data={data.lessons} />}
            <div className={can('groups.read') && can('leads.read') ? 'columns' : undefined}>
              {can('groups.read') && <Lessons />}
              {can('leads.read') && <MyTasks />}
            </div>
            {!sees && !data.money && !data.students && <Empty text={t('page.noWork')} />}
          </>
        )}
      </Load>
    </Page>
  );
}

function Figure({ to, name, value, note, isBad }: {
  to: string;
  name: string;
  value: ReactNode;
  note?: string;
  isBad?: boolean;
}) {
  return (
    <Link to={to} className="numbers__item">
      <span>{name}</span>
      <strong className={isBad ? 'debt' : undefined}>{value}</strong>
      {note && <small>{note}</small>}
    </Link>
  );
}

function Numbers({ data }: { data: Schema['Dashboard'] }) {
  const { students, money, leads } = data;
  if (!students && !money && !leads) return null;
  return (
    <section className="numbers">
      {students && (
        <Figure
          to={students.without_group ? '/students' : '/groups'}
          name={t('today.studying')}
          value={formatNumber(students.studying)}
          note={t('today.joinedLeft', {
            joined: students.joined_this_month,
            left: students.left_this_month,
          })}
        />
      )}
      {money && (
        <>
          <Figure
            to="/payments"
            name={t('today.received')}
            value={formatMoney(Math.round(Number(money.received_today)))}
            note={t('today.receivedMonth', { amount: formatMoney(Math.round(Number(money.received_this_month))) })}
          />
          <Figure
            to="/debtors"
            name={t('today.debt')}
            value={formatMoney(Math.round(Number(money.debt)))}
            isBad={Number(money.debt) !== 0}
            note={t('today.debtors', { count: money.debtors })}
          />
        </>
      )}
      {leads && (
        <Figure
          to="/leads"
          name={t('today.leads')}
          value={formatNumber(leads.open)}
          note={t('today.newLeads', { count: leads.new_this_month })}
        />
      )}
    </section>
  );
}

/** Forgotten attendance is forgotten money, so it comes before everything else. */
function Unmarked({ data }: { data: Schema['LessonNumbers'] }) {
  return (
    <section className="reminder">
      <header>
        <h2>{t('today.unmarked')}</h2>
        <p>{t('today.unmarkedText')}</p>
      </header>
      <ul>
        {data.oldest_unmarked.slice(0, 6).map((lesson) => (
          <li key={lesson.id}>
            <Link to={`/lessons/${lesson.id}`}>
              <strong>{lesson.group.name}</strong>
              <span>{formatMoment(lesson.starts_at)}</span>
            </Link>
          </li>
        ))}
      </ul>
      {data.unmarked > 6 && (
        <Link to="/lessons?show=unmarked" className="button button--plain button--small">
          {t('today.allUnmarked', { count: data.unmarked })}
        </Link>
      )}
    </section>
  );
}

function Lessons() {
  const day = today();
  const branch_id = useBranch();
  const query = $api.useQuery('get', '/timetable/calendar', {
    params: { query: { day_from: day, day_to: day, branch_id } },
  });
  usePrepared(query.data);
  return (
    <Sheet title={t('today.lessons')} isFlush>
      <Load query={query}>
        {(lessons) =>
          lessons.length ? (
            <Agenda lessons={lessons} />
          ) : (
            <Empty text={t('today.noLessons')} />
          )
        }
      </Load>
    </Sheet>
  );
}

/** A teacher's lessons of today are loaded in advance: they open without internet too. */
function usePrepared(lessons?: Schema['LessonRead'][]) {
  const { membership_id } = useMe();
  useEffect(() => {
    for (const { id, teacher, substitute_teacher, status } of lessons ?? []) {
      if ((substitute_teacher ?? teacher)?.id !== membership_id || status === 'cancelled') continue;
      const init = { params: { path: { lesson_id: id } } };
      void queryClient.prefetchQuery($api.queryOptions('get', '/lessons/{lesson_id}', init));
      void queryClient.prefetchQuery($api.queryOptions('get', '/lessons/{lesson_id}/study', init));
    }
  }, [lessons, membership_id]);
}

function MyTasks() {
  const { membership_id } = useMe();
  const query = $api.useQuery('get', '/lead-tasks', {
    params: {
      query: { assigned_to_id: membership_id, is_done: false, due_to: today(), limit: 20 },
    },
  });
  return (
    <Sheet title={t('today.tasks')} isFlush>
      <Load query={query}>
        {({ items }) =>
          items.length ? <TaskList tasks={items} /> : <Empty text={t('today.noTasks')} />
        }
      </Load>
    </Sheet>
  );
}
