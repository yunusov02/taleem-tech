import { keepPreviousData } from '@tanstack/react-query';
import { useState } from 'react';
import { $api, type Schema } from '@/api/client';
import { useBranch } from '@/api/lists';
import { useCan } from '@/api/me';
import { t } from '@/i18n';
import { formatMoney, formatMonth, formatNumber } from '@/i18n/format';
import { MonthPicker, useMonth } from '@/pages/pay/month-picker';
import { Button } from '@/ui/button';
import { Empty, Load, Sheet } from '@/ui/page';
import { Table } from '@/ui/table';
import { BudgetDialog } from './budget';
import { profitName } from './categories';
import { MonthsChart } from './chart';

type Report = Schema['ProfitRead'];
type Row = Report['rows'][number];

/** Good news and bad news of the plan: more income is good, more expenses are not. */
function PlanDifference({ row }: { row: Row }) {
  if (row.plan === null) return null;
  const difference = Number(row.amount) - Number(row.plan);
  if (!difference) return <>{formatMoney(0)}</>;
  const isBad = row.is_income ? difference < 0 : difference > 0;
  return (
    <span className={isBad ? 'debt' : undefined}>
      {difference > 0 && '+'}
      {formatMoney(difference)}
    </span>
  );
}

export function Profit() {
  const month = useMonth();
  const branch = useBranch();
  const canManage = useCan()('finance.manage');
  const [isPlanning, setPlanning] = useState(false);
  const query = $api.useQuery(
    'get',
    '/finance/profit',
    { params: { query: { month, branch_id: branch } } },
    { placeholderData: keepPreviousData },
  );
  return (
    <>
      <div className="filters">
        <MonthPicker />
        {canManage && query.data && (
          <Button onClick={() => setPlanning(true)}>{t('budget.title')}</Button>
        )}
      </div>
      <Load query={query}>
        {(report) => (
          <>
            <Totals report={report} />
            {Number(report.common_salaries) > 0 && (
              <p className="hint-box pay-hint">
                {t('finance.commonSalaries', { amount: formatMoney(report.common_salaries) })}
              </p>
            )}
            <div className="pay-columns finance-columns">
              <Sheet title={formatMonth(report.month)} isFlush>
                {report.rows.length ? (
                  <Table
                    rows={report.rows}
                    rowKey={(row) => row.category}
                    columns={[
                      { title: t('finance.item'), cell: (row) => profitName(row.category) },
                      {
                        title: t('finance.actual'),
                        cell: (row) => formatMoney(row.amount),
                        isNumber: true,
                      },
                      {
                        title: t('finance.plan'),
                        cell: (row) =>
                          row.plan && (
                            <>
                              <span className="narrow-only">{t('finance.plan')} </span>
                              {formatMoney(row.plan)}
                            </>
                          ),
                        isNumber: true,
                      },
                      {
                        title: t('finance.difference'),
                        cell: (row) => <PlanDifference row={row} />,
                        isNumber: true,
                      },
                      {
                        title: t('finance.previous'),
                        cell: (row) => formatMoney(row.previous),
                        isNumber: true,
                        isWideOnly: true,
                      },
                    ]}
                  />
                ) : (
                  <Empty text={t('finance.empty')} />
                )}
              </Sheet>
              <Sheet title={t('finance.byMonth')}>
                <MonthsChart months={report.months} chosen={report.month} />
              </Sheet>
            </div>
            {isPlanning && (
              <BudgetDialog report={report} branch={branch} onClose={() => setPlanning(false)} />
            )}
          </>
        )}
      </Load>
    </>
  );
}

function Totals({ report }: { report: Report }) {
  const income = Number(report.income);
  const profit = Number(report.profit);
  return (
    <div className="numbers">
      <div className="numbers__item">
        <span>{t('finance.income')}</span>
        <strong>{formatMoney(report.income)}</strong>
        <small>{t('finance.received', { amount: formatMoney(report.received) })}</small>
      </div>
      <div className="numbers__item">
        <span>{t('finance.expense')}</span>
        <strong>{formatMoney(report.expense)}</strong>
      </div>
      <div className="numbers__item">
        <span>{t(profit < 0 ? 'finance.loss' : 'finance.profit1')}</span>
        <strong className={profit < 0 ? 'debt' : undefined}>{formatMoney(Math.abs(profit))}</strong>
        {income > 0 && (
          <small>
            {t('finance.margin', { percent: formatNumber(Math.round((profit / income) * 100)) })}
          </small>
        )}
      </div>
    </div>
  );
}
