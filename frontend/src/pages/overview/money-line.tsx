import { useState } from 'react';
import { t } from '@/i18n';
import { formatDayMonth, formatMoney } from '@/i18n/format';
import { scaleTop } from '@/pages/finance/chart';
import { placeOf, pointsOf } from './line';

/**
 * The money of the month as it comes in, beside the month before. A finger on the
 * chart chooses a day; until then the numbers are of today.
 */
export function MoneyLine({
  received,
  before,
  today,
}: {
  received: number[];
  before: number[];
  today: string;
}) {
  const [chosen, setChosen] = useState<number | null>(null);
  const days = Math.max(received.length, before.length);
  const top = scaleTop(Math.max(...received, ...before));
  const last = received.length - 1;
  const index = chosen ?? last;
  const now = received[index];
  const then = before[Math.min(index, before.length - 1)] ?? 0;
  const day = `${today.slice(0, 8)}${String(index + 1).padStart(2, '0')}`;
  const said = [
    formatDayMonth(day),
    now !== undefined && `${t('overview.thisMonth')} ${formatMoney(now)}`,
    `${t('overview.lastMonth')} ${formatMoney(then)}`,
  ]
    .filter(Boolean)
    .join(', ');

  return (
    <figure className="money-line">
      <figcaption>
        <span>
          {now === undefined
            ? t('overview.day', { day: index + 1 })
            : t('overview.untilDay', { day: formatDayMonth(day) })}
        </span>
        {now !== undefined && (
          <span data-series="now">
            {t('overview.thisMonth')} <strong>{formatMoney(now)}</strong>
          </span>
        )}
        <span data-series="then">
          {t('overview.lastMonth')} <strong>{formatMoney(then)}</strong>
        </span>
      </figcaption>
      <div className="money-line__plot">
        <svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden>
          <polyline data-series="then" points={pointsOf(before, days, top)} />
          <polyline data-series="now" points={pointsOf(received, days, top)} />
        </svg>
        <i className="money-line__cursor" style={{ left: `${placeOf(index, days)}%` }} />
        {now !== undefined && (
          <i
            className="money-line__dot"
            style={{ left: `${placeOf(index, days)}%`, bottom: `${(now / top) * 100}%` }}
          />
        )}
        {/* Works with a finger, a mouse and the arrow keys alike. */}
        <input
          type="range"
          min={0}
          max={days - 1}
          value={index}
          aria-label={t('overview.chooseDay')}
          aria-valuetext={said}
          onChange={(event) => setChosen(Number(event.target.value))}
          onPointerMove={(event) => {
            if (event.pointerType !== 'mouse') return;
            const { left, width } = event.currentTarget.getBoundingClientRect();
            const place = Math.round(((event.clientX - left) / width) * (days - 1));
            setChosen(Math.min(days - 1, Math.max(0, place)));
          }}
          onPointerLeave={() => setChosen(null)}
        />
      </div>
      <div className="money-line__days" aria-hidden>
        <span>1</span>
        <span>{Math.round(days / 2)}</span>
        <span>{days}</span>
      </div>
    </figure>
  );
}
