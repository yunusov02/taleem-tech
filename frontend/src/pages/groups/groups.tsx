import { keepPreviousData } from '@tanstack/react-query';
import { Plus } from 'lucide-react';
import { useState } from 'react';
import { $api, type Schema } from '@/api/client';
import { useBranch, useCourses } from '@/api/lists';
import { useCan, useMe } from '@/api/me';
import { t } from '@/i18n';
import { formatMoney } from '@/i18n/format';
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
  Sheet,
  useFilters,
} from '@/ui/page';
import { Table } from '@/ui/table';
import { GroupDialog, useTeacherOptions } from './group-form';

const STATUSES: Schema['GroupStatus'][] = ['active', 'forming', 'completed', 'cancelled'];
const TONE = { active: 'good', forming: 'info', completed: 'off', cancelled: 'off' } as const;

export function GroupStatusChip({ status }: { status: Schema['GroupStatus'] }) {
  return <Chip tone={TONE[status]}>{t(`groupStatus.${status}`)}</Chip>;
}

export function priceOf(group: { price: string; price_type: Schema['PriceType'] }): string {
  const what = t(`priceType.${group.price_type}`);
  return group.price_type === 'free'
    ? what
    : `${formatMoney(group.price)}, ${what.toLowerCase()}`;
}

export function GroupsPage() {
  const filters = useFilters();
  const courses = useCourses();
  const teachers = useTeacherOptions();
  const { own_groups_only } = useMe();
  const canManage = useCan()('groups.manage');
  const [isAdding, setAdding] = useState(false);
  const query = $api.useQuery(
    'get',
    '/groups',
    {
      params: {
        query: {
          branch_id: useBranch(),
          q: filters.sent('q'),
          course_id: filters.sent('course'),
          teacher_id: filters.sent('teacher'),
          status: filters.sent<Schema['GroupStatus']>('status'),
          ...filters.paging,
        },
      },
    },
    { placeholderData: keepPreviousData },
  );
  const isFiltered = ['q', 'course', 'teacher', 'status'].some(filters.get);
  return (
    <Page
      title={t('menu.groups')}
      actions={
        canManage && (
          <Button variant="primary" icon={Plus} onClick={() => setAdding(true)}>
            {t('group.new')}
          </Button>
        )
      }
    >
      <div className="filters">
        <SearchBox
          label={t('group.search')}
          value={filters.get('q')}
          onChange={(q) => filters.set({ q })}
        />
        <FilterSelect
          label={t('group.course')}
          value={filters.get('course')}
          options={toOptions(courses)}
          onChange={(course) => filters.set({ course })}
        />
        {!own_groups_only && (
          <FilterSelect
            label={t('group.teacher')}
            value={filters.get('teacher')}
            options={teachers}
            onChange={(teacher) => filters.set({ teacher })}
          />
        )}
        <FilterSelect
          label={t('group.status')}
          value={filters.get('status')}
          options={STATUSES.map((value) => ({ value, label: t(`groupStatus.${value}`) }))}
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
                  rowKey={(row) => row.id}
                  to={(row) => `/groups/${row.id}`}
                  columns={[
                    { title: t('group.name'), cell: (row) => row.name },
                    {
                      title: t('group.teacher'),
                      cell: (row) => row.teacher?.name ?? t('group.noTeacher'),
                    },
                    {
                      title: t('group.status'),
                      cell: (row) => <GroupStatusChip status={row.status} />,
                    },
                    { title: t('group.course'), cell: (row) => row.course.name },
                    {
                      title: t('common.branch'),
                      cell: (row) => row.branch.name,
                      isWideOnly: true,
                    },
                    { title: t('group.price'), cell: priceOf, isWideOnly: true },
                  ]}
                />
                <Pager total={total} filters={filters} />
              </>
            ) : (
              <Empty text={isFiltered ? t('common.nothingFound') : t('group.empty')} />
            )
          }
        </Load>
      </Sheet>
      {isAdding && <GroupDialog onClose={() => setAdding(false)} />}
    </Page>
  );
}
