import type { Schema } from '@/api/client';
import { t, type Key } from '@/i18n';
import { formatDate, formatMoment, formatMoney } from '@/i18n/format';
import { uz } from '@/i18n/uz';

type Change = Schema['AuditRead'];

/** What can be looked for. The log has more: what is not here is shown all the same. */
export const ENTITIES = [
  'student',
  'guardian',
  'enrollment',
  'enrollment_freeze',
  'discount',
  'discount_rule',
  'payment',
  'groups',
  'group_teacher',
  'group_time',
  'lesson',
  'lesson_attendance',
  'lead',
  'lead_task',
  'campaign',
  'membership',
  'users',
  'role',
  'salary_rule',
  'payroll',
  'payroll_line',
  'cash_shift',
  'expense_template',
  'budget',
  'branch',
  'room',
  'course',
  'curriculum',
  'holiday',
  'centre',
  'centre_settings',
  'prize',
  'prize_order',
  'homework',
  'exam',
  'material',
  'certificate',
  'vacancy',
  'candidate',
  'staff_document',
  'staff_leave',
  'observation',
  'kpi_goal',
  'student_contact',
  'student_home',
  'site',
  'site_picture',
  'phone_line',
  'assistant_connection',
  'api_key',
  'webhook',
  'centre_domain',
  'instalment_plan',
] as const;

const KINDS: Record<string, string> = {
  'student.status': 'studentStatus',
  'groups.status': 'groupStatus',
  'enrollment.status': 'enrollmentStatus',
  'lesson.status': 'lessonStatus',
  'payment.status': 'paymentStatus',
  'payroll.status': 'payrollStatus',
  'lesson_attendance.status': 'attendance',
  'prize_order.status': 'orderStatus',
  'exam.kind': 'examKind',
  'candidate.stage': 'candidateStage',
  'staff_leave.kind': 'leaveKind',
  'staff_leave.status': 'leaveStatus',
  'kpi_goal.metric': 'kpi',
  'staff_attendance.status': 'attendance',
  'payment.kind': 'paymentKind',
  'discount.kind': 'discountKind',
  default_discount_kind: 'discountKind',
  'discount_rule.kind': 'discountKind',
  'salary_rule.kind': 'salaryKind',
  'payroll_line.kind': 'payrollLine',
  'lead_task.kind': 'taskKind',
  'lead_stage.kind': 'stageKind',
  'message_rule.kind': 'messageKind',
  'discount_rule.reason': 'discountReason',
  'enrollment_freeze.reason': 'freezeReason',
  gender: 'gender',
  method: 'method',
  source: 'leadSource',
  weekday: 'weekday',
  category: 'cashCategory',
  frequency: 'frequency',
  price_type: 'priceType',
  left_reason: 'leftReason',
  agreed_as: 'agreedAs',
  colour: 'siteColour',
  'centre_domain.state': 'domainState',
  lost_reason: 'lostReason',
};
const MONEY = new Set([
  'amount',
  'price',
  'budget',
  'discount',
  'opening_cash',
  'expected_cash',
  'counted_cash',
  'referral_bonus',
  'referral_welcome',
]);
const IN_COINS = new Set(['prize', 'prize_order']);
// For the program, not for people.
const HIDDEN = new Set(['created_by_id', 'deleted_at', 'media_type', 'logo_id', 'picture_id', 'prize_id', 'is_counted', 'cover_id', 'blocks', 'client_id', 'refresh_hash', 'refreshed_at', 'key_hash', 'proof', 'problem', 'checked_at']);

const isKey = (key: string): key is Key => key in uz;

export function entityName(entity: string): string {
  const key = `log.entity.${entity}`;
  return isKey(key) ? t(key) : entity;
}

function fieldName(field: string): string {
  const key = `log.field.${field}`;
  return isKey(key) ? t(key) : field;
}

export function say(change: Change, field: string, value: unknown): string {
  if (value === null || value === undefined || value === '') return t('log.empty');
  if (typeof value === 'boolean') return t(value ? 'log.yes' : 'log.no');
  if (Array.isArray(value)) return value.map(String).join(', ') || t('log.empty');
  if (typeof value === 'object') {
    const pairs = Object.entries(value).map(([key, inner]) => `${key}: ${String(inner)}`);
    return pairs.join(', ') || t('log.empty');
  }
  const text = String(value);
  if (change.names[text]) return change.names[text];
  const kind = KINDS[`${change.entity}.${field}`] ?? KINDS[field];
  if (kind && isKey(`${kind}.${text}`)) return t(`${kind}.${text}` as Key);
  if (MONEY.has(field) && !IN_COINS.has(change.entity)) return formatMoney(text);
  if (/^\d{4}-\d\d-\d\d$/.test(text)) return formatDate(text);
  if (/^\d{4}-\d\d-\d\dT/.test(text)) return formatMoment(text);
  if (/^\d\d:\d\d:\d\d$/.test(text)) return text.slice(0, 5);
  return text;
}

/** "Price: 500 000 → 600 000", or only the value of something new or deleted. */
export function describeChange(change: Change): { field: string; text: string }[] {
  const { action, old, new: after } = change;
  const fields = Object.keys(action === 'delete' && !Object.keys(after).length ? old : after);
  return fields
    .filter((field) => !HIDDEN.has(field))
    .map((field) => {
      const now = say(change, field, after[field] ?? null);
      const text =
        action === 'create'
          ? now
          : action === 'delete' && !(field in after)
            ? say(change, field, old[field])
            : `${say(change, field, old[field])} → ${now}`;
      return { field: fieldName(field), text };
    });
}
