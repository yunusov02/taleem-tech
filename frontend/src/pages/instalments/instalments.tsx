import { Check, Pencil, SplitSquareHorizontal, Trash2 } from 'lucide-react';
import { useState } from 'react';
import { $api, api, type Schema } from '@/api/client';
import { useCan } from '@/api/me';
import { send } from '@/api/query';
import { t } from '@/i18n';
import { addDays, formatDate, formatDayMonth, formatMoney, today } from '@/i18n/format';
import { Button } from '@/ui/button';
import { Dialog } from '@/ui/dialog';
import {
  cleanNumber,
  FormBody,
  groupDigits,
  MoneyField,
  orNull,
  plainNumber,
  SelectField,
  TextField,
  useForm,
} from '@/ui/form';
import { Menu } from '@/ui/menu';
import { ask, toast, useAction } from '@/ui/overlays';
import { Chip } from '@/ui/page';
import { divide, sumOf, type Part, type Rhythm } from './divide';

type Plan = Schema['FamilyPlan'];

const RHYTHMS: Rhythm[] = ['month', 'two_weeks', 'week'];
const MOST = 12;

/** Under the balance of a student: in which parts the debt is paid, or a way to agree. */
export function Instalments({ studentId, balance }: { studentId: string; balance: string }) {
  const canAgree = useCan()('prices.manage');
  const { run } = useAction();
  const [isOpen, setOpen] = useState(false);
  const { data: plan } = $api.useQuery('get', '/students/{student_id}/instalments', {
    params: { path: { student_id: studentId } },
  });
  const debt = plainNumber(balance.startsWith('-') ? balance.slice(1) : '0');
  const owes = Number(debt) > 0;
  if (plan === undefined || (!plan && !(owes && canAgree))) return null;

  async function giveUp() {
    const isSure = await ask({
      title: t('instalment.removeSure'),
      text: t('instalment.removeText'),
      action: t('instalment.remove'),
      isDangerous: true,
    });
    const params = { path: { student_id: studentId } };
    if (isSure)
      await run(
        () => send(api.DELETE('/students/{student_id}/instalments', { params })),
        t('instalment.removed'),
      );
  }

  return (
    <div className="instalments">
      {plan ? (
        <>
          <div className="instalments__head">
            <h3>{t('instalment.title')}</h3>
            {canAgree && (
              <Menu
                label={t('action.manage')}
                actions={[
                  ...(owes
                    ? [
                        {
                          label: t('instalment.again'),
                          icon: Pencil,
                          onSelect: () => setOpen(true),
                        },
                      ]
                    : []),
                  {
                    label: t('instalment.remove'),
                    icon: Trash2,
                    isDangerous: true,
                    onSelect: giveUp,
                  },
                ]}
              />
            )}
          </div>
          <Parts plan={plan} />
          {plan.note && <p className="muted">{plan.note}</p>}
        </>
      ) : (
        <div>
          <Button size="small" icon={SplitSquareHorizontal} onClick={() => setOpen(true)}>
            {t('instalment.divide')}
          </Button>
        </div>
      )}
      {isOpen && (
        <PlanDialog studentId={studentId} debt={debt} onClose={() => setOpen(false)} />
      )}
    </div>
  );
}

/** Also for the family, in its cabinet. */
export function Parts({ plan }: { plan: Plan }) {
  return (
    <ol className="instalments__parts">
      {plan.parts.map(({ due_on, amount, paid }) => {
        const left = Number(amount) - Number(paid);
        const isLate = left > 0 && due_on < today();
        return (
          <li key={due_on} data-paid={left === 0 || undefined}>
            <span>{formatDate(due_on)}</span>
            <strong>{formatMoney(amount)}</strong>
            {left === 0 && (
              <small className="instalments__paid">
                <Check aria-hidden />
                {t('instalment.paid')}
              </small>
            )}
            {isLate && <Chip tone="bad">{t('instalmentState.late')}</Chip>}
            {left > 0 && Number(paid) > 0 && (
              <small className="instalments__left">
                {t('instalment.left', { amount: formatMoney(left) })}
              </small>
            )}
          </li>
        );
      })}
    </ol>
  );
}

/** One line for a list of debtors. */
export function PlanNote({ plan }: { plan: Schema['PlanBrief'] }) {
  if (plan.state === 'late')
    return (
      <span className="instalments__note">
        <Chip tone="bad">{t('instalmentState.late')}</Chip>
        {formatMoney(plan.late)}
      </span>
    );
  if (!plan.next_on) return null; // all of it is paid, what is owed now is something else
  return (
    <span className="instalments__note">
      {t('instalment.next', {
        day: formatDayMonth(plan.next_on),
        amount: formatMoney(plan.next_amount ?? 0),
      })}
    </span>
  );
}

function PlanDialog({
  studentId,
  debt,
  onClose,
}: {
  studentId: string;
  debt: string;
  onClose: () => void;
}) {
  const start = {
    amount: debt,
    count: '3',
    first: addDays(today(), 7),
    rhythm: 'month' as Rhythm,
  };
  const deal = ({ amount, count, first, rhythm }: typeof start) =>
    divide(amount, Number(count), first, rhythm);
  const form = useForm(
    { ...start, note: '', parts: deal(start) as Part[] },
    async ({ parts, note }) => {
      const params = { path: { student_id: studentId } };
      const body = { parts, note: orNull(note) };
      await send(api.PUT('/students/{student_id}/instalments', { params, body }));
      toast(t('instalment.agreed'));
      onClose();
    },
  );
  const { values } = form;
  // Every change of the rule divides anew; single parts can be changed after that.
  const ruled = {
    ...form,
    set: (changes: Partial<typeof values>) =>
      form.set({ ...changes, parts: deal({ ...values, ...changes }) }),
  };
  const change = (index: number, part: Partial<Part>) =>
    form.set({
      parts: values.parts.map((old, at) => (at === index ? { ...old, ...part } : old)),
    });
  const sum = sumOf(values.parts);
  const rest = Number(debt) - sum;

  return (
    <Dialog title={t('instalment.dialog')} onClose={onClose}>
      <FormBody form={form} action={t('instalment.agree')} onCancel={onClose}>
        <MoneyField
          form={ruled}
          name="amount"
          label={t('instalment.amount')}
          hint={t('payment.debt', { amount: formatMoney(debt) })}
        />
        <div className="form-row">
          <SelectField
            form={ruled}
            name="count"
            label={t('instalment.count')}
            options={Array.from({ length: MOST }, (_, index) => ({
              value: String(index + 1),
              label: String(index + 1),
            }))}
          />
          <SelectField
            form={ruled}
            name="rhythm"
            label={t('instalment.rhythm')}
            options={RHYTHMS.map((value) => ({
              value,
              label: t(`instalmentRhythm.${value}`),
            }))}
          />
          <TextField
            form={ruled}
            name="first"
            label={t('instalment.first')}
            type="date"
            min={today()}
          />
        </div>
        <fieldset className="field instalments__edit">
          <legend>{t('instalment.parts')}</legend>
          {values.parts.map(({ due_on, amount }, index) => (
            <div key={index}>
              <input
                type="date"
                required
                min={index ? addDays(values.parts[index - 1]?.due_on || today(), 1) : today()}
                aria-label={t('instalment.partDay', { number: index + 1 })}
                value={due_on}
                onChange={({ target }) => change(index, { due_on: target.value })}
              />
              <input
                required
                inputMode="decimal"
                autoComplete="off"
                aria-label={t('instalment.partAmount', { number: index + 1 })}
                value={groupDigits(amount)}
                onChange={({ target }) => change(index, { amount: cleanNumber(target.value) })}
              />
            </div>
          ))}
          <p className={rest < 0 ? 'field__error' : 'field__hint'} role="status">
            {t('instalment.sum', { amount: formatMoney(sum) })}{' '}
            {rest > 0 && t('instalment.rest', { amount: formatMoney(rest) })}
            {rest < 0 && t('instalment.over', { amount: formatMoney(-rest) })}
          </p>
        </fieldset>
        <TextField
          form={form}
          name="note"
          label={t('common.note')}
          maxLength={500}
          isOptional
        />
      </FormBody>
    </Dialog>
  );
}
