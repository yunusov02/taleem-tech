import { useState } from 'react';
import { $api, type Schema } from '@/api/client';
import { useCan } from '@/api/me';
import { t } from '@/i18n';
import { addMonths, formatDate, today } from '@/i18n/format';
import { Chip, Empty, Load, Segments } from '@/ui/page';
import { PaperButton, paperUrl } from '@/ui/paper';
import { Table } from '@/ui/table';

type Progress = Schema['Progress'];
type Group = Schema['GroupProgress'];
type Exam = Schema['ProgressExam'];

const PERIODS = ['1', '3', '6', '12'] as const;
type Period = (typeof PERIODS)[number];

export function StudentProgress({ id }: { id: string }) {
  const [months, setMonths] = useState<Period>('3');
  const canGroups = useCan()('groups.read');
  const days = { day_from: addMonths(today(), -Number(months)), day_to: today() };
  const query = $api.useQuery('get', '/students/{student_id}/progress', {
    params: { path: { student_id: id }, query: days },
  });
  return (
    <>
      <div className="progress__head">
        <Segments
          label={t('progress.period')}
          value={months}
          options={PERIODS.map((value) => ({
            value,
            label: t('progress.months', { count: value }),
          }))}
          onChange={setMonths}
        />
        <PaperButton
          href={paperUrl(`/students/${id}/progress/file`, days)}
          label={t('action.print')}
        />
      </div>
      <Load query={query}>
        {(progress) => (
          <ProgressView
            progress={progress}
            examLink={canGroups ? ({ id: exam }) => `/exams/${exam}` : undefined}
          />
        )}
      </Load>
    </>
  );
}

/** For the office, and in the Mini App for the family. */
export function ProgressView({
  progress: { groups, exams },
  examLink,
}: {
  progress: Pick<Progress, 'groups' | 'exams'>;
  examLink?: (exam: Exam) => string;
}) {
  if (!groups.length && !exams.length) return <Empty text={t('progress.none')} />;
  return (
    <>
      {groups.map((row) => (
        <GroupResult key={row.group.id} row={row} />
      ))}
      {exams.length > 0 && (
        <>
          <h3 className="progress__title">{t('exam.many')}</h3>
          <Table
            rows={exams}
            rowKey={(row) => row.id}
            to={examLink}
            columns={[
              { title: t('exam.one'), cell: (row) => row.name },
              { title: t('common.date'), cell: (row) => formatDate(row.held_on) },
              { title: t('exam.parts'), cell: partsOf, isWideOnly: true },
              {
                title: t('exam.result'),
                cell: (row) => (
                  <>
                    <strong>{row.score}</strong>{' '}
                    {row.level ? (
                      <Chip>{row.level}</Chip>
                    ) : (
                      <span className="muted">{t('exam.of', { highest: row.highest })}</span>
                    )}
                  </>
                ),
                isNumber: true,
              },
            ]}
          />
        </>
      )}
    </>
  );
}

export function partsOf({ parts }: Exam): string {
  return Object.entries(parts)
    .filter(([name]) => name !== 'score')
    .map(([name, value]) => `${t(`examPart.${name as 'score'}`)} ${value}`)
    .join(', ');
}

const MARKS = ['present', 'late', 'excused', 'absent'] as const;
const WORK = ['done', 'partly', 'missed'] as const;

function GroupResult({ row }: { row: Group }) {
  const work = WORK.reduce((sum, status) => sum + row.homework[status], 0);
  return (
    <section className="progress">
      <header>
        <h3>{row.group.name}</h3>
        {row.grade && (
          <p>
            {t('progress.grade')} <strong>{row.grade}</strong>
          </p>
        )}
      </header>
      <Shares
        title={t('progress.lessons', { count: row.lessons })}
        parts={MARKS.map((status) => ({
          status,
          name: t(`attendance.${status}`),
          count: row[status],
        }))}
      />
      {work > 0 && (
        <Shares
          title={t('progress.homework', { count: work })}
          parts={WORK.map((status) => ({
            status,
            name: t(`homework.${status}`),
            count: row.homework[status],
          }))}
        />
      )}
      {row.topics.length > 0 && (
        <details className="more">
          <summary>{t('progress.topics', { count: row.topics.length })}</summary>
          <ul className="progress__topics">
            {row.topics.map((name) => (
              <li key={name}>{name}</li>
            ))}
          </ul>
        </details>
      )}
    </section>
  );
}

/** One bar, with every part named under it: the colour alone says nothing. */
function Shares({
  title,
  parts,
}: {
  title: string;
  parts: { status: string; name: string; count: number }[];
}) {
  const shown = parts.filter(({ count }) => count > 0);
  return (
    <div className="shares">
      <p>{title}</p>
      <div className="shares__bar" aria-hidden>
        {shown.map(({ status, count }) => (
          <i key={status} data-part={status} style={{ flexGrow: count }} />
        ))}
      </div>
      <ul>
        {shown.map(({ status, name, count }) => (
          <li key={status} data-part={status}>
            {name} <b>{count}</b>
          </li>
        ))}
      </ul>
    </div>
  );
}
