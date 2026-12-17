import { keepPreviousData } from '@tanstack/react-query';
import { useState } from 'react';
import { $api, api, type Schema } from '@/api/client';
import { useBranch, useBranches } from '@/api/lists';
import { useCan } from '@/api/me';
import { send } from '@/api/query';
import { t } from '@/i18n';
import { formatMoment, formatMoney, formatMonth } from '@/i18n/format';
import { METHODS } from '@/pages/payments/payment-dialog';
import { Button } from '@/ui/button';
import { Dialog } from '@/ui/dialog';
import { FormBody, TextField, useForm } from '@/ui/form';
import { Signed } from '@/ui/money';
import { toast } from '@/ui/overlays';
import { Empty, Facts, FilterSelect, Load, Pager, Sheet, useFilters } from '@/ui/page';
import { Table } from '@/ui/table';
import { CATEGORIES, toCategoryOptions, type Category } from './categories';
import { EntryDialog, TransferDialog } from './entry-dialogs';

type Entry = Schema['CashEntryRead'];

/** All money of the centre, and how much of it there is now. */
export function CashBook() {
  const filters = useFilters();
  const branch = useBranch();
  const branches = useBranches();
  const canManage = useCan()('finance.manage');
  const [opened, setOpened] = useState<Entry | 'expense' | 'income' | 'transfer' | null>(null);
  const close = () => setOpened(null);
  const sent = {
    branch_id: branch,
    category: filters.sent<Category>('category'),
    method: filters.sent<Schema['PaymentMethod']>('method'),
    day_from: filters.sent('from'),
    day_to: filters.sent('to'),
  };
  const query = $api.useQuery(
    'get',
    '/cash-entries',
    { params: { query: { ...sent, ...filters.paging } } },
    { placeholderData: keepPreviousData },
  );
  const summary = $api.useQuery(
    'get',
    '/cash-entries/summary',
    { params: { query: sent } },
    { placeholderData: keepPreviousData },
  ).data;
  const branchName = (id: string) => branches.find((one) => one.id === id)?.name ?? '';
  return (
    <>
      {summary && (
        <div className="numbers">
          {METHODS.map((method) => ({
            method,
            amount: summary.balances
              .filter((row) => row.method === method)
              .reduce((all, row) => all + Number(row.amount), 0),
          }))
            .filter(({ amount }) => amount)
            .map(({ method, amount }) => (
              <div className="numbers__item" key={method}>
                <span>{t('book.now', { method: t(`method.${method}`) })}</span>
                <strong className={amount < 0 ? 'debt' : undefined}>{formatMoney(amount)}</strong>
              </div>
            ))}
        </div>
      )}
      <div className="filters">
        <FilterSelect
          label={t('book.category')}
          value={filters.get('category')}
          options={toCategoryOptions(CATEGORIES)}
          onChange={(category) => filters.set({ category })}
        />
        <FilterSelect
          label={t('payment.method')}
          value={filters.get('method')}
          options={METHODS.map((value) => ({ value, label: t(`method.${value}`) }))}
          onChange={(method) => filters.set({ method })}
        />
        <input
          type="date"
          className="filter"
          aria-label={t('payment.dayFrom')}
          title={t('payment.dayFrom')}
          value={filters.get('from')}
          max={filters.get('to') || undefined}
          onChange={(event) => filters.set({ from: event.target.value })}
        />
        <input
          type="date"
          className="filter"
          aria-label={t('payment.dayTo')}
          title={t('payment.dayTo')}
          value={filters.get('to')}
          min={filters.get('from') || undefined}
          onChange={(event) => filters.set({ to: event.target.value })}
        />
      </div>
      <Sheet
        isFlush
        title={
          summary && (
            <span className="book-totals">
              <span>{t('book.income', { amount: formatMoney(summary.income) })}</span>
              <span>{t('book.expense', { amount: formatMoney(summary.expense) })}</span>
            </span>
          )
        }
        actions={
          canManage && (
            <>
              <Button size="small" variant="primary" onClick={() => setOpened('expense')}>
                {t('book.addExpense')}
              </Button>
              <Button size="small" onClick={() => setOpened('income')}>
                {t('book.addIncome')}
              </Button>
              <Button size="small" onClick={() => setOpened('transfer')}>
                {t('book.transfer')}
              </Button>
            </>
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
                  onOpen={setOpened}
                  columns={[
                    {
                      title: t('book.category'),
                      cell: (row) => (
                        <>
                          {t(`cashCategory.${row.category}`)}
                          {(row.about ?? row.description) && (
                            <small className="cell-note">{row.about ?? row.description}</small>
                          )}
                        </>
                      ),
                    },
                    { title: t('common.time'), cell: (row) => formatMoment(row.occurred_at) },
                    { title: t('payment.method'), cell: (row) => t(`method.${row.method}`) },
                    {
                      title: branches.length > 1 ? t('common.branch') : t('payment.who'),
                      cell: (row) =>
                        branches.length > 1 ? branchName(row.branch_id) : row.created_by?.name,
                      isWideOnly: true,
                    },
                    {
                      title: t('common.amount'),
                      cell: (row) => <Signed value={row.amount} />,
                      isNumber: true,
                    },
                  ]}
                />
                <Pager total={total} filters={filters} />
              </>
            ) : (
              <Empty text={t('book.empty')} />
            )
          }
        </Load>
      </Sheet>
      {(opened === 'expense' || opened === 'income') && (
        <EntryDialog kind={opened} onClose={close} />
      )}
      {opened === 'transfer' && <TransferDialog onClose={close} />}
      {opened && typeof opened === 'object' && (
        <EntryDetails entry={opened} branch={branchName(opened.branch_id)} onClose={close} />
      )}
    </>
  );
}

function EntryDetails({
  entry,
  branch,
  onClose,
}: {
  entry: Entry;
  branch: string;
  onClose: () => void;
}) {
  const canManage = useCan()('finance.manage');
  const [isReversing, setReversing] = useState(false);
  const form = useForm({ reason: '' }, async (body) => {
    await send(
      api.POST('/cash-entries/{entry_id}/reverse', {
        params: { path: { entry_id: entry.id } },
        body,
      }),
    );
    toast(t('book.reversed'));
    onClose();
  });
  // Payments and salaries are cancelled where they were made.
  const isByHand =
    !entry.payment_id && !entry.payroll_id && !entry.reverses_id && entry.category !== 'transfer';
  return (
    <Dialog title={t(`cashCategory.${entry.category}`)} onClose={onClose}>
      <Facts
        rows={[
          [t('common.amount'), <Signed key="amount" value={entry.amount} />],
          [t('book.about'), entry.about],
          [t('payment.method'), t(`method.${entry.method}`)],
          [t('common.branch'), branch],
          [t('common.time'), formatMoment(entry.occurred_at)],
          [t('book.period'), entry.period && formatMonth(entry.period)],
          [t('payment.who'), entry.created_by?.name],
          [t('common.note'), entry.description],
        ]}
      />
      {canManage && isByHand && !isReversing && (
        <div className="form-actions">
          <Button onClick={() => setReversing(true)}>{t('book.reverse')}</Button>
        </div>
      )}
      {isReversing && (
        <>
          <p className="muted">{t('book.reverseText')}</p>
          <FormBody
            form={form}
            action={t('book.reverse')}
            isDangerous
            onCancel={() => setReversing(false)}
          >
            <TextField form={form} name="reason" label={t('pay.reason')} autoFocus />
          </FormBody>
        </>
      )}
    </Dialog>
  );
}
