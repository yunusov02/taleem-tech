import { ChevronRight } from 'lucide-react';
import type { ReactNode } from 'react';
import { Link } from 'react-router';
import { $api, type Schema } from '@/api/client';
import { chooseBranch, useBranch } from '@/api/lists';
import { t } from '@/i18n';
import { formatMoney, formatMonth, formatNumber } from '@/i18n/format';
import { Load, Page, Sheet } from '@/ui/page';
import { changeOf } from './line';
import { MoneyLine } from './money-line';

type Overview = Schema['Overview'];
type Branch = Schema['BranchOverview'];

/** For a director with a phone: is it going well, and what needs a hand. */
export function OverviewPage() {
  const branch_id = useBranch();
  const query = $api.useQuery('get', '/dashboard/overview', { params: { query: { branch_id } } });
  return (
    <Page title={query.data ? formatMonth(query.data.today) : t('menu.overview')}>
      <Load query={query}>
        {(data) => (
          <div className="overview">
            <Received data={data} />
            <Numbers data={data} />
            <Attention data={data} />
            {data.branches.length > 1 && <Branches rows={data.branches} />}
          </div>
        )}
      </Load>
    </Page>
  );
}

const whole = (value: string) => formatMoney(Math.round(Number(value)));

function Received({ data }: { data: Overview }) {
  const received = data.received.map(Number);
  const before = data.received_before.map(Number);
  const now = received.at(-1) ?? 0;
  const then = before[Math.min(received.length, before.length) - 1] ?? 0;
  const change = changeOf(now, then);
  return (
    <section className="sheet">
      <p>{t('overview.received')}</p>
      <p className="overview__sum">{formatMoney(Math.round(now))}</p>
      {change !== null && (
        <p className="muted">
          {change === 0
            ? t('overview.same')
            : t(change > 0 ? 'overview.more' : 'overview.less', { percent: Math.abs(change) })}
        </p>
      )}
      <MoneyLine received={received} before={before} today={data.today} />
    </section>
  );
}

function percent({ came, marked }: Schema['Share']): string | null {
  return marked ? `${Math.round((came / marked) * 100)}%` : null;
}

function Figure({ to, name, value, note }: {
  to: string;
  name: string;
  value: ReactNode;
  note?: string;
}) {
  return (
    <Link to={to} className="numbers__item">
      <span>{name}</span>
      <strong>{value}</strong>
      {note && <small>{note}</small>}
    </Link>
  );
}

function Numbers({ data: { money, students, leads, attendance, attendance_before } }: { data: Overview }) {
  const came = percent(attendance);
  const cameBefore = percent(attendance_before);
  return (
    <section className="numbers">
      {money && (
        <>
          <Figure to="/payments" name={t('today.received')} value={whole(money.received_today)} />
          <Figure
            to="/debtors"
            name={t('today.debt')}
            value={whole(money.debt)}
            note={t('today.debtors', { count: money.debtors })}
          />
        </>
      )}
      {came && (
        <Figure
          to="/lessons"
          name={t('family.attendance')}
          value={came}
          note={cameBefore ? t('overview.before', { value: cameBefore }) : undefined}
        />
      )}
      {students && (
        <Figure
          to="/students"
          name={t('today.studying')}
          value={formatNumber(students.studying)}
          note={t('today.joinedLeft', {
            joined: students.joined_this_month,
            left: students.left_this_month,
          })}
        />
      )}
      {leads && (
        <Figure
          to="/leads"
          name={t('overview.newLeads')}
          value={formatNumber(leads.new_this_month)}
        />
      )}
    </section>
  );
}

// --- what needs somebody --------------------------------------------------

function Attention({ data: { lessons, leads, calls, missing, weak_groups } }: { data: Overview }) {
  const jobs = [
    { to: '/lessons?show=unmarked', count: lessons?.unmarked, text: t('overview.unmarked') },
    { to: '/calls?show=missed', count: calls?.to_call_back, text: t('overview.callBack') },
    { to: '/tasks', count: leads?.tasks_due, text: t('overview.tasks') },
    { to: '/leads', count: leads?.forgotten, text: t('overview.forgotten') },
  ].filter(({ count }) => count);
  if (!jobs.length && !missing.length && !weak_groups.length)
    return (
      <Sheet title={t('overview.attention')}>
        <p className="muted">{t('overview.allGood')}</p>
      </Sheet>
    );
  return (
    <Sheet title={t('overview.attention')}>
      {jobs.length > 0 && (
        <ul className="overview__jobs">
          {jobs.map(({ to, count, text }) => (
            <li key={to}>
              <Link to={to}>
                <strong>{formatNumber(count ?? 0)}</strong>
                <span>{text}</span>
                <ChevronRight aria-hidden />
              </Link>
            </li>
          ))}
        </ul>
      )}
      {missing.length > 0 && (
        <People title={t('overview.missing')}>
          {missing.map(({ student, group }) => (
            <li key={`${student.id} ${group.id}`}>
              <Link to={`/students/${student.id}?tab=attendance`}>{student.name}</Link>
              <small>{group.name}</small>
            </li>
          ))}
        </People>
      )}
      {weak_groups.length > 0 && (
        <People title={t('overview.weakGroups')}>
          {weak_groups.map(({ group, students, places }) => (
            <li key={group.id}>
              <Link to={`/groups/${group.id}`}>{group.name}</Link>
              <small>{t('group.placesOf', { count: students, max: places })}</small>
            </li>
          ))}
        </People>
      )}
    </Sheet>
  );
}

function People({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="overview__people">
      <h3>{title}</h3>
      <ul>{children}</ul>
    </div>
  );
}

// --- branches -------------------------------------------------------------

function Branches({ rows }: { rows: Branch[] }) {
  return (
    <Sheet title={t('overview.branches')}>
      <ul className="overview__branches">
        {rows.map(({ branch, received, received_before, attendance, students, debt }) => {
          const change = changeOf(Number(received), Number(received_before));
          const came = percent(attendance);
          return (
            <li key={branch.id}>
              <button
                type="button"
                className="link"
                onClick={() => {
                  chooseBranch(branch.id);
                  scrollTo({ top: 0 });
                }}
              >
                {branch.name}
              </button>
              <strong className="number">{whole(received)}</strong>
              <small>
                {[
                  t('overview.students', { count: students }),
                  came && t('overview.came', { value: came }),
                  Number(debt) > 0 && t('overview.debt', { amount: whole(debt) }),
                ]
                  .filter(Boolean)
                  .join(', ')}
              </small>
              {change !== null && (
                <small className="number">
                  {t(change < 0 ? 'overview.lessThan' : 'overview.moreThan', {
                    percent: Math.abs(change),
                  })}
                </small>
              )}
            </li>
          );
        })}
      </ul>
    </Sheet>
  );
}
