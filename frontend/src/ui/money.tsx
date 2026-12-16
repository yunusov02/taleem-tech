import { formatMoney } from '@/i18n/format';

/** A debt is red; money on the account needs no colour. */
export function Balance({ value }: { value: string | null | undefined }) {
  if (value === null || value === undefined) return null;
  return <span className={Number(value) < 0 ? 'debt' : undefined}>{formatMoney(value)}</span>;
}
