import { t, type Key } from '@/i18n';
import { formatDate } from '@/i18n/format';
import type { ErrorBody, Schema } from './client';

export function isErrorBody(error: unknown): error is ErrorBody {
  return typeof error === 'object' && error !== null && 'code' in error;
}

export function hasCode(error: unknown, ...codes: ErrorBody['code'][]): boolean {
  return isErrorBody(error) && codes.includes(error.code);
}

function readable(name: string, value: unknown): string {
  const text = String(value);
  if (name === 'what') return t(`error.what.${text}` as Key);
  if (name === 'status') return t(`payrollStatus.${text}` as Key);
  if (/^\d{4}-\d\d-\d\d$/.test(text)) return formatDate(text);
  if (name === 'when') return t(`weekday.${text}` as Key);
  return text;
}

/** What to tell the person: what happened and what they can do. */
export function problem(error: unknown): string {
  if (!isErrorBody(error)) return t('error.offline');
  const rule = String(error.details?.rule ?? '');
  if (error.code === 'already_exists' && rule.includes('phone')) return t('error.phone_taken');
  if (error.code === 'already_exists' && rule.includes('username')) return t('error.username_taken');
  const key: Key = `error.${error.code}`;
  if (t(key) === key) return t('error.unexpected');
  const details = Object.entries(error.details ?? {});
  return t(
    key,
    Object.fromEntries(details.map(([name, value]) => [name, readable(name, value)])),
  );
}

/** What is wrong with one cell or row of a file: a rule of a field, or of the centre. */
export function rowProblem(error: Schema['RowError']): string {
  const key = `field.${error.code}` as Key;
  if (t(key) !== key) return t(key);
  const message = problem(error);
  return message === t('error.unexpected') ? t('field.wrong') : message;
}

/** Messages for the fields of a form, by the name of the field. */
export function fieldProblems(error: unknown): Record<string, string> {
  if (!isErrorBody(error)) return {};
  return Object.fromEntries(
    (error.fields ?? []).map(({ field, code }) => {
      const key = (field.endsWith('phone_number') ? 'field.phone' : `field.${code}`) as Key;
      const text = t(key);
      return [field, text === key ? t('field.wrong') : text];
    }),
  );
}
