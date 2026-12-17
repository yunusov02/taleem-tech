import { useState } from 'react';
import { Link } from 'react-router';
import { $api, api, type Schema } from '@/api/client';
import { useBranch, useBranches } from '@/api/lists';
import { useCan } from '@/api/me';
import { hasCode } from '@/api/problem';
import { send } from '@/api/query';
import { t } from '@/i18n';
import { formatDate, formatMoney } from '@/i18n/format';
import { Dialog } from '@/ui/dialog';
import {
  CheckField,
  ChoiceField,
  FormBody,
  MoneyField,
  orNull,
  plainNumber,
  SelectField,
  TextField,
  toOptions,
  useForm,
} from '@/ui/form';
import { toast } from '@/ui/overlays';
import { Loading } from '@/ui/page';
import { paperUrl } from '@/ui/paper';
import { Picker, type Found } from '@/ui/picker';
import { stored } from '@/ui/storage';
import { PlanNote } from '@/pages/instalments/instalments';
import { useStudentSearch } from '@/pages/students/search';

type Method = Schema['PaymentMethod'];
export const METHODS: Method[] = ['cash', 'terminal', 'transfer', 'payme', 'click', 'uzum'];
// What a centre used last is what it will use next.
const LAST_METHOD = 'tizm.method';

/** Takes money from a student, or gives it back. */
export function PaymentDialog({
  student,
  isRefund,
  onClose,
}: {
  student?: Found;
  isRefund?: boolean;
  onClose: () => void;
}) {
  const [chosen, setChosen] = useState<Found | null>(student ?? null);
  return (
    <Dialog title={isRefund ? t('payment.refund') : t('payment.take')} onClose={onClose}>
      {!student && (
        <Picker
          label={t('payment.student')}
          chosen={chosen}
          onChoose={setChosen}
          useSearch={useStudentSearch}
          autoFocus
        />
      )}
      {chosen && (
        <PaymentForm
          key={chosen.id}
          studentId={chosen.id}
          isRefund={isRefund}
          onClose={onClose}
        />
      )}
    </Dialog>
  );
}

function PaymentForm({
  studentId,
  isRefund,
  onClose,
}: {
  studentId: string;
  isRefund?: boolean;
  onClose: () => void;
}) {
  const branches = useBranches();
  // The money is where the cashier works now, not where the student learns.
  const branch = useBranch() ?? '';
  const [needsShift, setNeedsShift] = useState(false);
  const params = { path: { student_id: studentId } };
  const canSee = useCan()('payments.read');
  const queries = [
    $api.useQuery('get', '/students/{student_id}', { params }),
    $api.useQuery('get', '/students/{student_id}/refund', { params }, { enabled: !!isRefund }),
    $api.useQuery(
      'get',
      '/students/{student_id}/prepayment',
      { params },
      { enabled: !isRefund },
    ),
    $api.useQuery(
      'get',
      '/students/{student_id}/instalments',
      { params },
      { enabled: !isRefund && canSee },
    ),
  ] as const;
  const [student, refund, offers, plan] = [
    queries[0].data,
    queries[1].data,
    queries[2].data,
    queries[3].data,
  ];
  const hasPrepaid = !!refund?.without_prepaid;
  const last = METHODS.find((method) => method === stored.get(LAST_METHOD));
  const form = useForm(
    {
      amount: '',
      method: last ?? ('cash' as Method),
      branch_id: branch,
      comment: '',
      prepaid_rule_id: '',
      ends_prepaid: true,
    },
    async ({ amount, method, branch_id, comment, prepaid_rule_id, ends_prepaid }) => {
      setNeedsShift(false);
      const body = {
        student_id: studentId,
        amount,
        method,
        branch_id: orNull(branch_id),
        comment: orNull(comment),
      };
      let payment: Schema['PaymentRead'];
      try {
        payment = await send(
          isRefund
            ? api.POST('/payments/refund', {
                body: { ...body, ends_prepaid: hasPrepaid && ends_prepaid },
              })
            : api.POST('/payments', {
                body: { ...body, prepaid_rule_id: orNull(prepaid_rule_id) },
              }),
        );
      } catch (error) {
        setNeedsShift(hasCode(error, 'shift_required'));
        throw error;
      }
      stored.set(LAST_METHOD, method);
      toast(
        t(isRefund ? 'payment.refunded' : 'payment.taken', { amount: formatMoney(amount) }),
        false,
        { href: paperUrl(`/payments/${payment.id}/receipt`), label: t('payment.receipt') },
      );
      onClose();
    },
  );

  // A student who leaves has not kept the promise that the discount was given for.
  const rest =
    hasPrepaid && form.values.ends_prepaid ? refund?.without_prepaid : student?.balance;
  const balance = Number(rest ?? 0);
  const whole = plainNumber(rest?.replace('-', ''));
  const chosen = offers?.find(({ rule_id }) => rule_id === form.values.prepaid_rule_id);
  // What was missed, and if nothing was, the next part.
  const asked = plainNumber(plan?.state === 'late' ? plan.late : plan?.next_amount);
  const isUseful = isRefund ? balance > 0 : balance < 0;
  // Each of them adds a line above the buttons: they must not move under a finger.
  if (queries.some((query) => query.isLoading)) return <Loading />;
  return (
    <FormBody
      form={form}
      action={isRefund ? t('payment.refund') : t('payment.take')}
      onCancel={onClose}
    >
      {student && student.balance !== null && (
        <div className="balance-line">
          <span className={balance < 0 ? 'debt' : undefined}>
            {t(balance < 0 ? 'payment.debt' : 'payment.balance', {
              amount: formatMoney(Math.abs(balance)),
            })}
          </span>
          {isUseful && form.values.amount !== whole && (
            <button type="button" className="link" onClick={() => form.set({ amount: whole })}>
              {t('payment.fillAll')}
            </button>
          )}
        </div>
      )}
      {plan?.next_on && (
        <div className="balance-line">
          <PlanNote plan={plan} />
          {form.values.amount !== asked && (
            <button type="button" className="link" onClick={() => form.set({ amount: asked })}>
              {t('instalment.fill')}
            </button>
          )}
        </div>
      )}
      {hasPrepaid && (
        <CheckField
          form={form}
          name="ends_prepaid"
          label={t('payment.endsPrepaid')}
          hint={t('payment.endsPrepaidHint')}
        />
      )}
      {!!offers?.length && (
        <SelectField
          form={{
            ...form,
            set: (values) => {
              const offer = offers.find(({ rule_id }) => rule_id === values.prepaid_rule_id);
              form.set(offer ? { ...values, amount: plainNumber(offer.amount) } : values);
            },
          }}
          name="prepaid_rule_id"
          label={t('payment.ahead')}
          hint={
            chosen &&
            t('payment.aheadHint', {
              from: formatDate(chosen.since),
              to: formatDate(chosen.until),
              saved: formatMoney(chosen.saved),
            })
          }
          empty={t('payment.aheadNo')}
          options={offers.map(({ rule_id, name, amount }) => ({
            value: rule_id,
            label: `${name}: ${formatMoney(amount)}`,
          }))}
        />
      )}
      <MoneyField form={form} name="amount" label={t('payment.amount')} autoFocus />
      <ChoiceField
        form={form}
        name="method"
        label={t('payment.method')}
        options={METHODS.map((value) => ({ value, label: t(`method.${value}`) }))}
      />
      {branches.length > 1 && (
        <SelectField
          form={form}
          name="branch_id"
          label={t('common.branch')}
          options={toOptions(branches)}
          empty={student?.branch.name ?? ''}
        />
      )}
      <TextField form={form} name="comment" label={t('common.note')} isOptional />
      {needsShift && <Link to="/payments?tab=shift">{t('payment.openShift')}</Link>}
    </FormBody>
  );
}
