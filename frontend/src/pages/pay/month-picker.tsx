import { ChevronLeft, ChevronRight } from 'lucide-react';
import { t } from '@/i18n';
import { addMonths, formatMonth, startOfMonth, today } from '@/i18n/format';
import { IconButton } from '@/ui/button';
import { useFilters } from '@/ui/page';

/** The month is in the address, as every other filter. */
export function useMonth(): string {
  const month = useFilters().get('month');
  return /^\d{4}-(0[1-9]|1[0-2])$/.test(month) ? `${month}-01` : startOfMonth(today());
}

export function MonthPicker() {
  const filters = useFilters();
  const month = useMonth();
  const go = (count: number) => filters.set({ month: addMonths(month, count).slice(0, 7) });
  return (
    <div className="month-picker">
      <IconButton icon={ChevronLeft} label={t('month.previous')} onClick={() => go(-1)} />
      <strong>{formatMonth(month)}</strong>
      <IconButton icon={ChevronRight} label={t('month.next')} onClick={() => go(1)} />
    </div>
  );
}
