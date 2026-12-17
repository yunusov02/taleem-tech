import { Plus } from 'lucide-react';
import { useState } from 'react';
import { $api, api, type Schema } from '@/api/client';
import { useBranch, useBranches, useDefaultBranch } from '@/api/lists';
import { useCan } from '@/api/me';
import { send } from '@/api/query';
import { t } from '@/i18n';
import { formatDate, formatMoney } from '@/i18n/format';
import { Button } from '@/ui/button';
import { Dialog } from '@/ui/dialog';
import {
  CheckField,
  FormBody,
  MoneyField,
  plainNumber,
  SelectField,
  TextField,
  toOptions,
  useForm,
} from '@/ui/form';
import { Menu } from '@/ui/menu';
import { ask, toast, useAction } from '@/ui/overlays';
import { Chip, Empty, Load, Pager, Sheet, useFilters } from '@/ui/page';
import { Table } from '@/ui/table';
import { EXPENSES, toCategoryOptions, type Category } from './categories';
import { EntryDialog } from './entry-dialogs';

type Template = Schema['ExpenseTemplateRead'];
type Frequency = Schema['ExpenseFrequency'];
const FREQUENCIES: Frequency[] = ['daily', 'weekly', 'monthly', 'quarterly', 'annual'];

/** Rent, internet and the like: what comes again and again. */
export function Templates() {
  const filters = useFilters();
  const branches = useBranches();
  const canManage = useCan()('finance.manage');
  const { run } = useAction();
  const [opened, setOpened] = useState<'new' | { edit: Template } | { pay: Template } | null>(null);
  const close = () => setOpened(null);
  const query = $api.useQuery('get', '/expense-templates', {
    params: { query: { branch_id: useBranch(), ...filters.paging } },
  });

  async function remove(template: Template) {
    const isSure = await ask({
      title: t('common.deleteSure', { name: template.name }),
      text: t('template.deleteText'),
      action: t('action.delete'),
      isDangerous: true,
    });
    if (isSure)
      run(
        () =>
          send(
            api.DELETE('/expense-templates/{template_id}', {
              params: { path: { template_id: template.id } },
            }),
          ),
        t('common.deleted'),
      );
  }

  return (
    <>
      <Sheet
        isFlush
        title={t('finance.templates')}
        actions={
          canManage && (
            <Button size="small" icon={Plus} onClick={() => setOpened('new')}>
              {t('template.add')}
            </Button>
          )
        }
      >
        <Load query={query}>
          {({ items, total }) =>
            items.length ? (
              <>
                <Table
                  rows={items}
                  rowKey={(row) => row.id}
                  columns={[
                    {
                      title: t('template.name'),
                      cell: (row) => (
                        <>
                          {row.name}
                          {branches.length > 1 && (
                            <small className="cell-note">
                              {branches.find(({ id }) => id === row.branch_id)?.name}
                            </small>
                          )}
                        </>
                      ),
                    },
                    {
                      title: t('template.frequency'),
                      cell: (row) => t(`frequency.${row.frequency}`),
                    },
                    {
                      title: t('common.status'),
                      cell: (row) =>
                        !row.is_active ? (
                          <Chip tone="off">{t('template.off')}</Chip>
                        ) : row.is_due ? (
                          <Chip tone="warn">{t('template.due')}</Chip>
                        ) : (
                          <Chip tone="good">{t('template.paid')}</Chip>
                        ),
                    },
                    {
                      title: t('template.paidOn'),
                      cell: (row) => row.paid_on && formatDate(row.paid_on),
                      isWideOnly: true,
                    },
                    {
                      title: t('common.amount'),
                      cell: (row) => formatMoney(row.amount),
                      isNumber: true,
                    },
                    {
                      title: t('common.actions'),
                      cell: (row) =>
                        canManage && (
                          <span className="row-actions">
                            {row.is_active && (
                              <Button size="small" onClick={() => setOpened({ pay: row })}>
                                {t('template.pay')}
                              </Button>
                            )}
                            <Menu
                              label={t('action.manage')}
                              actions={[
                                {
                                  label: t('action.edit'),
                                  onSelect: () => setOpened({ edit: row }),
                                },
                                {
                                  label: t('action.delete'),
                                  isDangerous: true,
                                  onSelect: () => remove(row),
                                },
                              ]}
                            />
                          </span>
                        ),
                    },
                  ]}
                />
                <Pager total={total} filters={filters} />
              </>
            ) : (
              <Empty text={t('template.empty')} />
            )
          }
        </Load>
      </Sheet>
      {opened === 'new' && <TemplateDialog onClose={close} />}
      {opened !== null && opened !== 'new' && 'edit' in opened && (
        <TemplateDialog template={opened.edit} onClose={close} />
      )}
      {opened !== null && opened !== 'new' && 'pay' in opened && (
        <EntryDialog kind="expense" template={opened.pay} onClose={close} />
      )}
    </>
  );
}

function TemplateDialog({ template, onClose }: { template?: Template; onClose: () => void }) {
  const branches = useBranches();
  const branch = useDefaultBranch();
  const form = useForm(
    {
      name: template?.name ?? '',
      amount: plainNumber(template?.amount),
      frequency: template?.frequency ?? ('monthly' as Frequency),
      category: template?.category ?? ('' as Category),
      branch_id: template?.branch_id ?? branch,
      is_active: template?.is_active ?? true,
    },
    async ({ branch_id, category, ...body }) => {
      await send(
        template
          ? api.PATCH('/expense-templates/{template_id}', {
              params: { path: { template_id: template.id } },
              body,
            })
          : api.POST('/expense-templates', { body: { ...body, branch_id, category } }),
      );
      toast(t('common.saved'));
      onClose();
    },
  );
  return (
    <Dialog title={template?.name ?? t('template.add')} onClose={onClose}>
      <FormBody form={form} action={t('action.save')} onCancel={onClose}>
        <TextField
          form={form}
          name="name"
          label={t('template.name')}
          placeholder={t('template.example')}
          minLength={2}
          maxLength={100}
          autoFocus
        />
        {!template && (
          <SelectField
            form={form}
            name="category"
            label={t('book.category')}
            options={toCategoryOptions(EXPENSES)}
          />
        )}
        <MoneyField form={form} name="amount" label={t('common.amount')} />
        <SelectField
          form={form}
          name="frequency"
          label={t('template.frequency')}
          options={FREQUENCIES.map((value) => ({ value, label: t(`frequency.${value}`) }))}
        />
        {!template && branches.length > 1 && (
          <SelectField
            form={form}
            name="branch_id"
            label={t('common.branch')}
            options={toOptions(branches)}
          />
        )}
        {template && <CheckField form={form} name="is_active" label={t('template.active')} />}
      </FormBody>
    </Dialog>
  );
}
