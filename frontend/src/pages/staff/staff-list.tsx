import { keepPreviousData } from '@tanstack/react-query';
import { Plus } from 'lucide-react';
import { useState } from 'react';
import { $api } from '@/api/client';
import { useBranch } from '@/api/lists';
import { useCan } from '@/api/me';
import { t } from '@/i18n';
import { formatPhone } from '@/i18n/format';
import { Button } from '@/ui/button';
import { toOptions } from '@/ui/form';
import {
  Chip,
  Empty,
  FilterSelect,
  Load,
  Page,
  Pager,
  SearchBox,
  Segments,
  Sheet,
  useFilters,
} from '@/ui/page';
import { Table } from '@/ui/table';
import { DocumentsTab } from '@/pages/work/documents';
import { KpiTab } from '@/pages/work/kpi';
import { LeavesTab } from '@/pages/work/leaves';
import { StaffDialog, useRoles } from './staff-form';

const TABS = ['people', 'kpi', 'leaves', 'documents'] as const;

export function StaffListPage() {
  const filters = useFilters();
  const can = useCan();
  const [isAdding, setAdding] = useState(false);
  const tabs = TABS.filter((tab) => tab !== 'documents' || can('staff.manage'));
  const shown = tabs.find((tab) => tab === filters.get('tab')) ?? 'people';
  return (
    <Page
      title={t('menu.staff')}
      actions={
        can('accounts.manage') && (
          <Button variant="primary" icon={Plus} onClick={() => setAdding(true)}>
            {t('staff.new')}
          </Button>
        )
      }
    >
      <div className="filters">
        <Segments
          label={t('menu.staff')}
          value={shown}
          options={tabs.map((tab) => ({ value: tab, label: t(`staffTab.${tab}`) }))}
          onChange={(tab) =>
            filters.set({ tab: tab === 'people' ? null : tab, show: null, q: null, role: null })
          }
        />
      </div>
      {shown === 'people' && <People />}
      {shown === 'kpi' && <KpiTab />}
      {shown === 'leaves' && <LeavesTab />}
      {shown === 'documents' && <DocumentsTab />}
      {isAdding && <StaffDialog onClose={() => setAdding(false)} />}
    </Page>
  );
}

function People() {
  const filters = useFilters();
  const roles = useRoles();
  const shown = filters.get('show') === 'off' ? 'off' : 'active';
  const query = $api.useQuery(
    'get',
    '/staff',
    {
      params: {
        query: {
          branch_id: useBranch(),
          q: filters.sent('q'),
          role_id: filters.sent('role'),
          is_active: shown === 'active',
          ...filters.paging,
        },
      },
    },
    { placeholderData: keepPreviousData },
  );
  return (
    <>
      <div className="filters">
        <SearchBox
          label={t('staff.search')}
          value={filters.get('q')}
          onChange={(q) => filters.set({ q })}
        />
        <FilterSelect
          label={t('staff.role')}
          value={filters.get('role')}
          options={toOptions(roles)}
          onChange={(role) => filters.set({ role })}
        />
        <Segments
          label={t('common.status')}
          value={shown}
          options={[
            { value: 'active', label: t('staff.show.active') },
            { value: 'off', label: t('staff.show.off') },
          ]}
          onChange={(show) => filters.set({ show: show === 'off' ? show : null })}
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
                  to={(row) => `/staff/${row.id}`}
                  columns={[
                    {
                      title: t('student.firstName'),
                      cell: (row) => `${row.first_name} ${row.last_name}`,
                    },
                    {
                      title: t('common.phone'),
                      cell: (row) => (
                        <span className="number">{formatPhone(row.phone_number)}</span>
                      ),
                    },
                    {
                      title: t('staff.role'),
                      cell: (row) => (
                        <span className="chips">
                          {row.roles.map(({ id, name }) => (
                            <Chip key={id}>{name}</Chip>
                          ))}
                        </span>
                      ),
                    },
                    {
                      title: t('staff.username'),
                      cell: (row) => row.username,
                      isWideOnly: true,
                    },
                  ]}
                />
                <Pager total={total} filters={filters} />
              </>
            ) : (
              <Empty text={t('common.nothingFound')} />
            )
          }
        </Load>
      </Sheet>
    </>
  );
}
