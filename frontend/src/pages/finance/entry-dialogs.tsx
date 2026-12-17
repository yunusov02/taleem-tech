import { api, type Schema } from '@/api/client';
import { useBranches, useDefaultBranch } from '@/api/lists';
import { send } from '@/api/query';
import { t } from '@/i18n';
import { addMonths, formatMonth, startOfMonth, today } from '@/i18n/format';
import { METHODS } from '@/pages/payments/payment-dialog';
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
import { EXPENSES, toCategoryOptions, type Category } from './categories';

type Method = Schema['PaymentMethod'];
type Template = Schema['ExpenseTemplateRead'];
const BY_HAND = METHODS.filter((method) => ['cash', 'transfer', 'terminal'].includes(method));

export function methodOptions(methods = BY_HAND) {
  return methods.map((value) => ({ value, label: t(`method.${value}`) }));
}

/** An expense, other income, or a repeating expense that is paid now. */
export function EntryDialog({
  kind,
  template,
  onClose,
}: {
  kind: 'expense' | 'income';
  template?: Template;
  onClose: () => void;
}) {
  const branches = useBranches();
  const branch = useDefaultBranch();
  const month = startOfMonth(today());
  const form = useForm(
    {
      category: (template?.category ?? (kind === 'expense' ? '' : 'other_income')) as Category,
      amount: plainNumber(template?.amount),
      method: 'cash' as Method,
      branch_id: template?.branch_id ?? branch,
      period: month,
      description: '',
    },
    async ({ description, ...values }) => {
      await send(
        api.POST('/cash-entries', {
          body: {
            ...values,
            description: orNull(description) ?? template?.name ?? null,
            expense_template_id: template?.id,
          },
        }),
      );
      toast(t('book.added'));
      onClose();
    },
  );
  const title = template?.name ?? t(kind === 'expense' ? 'book.addExpense' : 'book.addIncome');
  const categories: Category[] =
    kind === 'expense' ? [...EXPENSES, 'owner_out'] : ['other_income', 'owner_in'];
  return (
    <Dialog title={title} onClose={onClose}>
      <FormBody
        form={form}
        action={template ? t('template.pay') : title}
        onCancel={onClose}
      >
        {!template && (
          <SelectField
            form={form}
            name="category"
            label={t('book.category')}
            hint={form.values.category.startsWith('owner') ? t('book.ownerHint') : undefined}
            options={toCategoryOptions(categories)}
          />
        )}
        <MoneyField form={form} name="amount" label={t('common.amount')} />
        <ChoiceField
          form={form}
          name="method"
          label={t('payment.method')}
          options={methodOptions()}
        />
        {branches.length > 1 && !template && (
          <SelectField
            form={form}
            name="branch_id"
            label={t('common.branch')}
            options={toOptions(branches)}
          />
        )}
        <SelectField
          form={form}
          name="period"
          label={t('book.period')}
          hint={t('book.periodHint')}
          options={[-2, -1, 0, 1].map((count) => {
            const value = addMonths(month, count);
            return { value, label: formatMonth(value) };
          })}
        />
        <TextField form={form} name="description" label={t('common.note')} isOptional />
      </FormBody>
    </Dialog>
  );
}

/** From the cash box to the bank: the centre is not poorer for it. */
export function TransferDialog({ onClose }: { onClose: () => void }) {
  const branches = useBranches();
  const branch = useDefaultBranch() || (branches[0]?.id ?? '');
  const form = useForm(
    {
      from: `${branch} cash`,
      to: `${branch} transfer`,
      amount: '',
      description: '',
    },
    async ({ from, to, amount, description }) => {
      const place = (value: string) => {
        const [branch_id = '', method] = value.split(' ');
        return { branch_id, method: method as Method };
      };
      await send(
        api.POST('/cash-entries/transfer', {
          body: {
            source: place(from),
            target: place(to),
            amount,
            description: orNull(description),
          },
        }),
      );
      toast(t('book.transferred'));
      onClose();
    },
  );
  const places = branches.flatMap(({ id, name }) =>
    METHODS.map((method) => ({
      value: `${id} ${method}`,
      label: branches.length > 1 ? `${name}: ${t(`method.${method}`)}` : t(`method.${method}`),
    })),
  );
  return (
    <Dialog title={t('book.transfer')} onClose={onClose}>
      <FormBody form={form} action={t('book.transfer')} onCancel={onClose}>
        <p className="muted">{t('book.transferHint')}</p>
        <SelectField form={form} name="from" label={t('book.from')} options={places} />
        <SelectField
          form={form}
          name="to"
          label={t('book.to')}
          options={places.filter(({ value }) => value !== form.values.from)}
        />
        <MoneyField form={form} name="amount" label={t('common.amount')} autoFocus />
        <TextField form={form} name="description" label={t('common.note')} isOptional />
      </FormBody>
    </Dialog>
  );
}
