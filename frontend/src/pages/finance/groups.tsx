import { keepPreviousData } from '@tanstack/react-query';
import { $api } from '@/api/client';
import { useBranch } from '@/api/lists';
import { t } from '@/i18n';
import { formatMoney, formatNumber } from '@/i18n/format';
import { MonthPicker, useMonth } from '@/pages/pay/month-picker';
import { Balance } from '@/ui/money';
import { Empty, Load, Sheet } from '@/ui/page';
import { Table } from '@/ui/table';

/** What every group brings in, the worst one first. */
export function GroupProfits() {
  const month = useMonth();
  const query = $api.useQuery(
    'get',
    '/finance/groups',
    { params: { query: { month, branch_id: useBranch() } } },
    { placeholderData: keepPreviousData },
  );
  return (
    <>
      <div className="filters">
        <MonthPicker />
      </div>
      <Load query={query}>
        {({ groups, common }) => (
          <>
            {groups.length > 0 && (
              <p className="hint-box pay-hint">
                {t('finance.commonHint', { amount: formatMoney(Math.round(Number(common))) })}
              </p>
            )}
            <Sheet isFlush>
              {groups.length ? (
                <Table
                  rows={groups}
                  rowKey={(row) => row.id}
                  to={(row) => `/groups/${row.id}`}
                  columns={[
                    { title: t('finance.group'), cell: (row) => row.name },
                    {
                      title: t('finance.students'),
                      cell: (row) =>
                        row.max_students
                          ? `${formatNumber(row.students)} / ${formatNumber(row.max_students)}`
                          : formatNumber(row.students),
                      isWideOnly: true,
                    },
                    {
                      title: t('finance.lessons'),
                      cell: (row) => (
                        <>
                          <span className="narrow-only">{t('finance.lessons')} </span>
                          {formatMoney(row.income)}
                        </>
                      ),
                    },
                    {
                      title: t('finance.teacher'),
                      cell: (row) => (
                        <>
                          <span className="narrow-only">{t('finance.teacher')} </span>
                          {formatMoney(row.teacher)}
                        </>
                      ),
                    },
                    {
                      title: t('finance.common'),
                      cell: (row) => formatMoney(row.common),
                      isWideOnly: true,
                    },
                    {
                      title: t('finance.profit1'),
                      cell: (row) => <Balance value={row.profit} />,
                      isNumber: true,
                    },
                  ]}
                />
              ) : (
                <Empty text={t('finance.noGroups')} />
              )}
            </Sheet>
          </>
        )}
      </Load>
    </>
  );
}
