import { keepPreviousData } from '@tanstack/react-query';
import { useState } from 'react';
import { $api } from '@/api/client';
import { useBranch, useOpenGroups } from '@/api/lists';
import { useCan } from '@/api/me';
import { t } from '@/i18n';
import { Button } from '@/ui/button';
import { toOptions } from '@/ui/form';
import { Balance } from '@/ui/money';
import type { Found } from '@/ui/picker';
import { Empty, FilterSelect, Load, Page, Pager, SearchBox, Sheet, useFilters } from '@/ui/page';
import { Table } from '@/ui/table';
import { PhoneLink } from '@/pages/calls/parts';
import { PlanNote } from '@/pages/instalments/instalments';
import { PaymentDialog } from './payment-dialog';

/** The largest debt first. From here one calls, and takes the money. */
export function DebtorsPage() {
  const filters = useFilters();
  const can = useCan();
  const branch_id = useBranch();
  const groups = useOpenGroups(branch_id, can('groups.read'));
  const [payer, setPayer] = useState<Found | null>(null);
  const query = $api.useQuery(
    'get',
    '/students',
    {
      params: {
        query: {
          debtors: true,
          branch_id,
          q: filters.sent('q'),
          group_id: filters.sent('group'),
          instalments: filters.sent('parts') as 'kept' | 'late' | 'none' | undefined,
          ...filters.paging,
        },
      },
    },
    { placeholderData: keepPreviousData },
  );
  const isFiltered = ['q', 'group', 'parts'].some(filters.get);
  return (
    <Page
      title={t('menu.debtors')}
      note={query.data && t('debtor.total', { count: query.data.total })}
    >
      <div className="filters">
        <SearchBox
          label={t('student.search')}
          value={filters.get('q')}
          onChange={(q) => filters.set({ q })}
        />
        {groups.length > 0 && (
          <FilterSelect
            label={t('enroll.group')}
            value={filters.get('group')}
            options={toOptions(groups)}
            onChange={(group) => filters.set({ group })}
          />
        )}
        <FilterSelect
          label={t('instalment.title')}
          value={filters.get('parts')}
          options={(['late', 'kept', 'none'] as const).map((value) => ({
            value,
            label: t(`instalmentFilter.${value}`),
          }))}
          onChange={(parts) => filters.set({ parts })}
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
                  to={(row) => `/students/${row.id}`}
                  columns={[
                    {
                      title: t('payment.student'),
                      cell: (row) => `${row.first_name} ${row.last_name}`,
                    },
                    {
                      title: t('common.phone'),
                      cell: (row) =>
                        row.phone_number && (
                          <PhoneLink number={row.phone_number} />
                        ),
                    },
                    {
                      title: t('debtor.debt'),
                      cell: (row) => <Balance value={row.balance} />,
                      isNumber: true,
                    },
                    {
                      title: t('instalment.title'),
                      cell: (row) => row.instalments && <PlanNote plan={row.instalments} />,
                    },
                    {
                      title: t('common.branch'),
                      cell: (row) => row.branch.name,
                      isWideOnly: true,
                    },
                    ...(can('payments.create')
                      ? [
                          {
                            title: t('paymentKind.payment'),
                            cell: (row: (typeof items)[number]) => (
                              <Button
                                size="small"
                                onClick={() =>
                                  setPayer({
                                    id: row.id,
                                    name: `${row.first_name} ${row.last_name}`,
                                  })
                                }
                              >
                                {t('payment.take')}
                              </Button>
                            ),
                          },
                        ]
                      : []),
                  ]}
                />
                <Pager total={total} filters={filters} />
              </>
            ) : (
              <Empty text={isFiltered ? t('common.nothingFound') : t('debtor.none')} />
            )
          }
        </Load>
      </Sheet>
      {payer && <PaymentDialog student={payer} onClose={() => setPayer(null)} />}
    </Page>
  );
}
