import { formatMoney } from '@/i18n/format';

/** Money that comes or goes. A minus alone is not bad news, so it is not red. */
export function Signed({ value }: { value: string }) {
  return (
    <>
      {Number(value) > 0 && '+'}
      {formatMoney(value)}
    </>
  );
}

/** A debt is red; money on the account needs no colour. */
export function Balance({ value }: { value: string | null | undefined }) {
  if (value === null || value === undefined) return null;
  return <span className={Number(value) < 0 ? 'debt' : undefined}>{formatMoney(value)}</span>;
}
