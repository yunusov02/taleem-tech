import { keepPreviousData } from '@tanstack/react-query';
import { $api, type Schema } from '@/api/client';
import { useBranch } from '@/api/lists';
import { t } from '@/i18n';
import { formatMoney, formatMonth, formatNumber } from '@/i18n/format';
import { BarChart } from '@/ui/bars';
import { Facts, Load, Sheet } from '@/ui/page';
import { shortMonth } from './students';

type Forecast = Schema['Forecast'];

/** What this month and the next one will bring, and why we think so. */
export function ForecastTab() {
  const query = $api.useQuery(
    'get',
    '/analytics/forecast',
    { params: { query: { branch_id: useBranch() } } },
    { placeholderData: keepPreviousData },
  );
  return (
    <Load query={query}>
      {(forecast) => (
        <>
          <p className="hint-box pay-hint">{describe(forecast.usual)}</p>
          <div className="pay-columns finance-columns">
            <Sheet title={t('forecast.chart')}>
              <Chart forecast={forecast} />
            </Sheet>
            <div className="stack">
              <Months forecast={forecast} />
            </div>
          </div>
        </>
      )}
    </Load>
  );
}

function describe({ months, came, left, paid_percent: paid }: Forecast['usual']): string {
  if (!months || came === null || left === null) return t('forecast.tooEarly');
  const usual = t('forecast.usual', {
    months,
    came: formatNumber(came),
    left: formatNumber(left),
  });
  return paid === null ? usual : `${usual} ${t('forecast.usualPaid', { percent: paid })}`;
}

function Chart({ forecast }: { forecast: Forecast }) {
  const { history, this_month: now, next_month: next } = forecast;
  return (
    <>
      <BarChart
        isMoney
        series={[t('forecast.earned'), t('forecast.received')]}
        groups={[
          ...history.map(({ month, earned, received }) => ({
            key: month,
            label: shortMonth(month),
            title: formatMonth(month),
            values: [Number(earned), Number(received)],
          })),
          {
            key: now.month,
            label: shortMonth(now.month),
            title: formatMonth(now.month),
            values: [Number(now.expected), Number(now.received)],
            expected: [true, false],
          },
          {
            key: next.month,
            label: shortMonth(next.month),
            title: formatMonth(next.month),
            values: [Number(next.expected), Number(next.to_receive ?? 0)],
            expected: [true, true],
          },
        ]}
      />
      <p className="field__hint">{t('forecast.chartHint')}</p>
    </>
  );
}

function Months({
  forecast: { students, this_month: now, next_month: next },
}: {
  forecast: Forecast;
}) {
  return (
    <>
      <Sheet title={formatMonth(now.month)}>
        <Facts
          rows={[
            [t('forecast.earnedNow'), formatMoney(now.earned)],
            [t('forecast.byTheEnd'), <strong>{formatMoney(now.expected)}</strong>],
            [t('forecast.receivedNow'), formatMoney(now.received)],
            [t('forecast.studentsNow'), formatNumber(students)],
          ]}
        />
      </Sheet>
      <Sheet title={formatMonth(next.month)}>
        <Facts
          rows={[
            [t('forecast.ifNothingChanges'), formatMoney(next.if_nothing_changes)],
            [t('forecast.asUsual'), <strong>{formatMoney(next.expected)}</strong>],
            [t('forecast.toReceive'), next.to_receive && formatMoney(next.to_receive)],
            [t('forecast.studentsNext'), formatNumber(next.students)],
          ]}
        />
      </Sheet>
    </>
  );
}
