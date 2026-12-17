import type { Schema } from '@/api/client';
import { t } from '@/i18n';
import { formatMoney, formatNumber } from '@/i18n/format';

export type Kind = Schema['SalaryKind'];
export const KINDS: Kind[] = [
  'fixed',
  'percent',
  'percent_paid',
  'per_lesson',
  'per_hour',
  'per_student',
  'per_visit',
];

export function isPercent(kind: Kind): boolean {
  return kind === 'percent' || kind === 'percent_paid';
}

/** "40% of the price of the lessons" */
export function ruleText({ kind, value }: Schema['RuleName']): string {
  return t(`salaryRule.${kind}`, {
    value: isPercent(kind) ? `${formatNumber(value)}%` : formatMoney(value),
  });
}

/** How much of it there was: "13 lessons". Nothing for a whole month of a fixed pay. */
export function quantityText(kind: Kind, quantity: string | null): string | null {
  if (quantity === null || (kind === 'fixed' && Number(quantity) === 1)) return null;
  const value =
    kind === 'fixed'
      ? `${formatNumber(Math.round(Number(quantity) * 100))}%`
      : isPercent(kind)
        ? formatMoney(Math.round(Number(quantity)))
        : formatNumber(quantity);
  return t(`salaryQuantity.${kind}`, { value });
}
