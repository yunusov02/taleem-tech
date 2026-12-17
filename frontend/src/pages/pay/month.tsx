import { keepPreviousData } from '@tanstack/react-query';
import { Calculator } from 'lucide-react';
import { useState } from 'react';
import { $api, api } from '@/api/client';
import { useCan } from '@/api/me';
import { send } from '@/api/query';
import { t } from '@/i18n';
import { formatMoney, formatMonth } from '@/i18n/format';
import { Button } from '@/ui/button';
import { Menu, type MenuAction } from '@/ui/menu';
import { Balance } from '@/ui/money';
import { ask, useAction } from '@/ui/overlays';
import { Chip, Empty, Load, Page, Pager, PAGE_SIZE, Sheet, useFilters } from '@/ui/page';
import { PaperButton, paperUrl } from '@/ui/paper';
import { Table } from '@/ui/table';
import { STATUS_TONE } from './breakdown';
import { AdvanceDialog, PayDialog } from './dialogs';
import { MonthPicker, useMonth } from './month-picker';

const ALL = 100;

/** What everybody has earned in a month. */
export function PayPage() {
  const month = useMonth();
  const canManage = useCan()('payroll.manage');
  const filters = useFilters();
  const { run, isBusy } = useAction();
  const [opened, setOpened] = useState<'advance' | 'pay' | null>(null);
  const query = $api.useQuery(
    'get',
    '/payrolls',
    { params: { query: { period: month, limit: ALL, skip: (filters.page - 1) * PAGE_SIZE } } },
    { placeholderData: keepPreviousData },
  );
  const rows = query.data?.items ?? [];
  const sum = (status?: string) =>
    rows
      .filter((row) => !status || row.status === status)
      .reduce((total, row) => total + Number(row.total), 0);
  const isWhole = query.data?.total === rows.length;
  const has = (status: string) => rows.some((row) => row.status === status);

  function count() {
    run(() => send(api.POST('/payrolls/count', { body: { period: month } })), t('pay.counted'));
  }

  async function approveAll() {
    const isSure = await ask({
      title: t('pay.approveAll'),
      text: t('pay.approveAllText', { month: formatMonth(month) }),
      action: t('pay.approve'),
    });
    if (isSure)
      run(
        () => send(api.POST('/payrolls/approve', { body: { period: month } })),
        t('pay.approved'),
      );
  }

  const actions: MenuAction[] = [
    { label: t('pay.giveAdvance'), onSelect: () => setOpened('advance') },
  ];
  if (has('draft')) actions.push({ label: t('pay.approveAll'), onSelect: approveAll });
  if (has('approved'))
    actions.push({ label: t('pay.payAll'), onSelect: () => setOpened('pay') });

  return (
    <Page
      title={t('menu.pay')}
      actions={
        canManage && (
          <>
            <Button variant="primary" icon={Calculator} isBusy={isBusy} onClick={count}>
              {t('pay.count')}
            </Button>
            {rows.length > 0 && (
              <PaperButton href={paperUrl('/payrolls/sheet', { period: month })} label={t('pay.sheet')} />
            )}
            <Menu label={t('action.manage')} actions={actions} />
          </>
        )
      }
    >
      <div className="filters">
        <MonthPicker />
      </div>
      {isWhole && rows.length > 0 && (
        <div className="numbers">
          <div className="numbers__item">
            <span>{t('pay.total')}</span>
            <strong>{formatMoney(sum())}</strong>
          </div>
          <div className="numbers__item">
            <span>{t('payrollStatus.paid')}</span>
            <strong>{formatMoney(sum('paid'))}</strong>
          </div>
          <div className="numbers__item">
            <span>{t('pay.left')}</span>
            <strong>{formatMoney(sum() - sum('paid'))}</strong>
          </div>
        </div>
      )}
      <Sheet isFlush>
        <Load query={query}>
          {({ items, total }) =>
            items.length ? (
              <>
                <Table
                  rows={items}
                  rowKey={(row) => row.id}
                  to={(row) => `/pay/${row.staff.id}?month=${month.slice(0, 7)}`}
                  columns={[
                    { title: t('pay.person'), cell: (row) => row.staff.name },
                    {
                      title: t('common.status'),
                      cell: (row) => (
                        <Chip tone={STATUS_TONE[row.status]}>{t(`payrollStatus.${row.status}`)}</Chip>
                      ),
                    },
                    {
                      title: t('pay.earned'),
                      cell: (row) =>
                        formatMoney(
                          row.lines
                            .filter(({ kind }) => kind !== 'advance')
                            .reduce((all, line) => all + Number(line.amount), 0),
                        ),
                      isNumber: true,
                      isWideOnly: true,
                    },
                    {
                      title: t('payrollLine.advance'),
                      cell: (row) => {
                        const given = row.lines
                          .filter(({ kind }) => kind === 'advance')
                          .reduce((all, line) => all - Number(line.amount), 0);
                        return given ? formatMoney(given) : null;
                      },
                      isNumber: true,
                      isWideOnly: true,
                    },
                    {
                      title: t('pay.inHand'),
                      cell: (row) => <Balance value={row.total} />,
                      isNumber: true,
                    },
                  ]}
                />
                {total > ALL && <Pager total={total} filters={filters} />}
              </>
            ) : (
              <Empty text={t('pay.empty')} />
            )
          }
        </Load>
      </Sheet>
      {opened === 'advance' && <AdvanceDialog month={month} onClose={() => setOpened(null)} />}
      {opened === 'pay' && (
        <PayDialog month={month} total={sum('approved')} onClose={() => setOpened(null)} />
      )}
    </Page>
  );
}
