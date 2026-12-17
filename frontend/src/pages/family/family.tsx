import { Coins, Copy, Phone, Send } from 'lucide-react';
import { useEffect } from 'react';
import { Link, Navigate } from 'react-router';
import { pageTitle } from '@/api/brand';
import { $api, type Schema } from '@/api/client';
import { useTelegram } from '@/api/telegram';
import { t } from '@/i18n';
import {
  addDays,
  formatDay,
  formatDayMonth,
  formatMoment,
  formatMoney,
  formatMonth,
  formatNumber,
  formatTime,
  localDay,
  today,
} from '@/i18n/format';
import { launch, shareInTelegram } from '@/telegram';
import { Button, LinkButton } from '@/ui/button';
import { groupBy } from '@/ui/group-by';
import { Balance } from '@/ui/money';
import { toast } from '@/ui/overlays';
import { Chip, Load, Segments, Sheet, useFilters } from '@/ui/page';
import { FamilyFrame } from './frame';
import { HomeCard } from './home';
import { Parts } from '@/pages/instalments/instalments';
import { Pay } from './pay';
import { StudyCard } from './study';

type Student = Schema['FamilyStudent'];
type Page = Schema['FamilyPage'];

export function FamilyPage() {
  const signedIn = useTelegram();
  const students = $api.useQuery('get', '/family/students', {}, { enabled: signedIn.isSuccess });
  if (!launch || (signedIn.data && !signedIn.data.family)) return <Navigate to="/tg" replace />;
  return (
    <FamilyFrame>
      <Load query={signedIn}>
        {({ staff }) => (
          <>
            <Load query={students}>{(rows) => <Students rows={rows} />}</Load>
            {staff && (
              <p className="family__other">
                <Link to="/home">{t('telegram.work')}</Link>
              </p>
            )}
          </>
        )}
      </Load>
    </FamilyFrame>
  );
}

function Students({ rows }: { rows: Student[] }) {
  const filters = useFilters();
  const student = rows.find(({ id }) => id === filters.get('student')) ?? rows[0];
  const name = student?.name;
  useEffect(() => {
    if (name) document.title = pageTitle(name);
  }, [name]);
  if (!student) return <Navigate to="/tg" replace />;
  return (
    <>
      <h1>{student.name}</h1>
      {rows.length > 1 && (
        <Segments
          label={t('family.student')}
          value={student.id}
          options={rows.map(({ id, name: label, centre }) => ({
            value: id,
            // The same child may learn in two centres.
            label: rows.some((row) => row.id !== id && row.name === label) ? centre.name : label,
          }))}
          onChange={(id) => filters.set({ student: id })}
        />
      )}
      <StudentPage key={student.id} student={student} />
    </>
  );
}

function StudentPage({ student }: { student: Student }) {
  const query = $api.useQuery('get', '/family/students/{student_id}', {
    params: { path: { student_id: student.id } },
  });
  return (
    <Load query={query}>
      {(page) => (
        <>
          <Money balance={page.balance} centre={student.centre} />
          {page.instalments && (
            <Sheet title={t('instalment.title')}>
              <div className="instalments">
                <Parts plan={page.instalments} />
              </div>
            </Sheet>
          )}
          {page.can_pay && (
            <Sheet title={t('family.payTitle')}>
              <Pay studentId={student.id} page={page} />
            </Sheet>
          )}
          {page.coins !== null && <Wallet studentId={student.id} coins={page.coins} />}
          <Lessons lessons={page.lessons} />
          <StudyCard studentId={student.id} />
          <Attendance marks={page.marks} />
          <Account entries={page.entries} />
          {page.asks_home && <HomeCard studentId={student.id} />}
          {page.invitation && (
            <Invite invitation={page.invitation} centre={student.centre.name} />
          )}
        </>
      )}
    </Load>
  );
}

function Money({ balance, centre }: { balance: string; centre: Student['centre'] }) {
  const amount = Number(balance);
  return (
    <section className="sheet family__money" data-owes={amount < 0 || undefined}>
      {amount === 0 ? (
        <p className="big-number">{t('family.clear')}</p>
      ) : (
        <div>
          <p>{amount < 0 ? t('family.owes') : t('family.has')}</p>
          <p className="big-number">{formatMoney(Math.abs(amount))}</p>
        </div>
      )}
      <p className="family__centre">
        {centre.name}
        {centre.phone && (
          <a href={`tel:${centre.phone}`}>
            <Phone aria-hidden />
            {t('family.call')}
          </a>
        )}
      </p>
    </section>
  );
}

function Wallet({ studentId, coins }: { studentId: string; coins: number }) {
  return (
    <section className="sheet family__coins">
      <Coins aria-hidden />
      <p>
        <strong className="big-number">{t('coins.count', { count: formatNumber(coins) })}</strong>
      </p>
      <LinkButton to={`/family/shop?student=${studentId}`}>{t('menu.shop')}</LinkButton>
    </section>
  );
}

function Invite({
  invitation: { link, bonus, welcome },
  centre,
}: {
  invitation: NonNullable<Page['invitation']>;
  centre: string;
}) {
  const gift = Number(welcome) > 0;
  const text = gift
    ? t('invite.messageGift', { centre, amount: formatMoney(welcome) })
    : t('invite.message', { centre });
  return (
    <Sheet title={t('invite.title')}>
      <p className="family__invite">
        {Number(bonus) > 0 && t('invite.bonus', { amount: formatMoney(bonus) })}{' '}
        {gift && t('invite.welcome', { amount: formatMoney(welcome) })}
      </p>
      <div className="form-actions">
        <Button variant="primary" icon={Send} onClick={() => shareInTelegram(link, text)}>
          {t('invite.send')}
        </Button>
        <Button
          icon={Copy}
          onClick={async () => {
            await navigator.clipboard.writeText(link);
            toast(t('campaign.copied'));
          }}
        >
          {t('invite.copy')}
        </Button>
      </div>
    </Sheet>
  );
}

function dayName(day: string): string {
  const now = today();
  if (day === now) return t('day.today');
  return day === addDays(now, 1) ? t('day.tomorrow') : formatDay(day);
}

function Lessons({ lessons }: { lessons: Page['lessons'] }) {
  const days = [...groupBy(lessons, (lesson) => localDay(lesson.starts_at))];
  return (
    <Sheet title={t('family.lessons')}>
      {days.length ? (
        <ol className="family__days">
          {days.map(([day, rows]) => (
            <li key={day}>
              <h3>{dayName(day)}</h3>
              <ul>
                {rows.map((lesson) => (
                  <li key={lesson.id} data-off={lesson.status === 'cancelled' || undefined}>
                    <span className="number">
                      {formatTime(lesson.starts_at)}–{formatTime(lesson.ends_at)}
                    </span>
                    <span>
                      <strong>{lesson.group}</strong>
                      <small>{[lesson.teacher, lesson.room].filter(Boolean).join(', ')}</small>
                    </span>
                    {lesson.status === 'cancelled' && <Chip tone="bad">{t('family.off')}</Chip>}
                  </li>
                ))}
              </ul>
            </li>
          ))}
        </ol>
      ) : (
        <p className="muted">{t('family.noLessons')}</p>
      )}
    </Sheet>
  );
}

const TONE = { present: 'good', late: 'warn', absent: 'bad', excused: 'info' } as const;

function Attendance({ marks }: { marks: Page['marks'] }) {
  if (!marks.length)
    return (
      <Sheet title={t('family.attendance')}>
        <p className="muted">{t('family.noMarks')}</p>
      </Sheet>
    );
  const came = marks.filter(({ status }) => status === 'present' || status === 'late').length;
  const text = t('family.came', { count: marks.length, came });
  return (
    <Sheet title={t('family.attendance')}>
      <p>{text}</p>
      {/* From the oldest to the newest, as in a paper journal. */}
      <div className="family__strip" aria-hidden>
        {marks.toReversed().map(({ lesson_id, status }) => (
          <span key={lesson_id} data-status={status} />
        ))}
      </div>
      <ul className="family__rows">
        {marks
          .filter(({ status }) => status !== 'present')
          .map(({ lesson_id, starts_at, group, status }) => (
            <li key={lesson_id}>
              <span>
                {formatMoment(starts_at)}
                <small>{group}</small>
              </span>
              <Chip tone={TONE[status]}>{t(`attendance.${status}`)}</Chip>
            </li>
          ))}
      </ul>
    </Sheet>
  );
}

function Account({ entries }: { entries: Page['entries'] }) {
  return (
    <Sheet title={t('family.account')}>
      {entries.length ? (
        <ul className="family__rows">
          {entries.map((entry, index) => (
            <li key={index}>
              <span>
                {entryName(entry)}
                {!entry.period && <small>{formatDayMonth(entry.day)}</small>}
              </span>
              <span className="number">
                <Balance value={entry.amount} />
              </span>
            </li>
          ))}
        </ul>
      ) : (
        <p className="muted">{t('family.noEntries')}</p>
      )}
    </Sheet>
  );
}

function entryName({ kind, period }: Page['entries'][number]): string {
  if (kind !== 'charge') return t(`ledger.${kind}`);
  return period ? t('family.charge', { month: formatMonth(period) }) : t('family.course');
}
