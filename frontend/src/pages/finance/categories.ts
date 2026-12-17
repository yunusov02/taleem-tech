import type { Schema } from '@/api/client';
import { t } from '@/i18n';

export type Category = Schema['CashCategory'];

export const EXPENSES: Category[] = [
  'rent',
  'electricity',
  'utility',
  'internet',
  'phone',
  'tax',
  'marketing',
  'cleaning',
  'security',
  'maintenance',
  'software',
  'insurance',
  'amortization',
  'other_expense',
];
/** In the order of the cash book: what is written by hand, and by documents. */
export const CATEGORIES: Category[] = [
  'student_payment',
  'other_income',
  'salary',
  ...EXPENSES,
  'transfer',
  'owner_in',
  'owner_out',
];

export function toCategoryOptions(categories: Category[]) {
  return categories.map((value) => ({ value, label: t(`cashCategory.${value}`) }));
}

/** In the profit it is what the lessons cost, not what has been paid. */
export function profitName(category: Category): string {
  return category === 'student_payment' ? t('finance.lessons') : t(`cashCategory.${category}`);
}
