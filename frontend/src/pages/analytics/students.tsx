import { keepPreviousData } from '@tanstack/react-query';
import type { CSSProperties } from 'react';
import { $api, type Schema } from '@/api/client';
import { useBranch } from '@/api/lists';
import { t, type Key } from '@/i18n';
import { formatMoney, formatMonth, formatNumber } from '@/i18n/format';
import { BarChart } from '@/ui/bars';
import { Empty, Load, Sheet } from '@/ui/page';
import { Figure } from './figure';

type Analysis = Schema['StudentAnalysis'];

export const shortMonth = (month: string) =>
  t(`monthShort.${Number(month.slice(5, 7))}` as Key);

/** Who comes, who leaves, how long they stay and what one of them brings. */
export function StudentsTab() {
  const query = $api.useQuery(
    'get',
    '/analytics/students',
    { params: { query: { branch_id: useBranch() } } },
    { placeholderData: keepPreviousData },
  );
  return (
    <Load query={query}>
      {({ months, cohorts, value }) => (
        <>
          <Value value={value} />
          <div className="pay-columns">
            <Sheet title={t('stay.studying')}>
              <BarChart
                series={[t('stay.studying')]}
                groups={months.map(({ month, studying }) => ({
                  key: month,
                  label: shortMonth(month),
                  title: formatMonth(month),
                  values: [studying],
                }))}
              />
            </Sheet>
            <Sheet title={t('stay.moves')}>
              <BarChart
                series={[t('stay.came'), t('stay.left')]}
                groups={months.map(({ month, came, left }) => ({
                  key: month,
                  label: shortMonth(month),
                  title: formatMonth(month),
                  values: [came, left],
                }))}
              />
            </Sheet>
          </div>
          <div className="below">
            <Sheet title={t('stay.cohorts')} isFlush>
              {cohorts.length ? (
                <>
                  <p className="sheet__note">{t('stay.cohortsHint')}</p>
                  <Cohorts cohorts={cohorts} />
                </>
              ) : (
                <Empty text={t('stay.empty')} />
              )}
            </Sheet>
          </div>
        </>
      )}
    </Load>
  );
}

function Value({ value }: { value: Analysis['value'] }) {
  if (!value.per_month && !value.left_percent)
    return <p className="hint-box pay-hint">{t('stay.tooEarly')}</p>;
  return (
    <div className="numbers">
      <Figure
        name={t('stay.perMonth')}
        value={value.per_month && formatMoney(value.per_month)}
        note={t('stay.usual')}
      />
      <Figure
        name={t('stay.leftPercent')}
        value={value.left_percent && `${formatNumber(value.left_percent)}%`}
        note={t('stay.usual')}
      />
      <Figure
        name={t('stay.months')}
        value={
          value.stays_months &&
          t('stay.monthsCount', { count: formatNumber(value.stays_months) })
        }
        note={value.stays_months ? t('stay.monthsHint') : t('stay.nobodyLeft')}
      />
      <Figure
        name={t('stay.lifetime')}
        value={value.lifetime && formatMoney(value.lifetime)}
        note={t('stay.lifetimeHint')}
      />
    </div>
  );
}

/** Every row is the people of one month. The paler a cell, the fewer of them are left. */
function Cohorts({ cohorts }: { cohorts: Analysis['cohorts'] }) {
  const longest = Math.max(...cohorts.map(({ stayed }) => stayed.length));
  return (
    <div className="cohorts">
      <table>
        <thead>
          <tr>
            <th scope="col">{t('stay.began')}</th>
            <th scope="col" className="number">
              {t('stay.people')}
            </th>
            {Array.from({ length: longest }, (_, index) => (
              <th scope="col" key={index}>
                {index ? t('stay.after', { count: index }) : t('stay.sameMonth')}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {cohorts.map(({ month, students, stayed }) => (
            <tr key={month}>
              <th scope="row">{formatMonth(month)}</th>
              <td className="number">{students}</td>
              {stayed.map((count, index) => {
                const share = Math.round((count / students) * 100);
                return (
                  <td
                    key={index}
                    className="cohorts__cell"
                    style={{ '--share': `${Math.round(share * 0.6)}%` } as CSSProperties}
                    title={t('stay.cell', { count, total: students })}
                  >
                    {share}%
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
