import { language, t, type Key } from './index';

// The centre works by Tashkent time, wherever the browser is. There is no summer time.
const OFFSET = '+05:00';
const OFFSET_MS = 5 * 60 * 60 * 1000;
const DAY_MS = 24 * 60 * 60 * 1000;

export const WEEKDAYS = [
  'monday',
  'tuesday',
  'wednesday',
  'thursday',
  'friday',
  'saturday',
  'sunday',
] as const;

// --- days: "2026-12-16" ---------------------------------------------------

export function localDay(instant: string | number | Date): string {
  return new Date(new Date(instant).getTime() + OFFSET_MS).toISOString().slice(0, 10);
}

export function today(): string {
  return localDay(Date.now());
}

export function addDays(day: string, count: number): string {
  return new Date(Date.parse(day) + count * DAY_MS).toISOString().slice(0, 10);
}

/** 0 is Monday. */
export function weekdayIndex(day: string): number {
  return (new Date(day).getUTCDay() + 6) % 7;
}

export function weekdayOf(day: string) {
  return WEEKDAYS[weekdayIndex(day)] ?? 'monday';
}

export function startOfWeek(day: string): string {
  return addDays(day, -weekdayIndex(day));
}

export function startOfMonth(day: string): string {
  return `${day.slice(0, 7)}-01`;
}

export function addMonths(day: string, count: number): string {
  const date = new Date(startOfMonth(day));
  date.setUTCMonth(date.getUTCMonth() + count);
  return date.toISOString().slice(0, 10);
}

/** The instant at which the clock in Tashkent shows this time. */
export function instant(day: string, time: string): string {
  return `${day}T${time.slice(0, 5)}:00${OFFSET}`;
}

// --- text -----------------------------------------------------------------

/** 16.12.2026 */
export function formatDate(value: string): string {
  const day = value.length > 10 ? localDay(value) : value;
  return day.split('-').reverse().join('.');
}

/** 14:30, from an instant or from "14:30:00" */
export function formatTime(value: string): string {
  if (!value.includes('T')) return value.slice(0, 5);
  return new Date(Date.parse(value) + OFFSET_MS).toISOString().slice(11, 16);
}

/** Chorshanba, 16-dekabr */
export function formatDay(day: string): string {
  return `${t(`weekday.${weekdayOf(day)}`)}, ${formatDayMonth(day)}`;
}

/** 16-dekabr */
export function formatDayMonth(value: string): string {
  const day = value.length > 10 ? localDay(value) : value;
  const month = t(`monthOf.${Number(day.slice(5, 7))}` as Key);
  return language === 'ru'
    ? `${Number(day.slice(8))} ${month}`
    : `${Number(day.slice(8))}-${month}`;
}

/** 1:35 of a conversation */
export function formatLength(seconds: number): string {
  const two = (part: number) => String(Math.floor(part)).padStart(2, '0');
  const [hours, minutes] = [Math.floor(seconds / 3600), (seconds % 3600) / 60];
  const rest = two(seconds % 60);
  return hours ? `${hours}:${two(minutes)}:${rest}` : `${Math.floor(minutes)}:${rest}`;
}

/** Dekabr 2026 */
export function formatMonth(day: string): string {
  return `${t(`month.${Number(day.slice(5, 7))}` as Key)} ${day.slice(0, 4)}`;
}

/** Bugun, 14:30 */
export function formatMoment(value: string): string {
  const day = localDay(value);
  const now = today();
  const name =
    day === now
      ? t('day.today')
      : day === addDays(now, 1)
        ? t('day.tomorrow')
        : day === addDays(now, -1)
          ? t('day.yesterday')
          : day.slice(0, 4) === now.slice(0, 4)
            ? formatDayMonth(day)
            : formatDate(day);
  return `${name}, ${formatTime(value)}`;
}

const digits = new Intl.NumberFormat('fr-FR', { maximumFractionDigits: 2 });

/** 1 250 000 with spaces that do not break the line */
export function formatNumber(value: string | number): string {
  return digits.format(Number(value)).replace(/[\s ]/g, ' ').replace('-', '−');
}

export function formatMoney(value: string | number): string {
  return t('money', { amount: formatNumber(value) });
}

/** +998 90 123 45 67. People also type it without the code. */
export function formatPhone(value: string): string {
  const typed = value.replace(/[^\d+]/g, '');
  const uzbek = /^(?:\+?998)?(\d\d)(\d{3})(\d\d)(\d\d)$/.exec(typed);
  return uzbek ? `+998 ${uzbek.slice(1).join(' ')}` : value;
}
