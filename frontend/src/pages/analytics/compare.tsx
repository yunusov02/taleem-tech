import { $api, api, type Schema } from '@/api/client';
import { useCan } from '@/api/me';
import { send } from '@/api/query';
import { t } from '@/i18n';
import { formatMoney, formatMonth, formatNumber } from '@/i18n/format';
import { Button } from '@/ui/button';
import { ask, useAction } from '@/ui/overlays';
import { Chip, Load, Sheet, type Tone } from '@/ui/page';

type Row = Schema['ComparedFigure'];
type Compared = Schema['CentresCompared'];

const write = (row: Row, value: string | number) =>
  row.name === 'per_student' ? formatMoney(value) : `${formatNumber(value)}%`;

/** Next to other centres, without names: only for those who take part themselves. */
export function CompareTab() {
  const query = $api.useQuery('get', '/analytics/comparison');
  return (
    <Load query={query}>
      {(data) => (data.takes_part ? <Comparison data={data} /> : <Invitation data={data} />)}
    </Load>
  );
}

function useTakingPart() {
  const { run, isBusy } = useAction();
  async function set(shares_figures: boolean) {
    const isSure = await ask(
      shares_figures
        ? {
            title: t('compare.joinSure'),
            text: t('compare.joinText'),
            action: t('compare.join'),
          }
        : {
            title: t('compare.leaveSure'),
            text: t('compare.leaveText'),
            action: t('compare.leave'),
            isDangerous: true,
          },
    );
    if (!isSure) return;
    await run(
      () => send(api.PATCH('/centre/settings', { body: { shares_figures } })),
      t(shares_figures ? 'compare.joined' : 'compare.isOut'),
    );
  }
  return { set, isBusy };
}

function Invitation({ data }: { data: Compared }) {
  const can = useCan();
  const { set, isBusy } = useTakingPart();
  return (
    <Sheet title={t('compare.title')}>
      <div className="compare-about">
        <p>{t('compare.about', { count: data.fewest })}</p>
        <p className="muted">{t('compare.privacy', { count: data.fewest })}</p>
        {can('settings.manage') ? (
          <Button variant="primary" isBusy={isBusy} onClick={() => void set(true)}>
            {t('compare.join')}
          </Button>
        ) : (
          <p className="muted">{t('compare.askDirector')}</p>
        )}
      </div>
    </Sheet>
  );
}

function Comparison({ data }: { data: Compared }) {
  const can = useCan();
  const { set, isBusy } = useTakingPart();
  const isReady = data.rows.some(({ middle }) => middle !== null);
  return (
    <Sheet
      title={t('compare.period', {
        from: formatMonth(data.first_month),
        to: formatMonth(data.last_month),
      })}
      actions={
        can('settings.manage') && (
          <Button size="small" isBusy={isBusy} onClick={() => void set(false)}>
            {t('compare.leave')}
          </Button>
        )
      }
    >
      <p className="muted">
        {isReady
          ? t('compare.ready', { count: data.centres })
          : t('compare.waiting', { fewest: data.fewest })}
      </p>
      <ul className="compared">
        {data.rows.map((row) => (
          <Figure key={row.name} row={row} />
        ))}
      </ul>
    </Sheet>
  );
}

/** Of these less is better. */
const LESS_IS_BETTER = new Set<Row['name']>(['left']);
/** Neither good nor bad by itself. */
const NEUTRAL = new Set<Row['name']>(['per_student']);

export function judge({ name, own, low, high }: Row): 'better' | 'usual' | 'worse' | null {
  if (own === null || low === null || high === null) return null;
  const value = Number(own);
  if (value >= low && value <= high) return 'usual';
  if (NEUTRAL.has(name)) return null;
  return value > high !== LESS_IS_BETTER.has(name) ? 'better' : 'worse';
}

const TONE: Record<'better' | 'usual' | 'worse', Tone> = {
  better: 'good',
  usual: 'off',
  worse: 'warn',
};

function Figure({ row }: { row: Row }) {
  const { name, own, low, middle, high } = row;
  const verdict = judge(row);
  return (
    <li>
      <div className="compared__name">
        <h3>{t(`compare.${name}`)}</h3>
        <p className="muted">{t(`compare.${name}Hint`)}</p>
      </div>
      <p className="compared__own">
        {own === null ? '–' : write(row, own)}
        {verdict && <Chip tone={TONE[verdict]}>{t(`compare.${verdict}`)}</Chip>}
      </p>
      {low !== null && middle !== null && high !== null && (
        <div className="compared__others">
          <Range
            own={own === null ? null : Number(own)}
            low={low}
            middle={middle}
            high={high}
          />
          <p>
            {t('compare.others', {
              low: write(row, low),
              high: write(row, high),
              middle: write(row, middle),
            })}
          </p>
        </div>
      )}
    </li>
  );
}

/** Where the centre stands. The words next to it say the same. */
function Range({
  own,
  low,
  middle,
  high,
}: {
  own: number | null;
  low: number;
  middle: number;
  high: number;
}) {
  const values = own === null ? [low, high] : [low, high, own];
  const [least, most] = [Math.min(...values), Math.max(...values)];
  const air = Math.max((most - least) * 0.25, 1);
  const place = (value: number) =>
    `${((value - least + air) / (most - least + 2 * air)) * 100}%`;
  return (
    <div className="range" aria-hidden>
      <span
        className="range__usual"
        style={{ left: place(low), right: `calc(100% - ${place(high)})` }}
      />
      <span className="range__middle" style={{ left: place(middle) }} />
      {own !== null && <span className="range__own" style={{ left: place(own) }} />}
    </div>
  );
}
