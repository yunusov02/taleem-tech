import { addDays, addMonths, startOfMonth } from '@/i18n/format';

export type Rhythm = 'month' | 'two_weeks' | 'week';
export type Part = { due_on: string; amount: string };

const DAYS: Record<Exclude<Rhythm, 'month'>, number> = { week: 7, two_weeks: 14 };
const ROUND = 1000; // nobody likes to pay 183 334 so'm

/** The same day of a later month, or its last day. */
function monthsLater(day: string, count: number): string {
  const month = addMonths(startOfMonth(day), count);
  const last = addDays(addMonths(month, 1), -1);
  return [`${month.slice(0, 8)}${day.slice(8)}`, last].sort()[0] as string;
}

/** Equal round parts; what does not divide is in the last one, so it is the smallest. */
export function divide(amount: string, count: number, first: string, rhythm: Rhythm): Part[] {
  const whole = Number(amount);
  if (!whole || !first || count < 1) return [];
  const exact = whole / count;
  const round = Math.ceil(exact / ROUND) * ROUND;
  const one = round * (count - 1) < whole ? round : Math.floor(exact);
  return Array.from({ length: count }, (_, index) => ({
    due_on:
      rhythm === 'month' ? monthsLater(first, index) : addDays(first, index * DAYS[rhythm]),
    amount: String(index < count - 1 ? one : Number((whole - one * (count - 1)).toFixed(2))),
  }));
}

export const sumOf = (parts: Part[]) =>
  parts.reduce((sum, { amount }) => sum + Number(amount || 0), 0);
