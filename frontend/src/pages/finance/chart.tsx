import type { Schema } from '@/api/client';
import { t, type Key } from '@/i18n';
import { formatMoney, formatMonth, formatNumber } from '@/i18n/format';

type Month = Schema['ProfitMonth'];

/** 12 500 000 → 12,5 */
function millions(value: number): string {
  return formatNumber(Math.round(value / 100_000) / 10);
}

/** The round number at or above the highest bar. */
export function scaleTop(highest: number): number {
  if (highest <= 0) return 1_000_000;
  const power = 10 ** Math.floor(Math.log10(highest));
  const step = [1, 2, 4, 6, 8, 10].find((one) => one * power >= highest) ?? 10;
  return step * power;
}

/** Income and expenses side by side, six months. The numbers are in the labels. */
export function MonthsChart({ months, chosen }: { months: Month[]; chosen: string }) {
  const top = scaleTop(
    Math.max(...months.flatMap(({ income, expense }) => [Number(income), Number(expense)])),
  );
  const height = (value: string) => `${Math.max(0, (Number(value) / top) * 100)}%`;
  return (
    <figure className="months-chart">
      <figcaption>
        <span data-series="income">{t('finance.income')}</span>
        <span data-series="expense">{t('finance.expense')}</span>
        <small>{t('finance.millions')}</small>
      </figcaption>
      <div className="months-chart__plot">
        <div className="months-chart__scale" aria-hidden>
          {[1, 0.5, 0].map((part) => (
            <span key={part}>{millions(top * part)}</span>
          ))}
        </div>
        <ul>
          {months.map(({ month, income, expense }) => {
            const profit = Number(income) - Number(expense);
            return (
              <li key={month} data-chosen={month === chosen || undefined} tabIndex={0}>
                <div className="months-chart__bars" aria-hidden>
                  <i data-series="income" style={{ height: height(income) }} />
                  <i data-series="expense" style={{ height: height(expense) }} />
                </div>
                <span>{t(`month.${Number(month.slice(5, 7))}` as Key)}</span>
                <div className="months-chart__tip" role="note">
                  <strong>{formatMonth(month)}</strong>
                  <span data-series="income">{formatMoney(income)}</span>
                  <span data-series="expense">{formatMoney(expense)}</span>
                  <span>
                    {t(profit < 0 ? 'finance.loss' : 'finance.profit1')}{' '}
                    {formatMoney(Math.abs(profit))}
                  </span>
                </div>
              </li>
            );
          })}
        </ul>
      </div>
    </figure>
  );
}
