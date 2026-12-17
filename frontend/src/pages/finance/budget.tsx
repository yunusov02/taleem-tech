import { api, type Schema } from '@/api/client';
import { useBranches } from '@/api/lists';
import { send } from '@/api/query';
import { t } from '@/i18n';
import { formatMonth } from '@/i18n/format';
import { Button } from '@/ui/button';
import { Dialog } from '@/ui/dialog';
import { FormBody, MoneyField, plainNumber, useForm } from '@/ui/form';
import { toast } from '@/ui/overlays';
import { EXPENSES, profitName, type Category } from './categories';

const PLANNED: Category[] = ['student_payment', 'other_income', 'salary', ...EXPENSES];

/** What the month should look like. An empty line is not planned. */
export function BudgetDialog({
  report,
  branch,
  onClose,
}: {
  report: Schema['ProfitRead'];
  branch?: string;
  onClose: () => void;
}) {
  const branchName = useBranches().find(({ id }) => id === branch)?.name;
  const row = (category: Category) => report.rows.find((one) => one.category === category);
  const form = useForm(
    Object.fromEntries(
      PLANNED.map((category) => [category, plainNumber(row(category)?.plan)]),
    ) as Record<Category, string>,
    async (values) => {
      await send(
        api.PUT('/finance/budget', {
          body: {
            month: report.month,
            branch_id: branch ?? null,
            lines: PLANNED.filter((category) => Number(values[category])).map((category) => ({
              category,
              amount: values[category],
            })),
          },
        }),
      );
      toast(t('common.saved'));
      onClose();
    },
  );
  function copyPrevious() {
    form.set(
      Object.fromEntries(
        PLANNED.map((category) => {
          const amount = Number(row(category)?.previous ?? 0);
          return [category, amount > 0 ? String(Math.round(amount)) : ''];
        }),
      ),
    );
  }
  return (
    <Dialog
      title={`${t('budget.title')}: ${formatMonth(report.month)}${branchName ? `, ${branchName}` : ''}`}
      onClose={onClose}
      isWide
    >
      <FormBody form={form} action={t('action.save')} onCancel={onClose}>
        <div>
          <Button size="small" onClick={copyPrevious}>
            {t('budget.copy')}
          </Button>
        </div>
        <div className="budget-fields">
          {PLANNED.map((category) => (
            <MoneyField
              key={category}
              form={form}
              name={category}
              label={profitName(category)}
              isOptional
            />
          ))}
        </div>
      </FormBody>
    </Dialog>
  );
}
