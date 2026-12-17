import { useState } from 'react';
import { Link } from 'react-router';
import { $api, api, type Schema } from '@/api/client';
import { useBranch, useBranches } from '@/api/lists';
import { hasCode } from '@/api/problem';
import { send } from '@/api/query';
import { t } from '@/i18n';
import { formatMoney } from '@/i18n/format';
import { Dialog } from '@/ui/dialog';
import {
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
import { Picker, type Found } from '@/ui/picker';
import { stored } from '@/ui/storage';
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
        <PaymentForm key={chosen.id} studentId={chosen.id} isRefund={isRefund} onClose={onClose} />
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
  const student = $api.useQuery('get', '/students/{student_id}', {
    params: { path: { student_id: studentId } },
  }).data;
  const last = METHODS.find((method) => method === stored.get(LAST_METHOD));
  const form = useForm(
    { amount: '', method: last ?? ('cash' as Method), branch_id: branch, comment: '' },
    async ({ amount, method, branch_id, comment }) => {
      setNeedsShift(false);
      const body = {
        student_id: studentId,
        amount,
        method,
        branch_id: orNull(branch_id),
        comment: orNull(comment),
      };
      try {
        await send(
          isRefund ? api.POST('/payments/refund', { body }) : api.POST('/payments', { body }),
        );
      } catch (error) {
        setNeedsShift(hasCode(error, 'shift_required'));
        throw error;
      }
      stored.set(LAST_METHOD, method);
      toast(
        t(isRefund ? 'payment.refunded' : 'payment.taken', { amount: formatMoney(amount) }),
      );
      onClose();
    },
  );

  const balance = Number(student?.balance ?? 0);
  const whole = plainNumber(student?.balance?.replace('-', ''));
  const isUseful = isRefund ? balance > 0 : balance < 0;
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
