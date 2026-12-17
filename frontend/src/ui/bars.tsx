import type { ReactNode } from 'react';
import { t } from '@/i18n';
import { formatMoney, formatNumber } from '@/i18n/format';

export type BarGroup = {
  key: string;
  /** Under the bars, short. */
  label: string;
  /** Above the numbers, in full. */
  title: string;
  /** One for each series. */
  values: number[];
  isChosen?: boolean;
  /** Which of the values are not facts yet. */
  expected?: boolean[];
  more?: ReactNode;
};

/** The round number at or above the highest bar. */
export function scaleTop(highest: number): number {
  if (highest <= 0) return 1_000_000;
  const power = 10 ** Math.floor(Math.log10(highest));
  const step = [1, 2, 4, 6, 8, 10].find((one) => one * power >= highest) ?? 10;
  return step * power;
}

/** 12 500 000 → 12,5 */
function millions(value: number): string {
  return formatNumber(Math.round(value / 100_000) / 10);
}

/**
 * One or two series side by side, month by month. Every number is in the label that
 * opens over a month, by a mouse, a finger or the keyboard.
 */
export function BarChart({
  series,
  groups,
  isMoney,
}: {
  series: string[];
  groups: BarGroup[];
  isMoney?: boolean;
}) {
  const highest = Math.max(...groups.flatMap(({ values }) => values));
  const top = scaleTop(isMoney ? highest : Math.max(highest, 2));
  const show = (value: number) => (isMoney ? formatMoney(value) : formatNumber(value));
  return (
    <figure className="bar-chart">
      <figcaption>
        {/* The title of the sheet names a single series. */}
        {series.length > 1 &&
          series.map((name, index) => (
            <span key={name} data-series={index + 1}>
              {name}
            </span>
          ))}
        {isMoney && <small>{t('finance.millions')}</small>}
      </figcaption>
      <div className="bar-chart__plot">
        <div className="bar-chart__scale" aria-hidden>
          {[1, 0.5, 0].map((part) => (
            <span key={part}>{isMoney ? millions(top * part) : formatNumber(top * part)}</span>
          ))}
        </div>
        <ul>
          {groups.map(({ key, label, title, values, isChosen, expected, more }) => (
            <li key={key} data-chosen={isChosen || undefined} tabIndex={0}>
              <div className="bar-chart__bars" aria-hidden>
                {values.map((value, index) => (
                  <i
                    key={index}
                    data-series={index + 1}
                    data-expected={expected?.[index] || undefined}
                    style={{ height: `${Math.max(0, (value / top) * 100)}%` }}
                  />
                ))}
              </div>
              <span>{label}</span>
              <div className="bar-chart__tip" role="note">
                <strong>{title}</strong>
                {values.map((value, index) => (
                  <span key={index} data-series={series.length > 1 ? index + 1 : undefined}>
                    {expected?.[index] && '≈ '}
                    {show(value)}
                  </span>
                ))}
                {more && <span>{more}</span>}
              </div>
            </li>
          ))}
        </ul>
      </div>
    </figure>
  );
}
