import { t } from '@/i18n';
import { useFilters } from '@/ui/page';

/** Two days in the address. Without them the server takes this month. */
export function usePeriod() {
  const filters = useFilters();
  return { day_from: filters.sent('from'), day_to: filters.sent('to') };
}

export function PeriodFilter({ first, last }: { first: string; last: string }) {
  const filters = useFilters();
  const from = filters.get('from') || first;
  const to = filters.get('to') || last;
  return (
    <>
      <input
        type="date"
        className="filter"
        aria-label={t('payment.dayFrom')}
        title={t('payment.dayFrom')}
        value={from}
        max={to}
        onChange={(event) => filters.set({ from: event.target.value })}
      />
      <input
        type="date"
        className="filter"
        aria-label={t('payment.dayTo')}
        title={t('payment.dayTo')}
        value={to}
        min={from}
        onChange={(event) => filters.set({ to: event.target.value })}
      />
    </>
  );
}
