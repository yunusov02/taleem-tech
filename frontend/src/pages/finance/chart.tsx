import type { Schema } from '@/api/client';
import { t, type Key } from '@/i18n';
import { formatMoney, formatMonth } from '@/i18n/format';
import { BarChart } from '@/ui/bars';

type Month = Schema['ProfitMonth'];

/** Income and expenses side by side, six months. */
export function MonthsChart({ months, chosen }: { months: Month[]; chosen: string }) {
  return (
    <BarChart
      isMoney
      series={[t('finance.income'), t('finance.expense')]}
      groups={months.map(({ month, income, expense }) => {
        const profit = Number(income) - Number(expense);
        const word = t(profit < 0 ? 'finance.loss' : 'finance.profit1');
        return {
          key: month,
          label: t(`month.${Number(month.slice(5, 7))}` as Key),
          title: formatMonth(month),
          values: [Number(income), Number(expense)],
          isChosen: month === chosen,
          more: `${word} ${formatMoney(Math.abs(profit))}`,
        };
      })}
    />
  );
}
