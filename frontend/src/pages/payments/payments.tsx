import { keepPreviousData } from '@tanstack/react-query';
import { Wallet } from 'lucide-react';
import { useState } from 'react';
import { Link } from 'react-router';
import { $api, api, type Schema } from '@/api/client';
import { useBranch } from '@/api/lists';
import { useCan } from '@/api/me';
import { send } from '@/api/query';
import { t } from '@/i18n';
import { formatMoment, localDay, today } from '@/i18n/format';
import { Button } from '@/ui/button';
import { Dialog } from '@/ui/dialog';
import { FormBody, TextField, useForm } from '@/ui/form';
import { PaperButton, paperUrl } from '@/ui/paper';
import { Balance } from '@/ui/money';
import { toast } from '@/ui/overlays';
import {
  Chip,
  Empty,
  Facts,
  FilterSelect,
  Load,
  Page,
  Pager,
  Segments,
  Sheet,
  useFilters,
} from '@/ui/page';
import { Table } from '@/ui/table';
import { OnlinePayments } from './online';
import { METHODS, PaymentDialog } from './payment-dialog';
import { Shifts } from './shifts';

type Payment = Schema['PaymentRead'];

export function PaymentsPage() {
  const filters = useFilters();
  const can = useCan();
  const canTake = can('payments.create');
  const [isTaking, setTaking] = useState(false);
  const tabs = (['list', 'shift', 'online'] as const).filter(
    (tab) => tab === 'list' || can(tab === 'shift' ? 'payments.create' : 'finance.read'),
  );
  const shown = tabs.find((tab) => tab === filters.get('tab')) ?? 'list';
  return (
    <Page
      title={t('menu.payments')}
      actions={
        canTake && (
          <Button variant="primary" icon={Wallet} onClick={() => setTaking(true)}>
            {t('payment.take')}
          </Button>
        )
      }
    >
      {tabs.length > 1 && (
        <div className="filters">
          <Segments
            label={t('menu.payments')}
            value={shown}
            options={tabs.map((tab) => ({ value: tab, label: t(`payment.${tab}`) }))}
            onChange={(tab) =>
              filters.set({ tab: tab === 'list' ? null : tab, provider: null, state: null })
            }
          />
        </div>
      )}
      {shown === 'list' && <List />}
      {shown === 'shift' && <Shifts />}
      {shown === 'online' && <OnlinePayments />}
      {isTaking && <PaymentDialog onClose={() => setTaking(false)} />}
    </Page>
  );
}

/** Money that has left the centre has a minus; a cancelled payment is not money. */
function signed({ kind, amount }: Payment): string {
  return kind === 'refund' ? `-${amount}` : amount;
}

function List() {
  const filters = useFilters();
  const [opened, setOpened] = useState<Payment | null>(null);
  const query = $api.useQuery(
    'get',
    '/payments',
    {
      params: {
        query: {
          branch_id: useBranch(),
          method: filters.sent<Schema['PaymentMethod']>('method'),
          kind: filters.sent<Schema['PaymentKind']>('kind'),
          day_from: filters.sent('from'),
          day_to: filters.sent('to'),
          ...filters.paging,
        },
      },
    },
    { placeholderData: keepPreviousData },
  );
  return (
    <>
      <div className="filters">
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
        <FilterSelect
          label={t('payment.method')}
          value={filters.get('method')}
          options={METHODS.map((value) => ({ value, label: t(`method.${value}`) }))}
          onChange={(method) => filters.set({ method })}
        />
        <FilterSelect
          label={t('payment.kind')}
          value={filters.get('kind')}
          options={(['payment', 'refund'] as const).map((value) => ({
            value,
            label: t(`paymentKind.${value}`),
          }))}
          onChange={(kind) => filters.set({ kind })}
        />
      </div>
      <Sheet isFlush>
        <Load query={query}>
          {({ items, total }) =>
            items.length ? (
              <>
                <Table
                  rows={items}
                  rowKey={(row) => row.id}
                  onOpen={setOpened}
                  columns={[
                    { title: t('payment.student'), cell: (row) => row.student.name },
                    { title: t('common.time'), cell: (row) => formatMoment(row.paid_at) },
                    {
                      title: t('payment.method'),
                      cell: (row) =>
                        row.status === 'cancelled' ? (
                          <Chip tone="off">{t('paymentStatus.cancelled')}</Chip>
                        ) : (
                          t(`method.${row.method}`)
                        ),
                    },
                    {
                      title: t('payment.who'),
                      cell: (row) => row.created_by?.name,
                      isWideOnly: true,
                    },
                    {
                      title: t('common.amount'),
                      cell: (row) =>
                        row.status === 'cancelled' ? (
                          <s>
                            <Balance value={row.amount} />
                          </s>
                        ) : (
                          <Balance value={signed(row)} />
                        ),
                      isNumber: true,
                    },
                  ]}
                />
                <Pager total={total} filters={filters} />
              </>
            ) : (
              <Empty text={t('payment.empty')} />
            )
          }
        </Load>
      </Sheet>
      {opened && <DetailDialog payment={opened} onClose={() => setOpened(null)} />}
    </>
  );
}

function DetailDialog({ payment, onClose }: { payment: Payment; onClose: () => void }) {
  const can = useCan();
  const [isCancelling, setCancelling] = useState(false);
  const form = useForm({ reason: '' }, async (body) => {
    await send(
      api.POST('/payments/{payment_id}/cancel', {
        params: { path: { payment_id: payment.id } },
        body,
      }),
    );
    toast(t('payment.cancelled'));
    onClose();
  });
  const isFresh = payment.status === 'approved' && localDay(payment.paid_at) === today();
  return (
    <Dialog title={t(`paymentKind.${payment.kind}`)} onClose={onClose}>
      <Facts
        rows={[
          [
            t('payment.student'),
            can('students.read') ? (
              <Link key="student" to={`/students/${payment.student.id}`}>
                {payment.student.name}
              </Link>
            ) : (
              payment.student.name
            ),
          ],
          [t('common.amount'), <Balance key="amount" value={signed(payment)} />],
          [t('payment.method'), t(`method.${payment.method}`)],
          [t('common.time'), formatMoment(payment.paid_at)],
          [t('payment.who'), payment.created_by?.name],
          [t('common.note'), payment.comment],
          [t('common.status'), t(`paymentStatus.${payment.status}`)],
          [t('payment.cancelReason'), payment.cancel_reason],
        ]}
      />
      {!isCancelling && (
        <div className="form-actions">
          <PaperButton
            href={paperUrl(`/payments/${payment.id}/receipt`)}
            label={t('payment.receipt')}
          />
          {can('payments.cancel') && isFresh && (
            <Button onClick={() => setCancelling(true)}>{t('payment.cancel')}</Button>
          )}
        </div>
      )}
      {isCancelling && (
        <>
          <p className="muted">{t('payment.cancelText')}</p>
          <FormBody
            form={form}
            action={t('payment.cancel')}
            isDangerous
            onCancel={() => setCancelling(false)}
          >
            <TextField form={form} name="reason" label={t('payment.cancelReason')} autoFocus />
          </FormBody>
        </>
      )}
    </Dialog>
  );
}
