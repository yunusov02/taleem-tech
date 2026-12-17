import { Trash2 } from 'lucide-react';
import { api, type Schema } from '@/api/client';
import { useBranches, useColleagues, useDefaultBranch } from '@/api/lists';
import { send } from '@/api/query';
import { t } from '@/i18n';
import { formatMonth, formatMoney } from '@/i18n/format';
import { METHODS } from '@/pages/payments/payment-dialog';
import { Button, IconButton } from '@/ui/button';
import { Dialog } from '@/ui/dialog';
import {
  ChoiceField,
  cleanNumber,
  FormBody,
  groupDigits,
  MoneyField,
  orNull,
  plainNumber,
  SelectField,
  TextField,
  toOptions,
  useForm,
  type Form,
  type Text,
} from '@/ui/form';
import { toast } from '@/ui/overlays';

type Method = Schema['PaymentMethod'];
type Payroll = Schema['PayrollRead'];
// Nobody is paid through Payme, Click or Uzum.
const PAY_METHODS = METHODS.filter((method) => ['transfer', 'cash', 'terminal'].includes(method));

type Source = { method: Method; branch_id: string };

function MoneySource<Values extends Source>({ form }: { form: Form<Values> }) {
  const branches = useBranches();
  return (
    <>
      <ChoiceField
        form={form}
        name={'method' as Text<Values>}
        label={t('payment.method')}
        options={PAY_METHODS.map((value) => ({ value, label: t(`method.${value}`) }))}
      />
      {branches.length > 1 && (
        <SelectField
          form={form}
          name={'branch_id' as Text<Values>}
          label={t('pay.branch')}
          options={toOptions(branches)}
        />
      )}
    </>
  );
}

/** Pays one person, or everybody who is approved in this month. */
export function PayDialog({
  payroll,
  month,
  total,
  onClose,
}: {
  payroll?: Payroll;
  month: string;
  total: string | number;
  onClose: () => void;
}) {
  const form = useForm<Source>(
    { method: 'transfer', branch_id: useDefaultBranch() },
    async (source) => {
      if (payroll)
        await send(
          api.POST('/payrolls/{payroll_id}/pay', {
            params: { path: { payroll_id: payroll.id } },
            body: source,
          }),
        );
      else await send(api.POST('/payrolls/pay', { body: { ...source, period: month } }));
      toast(t('pay.paid'));
      onClose();
    },
  );
  return (
    <Dialog title={payroll ? payroll.staff.name : formatMonth(month)} onClose={onClose}>
      <FormBody form={form} action={t('pay.pay')} onCancel={onClose}>
        <p className="balance-line">
          <span>{t('pay.inHand')}</span>
          <span>{formatMoney(total)}</span>
        </p>
        <MoneySource form={form} />
      </FormBody>
    </Dialog>
  );
}

export function AdvanceDialog({
  staffId,
  month,
  onClose,
}: {
  staffId?: string;
  month: string;
  onClose: () => void;
}) {
  const colleagues = useColleagues();
  const form = useForm(
    {
      staff_id: staffId ?? '',
      amount: '',
      method: 'cash' as Method,
      branch_id: useDefaultBranch(),
      description: '',
    },
    async ({ description, ...values }) => {
      await send(
        api.POST('/payrolls/advances', {
          body: { ...values, period: month, description: orNull(description) },
        }),
      );
      toast(t('pay.advanceGiven'));
      onClose();
    },
  );
  return (
    <Dialog title={t('pay.giveAdvance')} onClose={onClose}>
      <FormBody form={form} action={t('pay.giveAdvance')} onCancel={onClose}>
        <p className="muted">{t('pay.advanceHint', { month: formatMonth(month) })}</p>
        {!staffId && (
          <SelectField
            form={form}
            name="staff_id"
            label={t('pay.person')}
            options={toOptions(colleagues)}
          />
        )}
        <MoneyField form={form} name="amount" label={t('common.amount')} autoFocus={!!staffId} />
        <MoneySource form={form} />
        <TextField form={form} name="description" label={t('common.note')} isOptional />
      </FormBody>
    </Dialog>
  );
}

type Extra = { kind: 'base' | 'bonus' | 'penalty'; amount: string; description: string };
const EXTRAS = ['bonus', 'penalty', 'base'] as const;

/** What the system cannot count. All of it is sent together. */
export function ExtrasDialog({ payroll, onClose }: { payroll: Payroll; onClose: () => void }) {
  const form = useForm(
    {
      lines: [
        ...payroll.lines
          .filter((line) => !line.is_counted && line.kind !== 'advance')
          .map((line) => ({
            kind: line.kind as Extra['kind'],
            amount: plainNumber(line.amount.replace('-', '')),
            description: line.description ?? '',
          })),
        { kind: 'bonus', amount: '', description: '' } as Extra,
      ],
    },
    async ({ lines }) => {
      await send(
        api.PUT('/payrolls/{payroll_id}', {
          params: { path: { payroll_id: payroll.id } },
          body: {
            lines: lines
              .filter(({ amount }) => Number(amount))
              .map(({ kind, amount, description }) => ({
                kind,
                amount: kind === 'penalty' ? `-${amount}` : amount,
                description: orNull(description),
              })),
          },
        }),
      );
      toast(t('common.saved'));
      onClose();
    },
  );
  const { lines } = form.values;
  function change(index: number, changes: Partial<Extra>) {
    form.set({ lines: lines.map((line, at) => (at === index ? { ...line, ...changes } : line)) });
  }
  return (
    <Dialog title={t('pay.extras')} onClose={onClose} isWide>
      <FormBody form={form} action={t('action.save')} onCancel={onClose}>
        <ul className="pay-extras">
          {lines.map((line, index) => (
            <li key={index} className="field">
              <select
                aria-label={t('pay.extraKind')}
                value={line.kind}
                onChange={({ target }) =>
                  change(index, { kind: target.value as Extra['kind'] })
                }
              >
                {EXTRAS.map((kind) => (
                  <option key={kind} value={kind}>
                    {t(`payrollExtra.${kind}`)}
                  </option>
                ))}
              </select>
              <ExtraAmount value={line.amount} onChange={(amount) => change(index, { amount })} />
              <input
                aria-label={t('pay.extraReason')}
                placeholder={t('pay.extraReason')}
                maxLength={300}
                value={line.description}
                onChange={({ target }) => change(index, { description: target.value })}
              />
              <IconButton
                icon={Trash2}
                label={t('action.delete')}
                onClick={() => form.set({ lines: lines.filter((_, at) => at !== index) })}
              />
            </li>
          ))}
        </ul>
        <div>
          <Button
            size="small"
            onClick={() =>
              form.set({ lines: [...lines, { kind: 'bonus', amount: '', description: '' }] })
            }
          >
            {t('pay.addExtra')}
          </Button>
        </div>
      </FormBody>
    </Dialog>
  );
}

function ExtraAmount({ value, onChange }: { value: string; onChange: (value: string) => void }) {
  return (
    <input
      inputMode="decimal"
      aria-label={t('common.amount')}
      placeholder={t('common.amount')}
      value={groupDigits(value)}
      onChange={({ target }) => onChange(cleanNumber(target.value))}
    />
  );
}

/** Both going back and cancelling an advance are written down with a reason. */
export function ReasonDialog({
  title,
  text,
  action,
  onSend,
  onClose,
}: {
  title: string;
  text: string;
  action: string;
  onSend: (reason: string) => Promise<unknown>;
  onClose: () => void;
}) {
  const form = useForm({ reason: '' }, async ({ reason }) => {
    await onSend(reason);
    toast(t('common.saved'));
    onClose();
  });
  return (
    <Dialog title={title} onClose={onClose}>
      <p className="muted">{text}</p>
      <FormBody form={form} action={action} isDangerous onCancel={onClose}>
        <TextField form={form} name="reason" label={t('pay.reason')} autoFocus />
      </FormBody>
    </Dialog>
  );
}
