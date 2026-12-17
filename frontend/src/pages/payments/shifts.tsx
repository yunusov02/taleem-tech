import { useState } from 'react';
import { $api, api, type Schema } from '@/api/client';
import { useBranch, useBranches, useDefaultBranch } from '@/api/lists';
import { useMe } from '@/api/me';
import { send } from '@/api/query';
import { t } from '@/i18n';
import { formatMoment, formatMoney } from '@/i18n/format';
import { Button } from '@/ui/button';
import { Dialog } from '@/ui/dialog';
import { FormBody, MoneyField, orNull, SelectField, TextField, toOptions, useForm } from '@/ui/form';
import { Balance } from '@/ui/money';
import { toast } from '@/ui/overlays';
import { Chip, Empty, Load, Pager, Sheet, useFilters } from '@/ui/page';
import { Table } from '@/ui/table';

type Shift = Schema['ShiftRead'];

/** The drawer of one cashier: opened in the morning, counted in the evening. */
export function Shifts() {
  const filters = useFilters();
  const { membership_id } = useMe();
  const [opened, setOpened] = useState<Shift | 'new' | null>(null);
  const query = $api.useQuery('get', '/cash-shifts', {
    params: { query: { branch_id: useBranch(), ...filters.paging } },
  });
  const branches = useBranches();
  const branchName = (id: string) => branches.find((branch) => branch.id === id)?.name ?? '';
  const close = () => setOpened(null);
  return (
    <>
      <Sheet
        isFlush
        title={t('payment.shift')}
        actions={
          <Button size="small" onClick={() => setOpened('new')}>
            {t('shift.open')}
          </Button>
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
                      title: t('shift.cashier'),
                      cell: (row) =>
                        branches.length > 1
                          ? `${row.cashier.name}, ${branchName(row.branch_id)}`
                          : row.cashier.name,
                    },
                    { title: t('shift.openedAt'), cell: (row) => formatMoment(row.opened_at) },
                    {
                      title: t('shift.closedAt'),
                      cell: (row) =>
                        row.closed_at ? (
                          formatMoment(row.closed_at)
                        ) : row.cashier.id === membership_id ? (
                          <Button size="small" onClick={() => setOpened(row)}>
                            {t('shift.close')}
                          </Button>
                        ) : (
                          <Chip tone="good">{t('shift.now')}</Chip>
                        ),
                    },
                    {
                      title: t('shift.expected'),
                      cell: (row) => row.expected_cash && formatMoney(row.expected_cash),
                      isNumber: true,
                      isWideOnly: true,
                    },
                    {
                      title: t('shift.difference'),
                      cell: (row) =>
                        row.counted_cash &&
                        row.expected_cash && (
                          <Balance
                            value={String(Number(row.counted_cash) - Number(row.expected_cash))}
                          />
                        ),
                      isNumber: true,
                    },
                  ]}
                />
                <Pager total={total} filters={filters} />
              </>
            ) : (
              <Empty text={t('shift.empty')} />
            )
          }
        </Load>
      </Sheet>
      {opened === 'new' && <OpenDialog onClose={close} />}
      {opened && opened !== 'new' && <CloseDialog shift={opened} onClose={close} />}
    </>
  );
}

function OpenDialog({ onClose }: { onClose: () => void }) {
  const branches = useBranches();
  const branch = useDefaultBranch();
  const form = useForm({ branch_id: branch, opening_cash: '0' }, async (body) => {
    await send(api.POST('/cash-shifts', { body }));
    toast(t('shift.opened'));
    onClose();
  });
  return (
    <Dialog title={t('shift.open')} onClose={onClose}>
      <FormBody form={form} action={t('shift.open')} onCancel={onClose}>
        {branches.length > 1 && (
          <SelectField
            form={form}
            name="branch_id"
            label={t('common.branch')}
            options={toOptions(branches)}
          />
        )}
        <MoneyField form={form} name="opening_cash" label={t('shift.opening')} />
      </FormBody>
    </Dialog>
  );
}

function CloseDialog({ shift, onClose }: { shift: Shift; onClose: () => void }) {
  const form = useForm({ counted_cash: '', note: '' }, async ({ counted_cash, note }) => {
    await send(
      api.POST('/cash-shifts/{shift_id}/close', {
        params: { path: { shift_id: shift.id } },
        body: { counted_cash, note: orNull(note) },
      }),
    );
    toast(t('shift.closed'));
    onClose();
  });
  return (
    <Dialog title={t('shift.close')} onClose={onClose}>
      <FormBody form={form} action={t('shift.close')} onCancel={onClose}>
        <MoneyField
          form={form}
          name="counted_cash"
          label={t('shift.counted')}
          hint={t('shift.countedHint')}
          autoFocus
        />
        <TextField form={form} name="note" label={t('common.note')} isOptional />
      </FormBody>
    </Dialog>
  );
}
