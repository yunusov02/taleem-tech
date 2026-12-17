import type { ReactNode } from 'react';
import type { Schema } from '@/api/client';
import { t } from '@/i18n';
import { formatDayMonth, formatMoney } from '@/i18n/format';
import { Balance } from '@/ui/money';
import { Chip, Sheet } from '@/ui/page';
import { quantityText, ruleText } from './rule-text';

type Payroll = Schema['PayrollRead'];
type Line = Payroll['lines'][number];
type Earning = Schema['EarningRead'];

export const STATUS_TONE = { draft: 'off', approved: 'info', paid: 'good' } as const;

export function lineTitle(line: Line): string {
  if (line.group) return line.group.name;
  return t(`payrollLine.${line.kind}`);
}

function lineNote(line: Line): string {
  const parts = [
    line.rule && ruleText(line.rule),
    line.rule && quantityText(line.rule.kind, line.quantity),
    line.kind === 'correction' && line.earned_for && t('pay.correctionOf', {
      month: t(`month.${Number(line.earned_for.slice(5, 7))}` as 'month.1'),
    }),
    line.description,
  ];
  return parts.filter(Boolean).join(', ');
}

/** The pay sheet: what is added, what is taken off, what is left. */
export function PaySheet({
  payroll,
  action,
}: {
  payroll: Payroll;
  action?: (line: Line) => ReactNode;
}) {
  return (
    <ul className="pay-lines">
      {payroll.lines.map((line) => (
        <li key={line.id}>
          <div>
            {lineTitle(line)}
            <small>{lineNote(line)}</small>
          </div>
          {action?.(line)}
          <span>{formatMoney(line.amount)}</span>
        </li>
      ))}
      <li className="pay-lines__total">
        <div>{t('pay.inHand')}</div>
        <Balance value={payroll.total} />
      </li>
    </ul>
  );
}

/** Every lesson and every student behind the numbers. */
export function Breakdown({ earnings }: { earnings: Earning[] }) {
  return (
    <Sheet title={t('pay.byLesson')} isFlush>
      {earnings
        .filter(({ lessons }) => lessons.length)
        .map((earning) => (
          <Group key={`${earning.group?.id} ${ruleText(earning.rule)}`} earning={earning} />
        ))}
    </Sheet>
  );
}

function Group({ earning }: { earning: Earning }) {
  const { rule, group, lessons, students, amount, quantity } = earning;
  return (
    <details className="pay-group">
      <summary>
        <span>
          {group?.name}
          <small>{[ruleText(rule), quantityText(rule.kind, quantity)].filter(Boolean).join(', ')}</small>
        </span>
        <strong>{formatMoney(amount)}</strong>
      </summary>
      <div className="pay-group__body">
        <section>
          <h3>{t('pay.lessons')}</h3>
          <ul>
            {lessons.map((lesson) => (
              <li key={lesson.id}>
                <span>
                  {formatDayMonth(lesson.starts_at)}
                  {lesson.is_substitute && <Chip>{t('pay.substitute')}</Chip>}
                </span>
                <span className="muted">{t('pay.came', { count: lesson.students })}</span>
                <span>{formatMoney(Math.round(Number(lesson.amount)))}</span>
              </li>
            ))}
          </ul>
        </section>
        {students.length > 0 && (
          <section>
            <h3>{t('pay.students')}</h3>
            <ul>
              {students.map((student, index) => (
                <li key={index}>
                  <span>{student.name}</span>
                  <span>{formatMoney(Math.round(Number(student.amount)))}</span>
                </li>
              ))}
            </ul>
          </section>
        )}
      </div>
    </details>
  );
}
