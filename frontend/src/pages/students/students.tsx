import { keepPreviousData } from '@tanstack/react-query';
import { Plus } from 'lucide-react';
import { useState } from 'react';
import { $api, type Schema } from '@/api/client';
import { useBranch, useOpenGroups } from '@/api/lists';
import { useCan } from '@/api/me';
import { t } from '@/i18n';
import { formatPhone } from '@/i18n/format';
import { Button } from '@/ui/button';
import { toOptions } from '@/ui/form';
import { Balance } from '@/ui/money';
import {
  Chip,
  Empty,
  FilterSelect,
  Load,
  Page,
  Pager,
  SearchBox,
  Sheet,
  useFilters,
} from '@/ui/page';
import { Table, type Column } from '@/ui/table';
import { StudentDialog } from './student-form';

const STATUSES = ['active', 'frozen', 'graduated', 'left'] as const;
const TONE = { active: 'good', frozen: 'warn', graduated: 'info', left: 'off' } as const;

export function StudentStatusChip({ status }: { status: Schema['StudentStatus'] }) {
  return <Chip tone={TONE[status]}>{t(`studentStatus.${status}`)}</Chip>;
}

export function StudentsPage() {
  const filters = useFilters();
  const can = useCan();
  const branch_id = useBranch();
  const groups = useOpenGroups(branch_id, can('groups.read'));
  const [isAdding, setAdding] = useState(false);
  const query = $api.useQuery(
    'get',
    '/students',
    {
      params: {
        query: {
          branch_id,
          q: filters.sent('q'),
          group_id: filters.sent('group'),
          status: filters.sent<Schema['StudentStatus']>('status'),
          ...filters.paging,
        },
      },
    },
    { placeholderData: keepPreviousData },
  );
  const isFiltered = ['q', 'group', 'status'].some(filters.get);
  const columns: Column<Schema['StudentRead']>[] = [
    { title: t('student.firstName'), cell: (row) => `${row.first_name} ${row.last_name}` },
    {
      title: t('common.phone'),
      cell: (row) =>
        row.phone_number && <span className="number">{formatPhone(row.phone_number)}</span>,
    },
    { title: t('common.status'), cell: (row) => <StudentStatusChip status={row.status} /> },
    { title: t('common.branch'), cell: (row) => row.branch.name, isWideOnly: true },
    { title: t('student.code'), cell: (row) => row.code, isWideOnly: true },
  ];
  if (can('payments.read'))
    columns.push({
      title: t('student.balance'),
      cell: (row) => <Balance value={row.balance} />,
      isNumber: true,
    });

  return (
    <Page
      title={t('menu.students')}
      actions={
        can('students.manage') && (
          <Button variant="primary" icon={Plus} onClick={() => setAdding(true)}>
            {t('student.new')}
          </Button>
        )
      }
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
          label={t('common.status')}
          value={filters.get('status')}
          options={STATUSES.map((value) => ({ value, label: t(`studentStatus.${value}`) }))}
          onChange={(status) => filters.set({ status })}
        />
      </div>
      <Sheet isFlush>
        <Load query={query}>
          {({ items, total }) =>
            items.length ? (
              <>
                <Table
                  rows={items}
                  columns={columns}
                  rowKey={(row) => row.id}
                  to={(row) => `/students/${row.id}`}
                />
                <Pager total={total} filters={filters} />
              </>
            ) : (
              <Empty text={isFiltered ? t('common.nothingFound') : t('student.empty')} />
            )
          }
        </Load>
      </Sheet>
      {isAdding && <StudentDialog onClose={() => setAdding(false)} />}
    </Page>
  );
}
