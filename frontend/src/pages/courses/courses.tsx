import { keepPreviousData } from '@tanstack/react-query';
import { Plus } from 'lucide-react';
import { useState } from 'react';
import { $api } from '@/api/client';
import { useCan } from '@/api/me';
import { t } from '@/i18n';
import { Button } from '@/ui/button';
import { Chip, Empty, Load, Page, Pager, SearchBox, Sheet, useFilters } from '@/ui/page';
import { Table } from '@/ui/table';
import { priceOf } from '@/pages/groups/groups';
import { CourseDialog } from './course-form';

export function CoursesPage() {
  const filters = useFilters();
  const canManage = useCan()('courses.manage');
  const [isAdding, setAdding] = useState(false);
  const query = $api.useQuery(
    'get',
    '/courses',
    { params: { query: { q: filters.sent('q'), ...filters.paging } } },
    { placeholderData: keepPreviousData },
  );
  return (
    <Page
      title={t('menu.courses')}
      actions={
        canManage && (
          <Button variant="primary" icon={Plus} onClick={() => setAdding(true)}>
            {t('course.new')}
          </Button>
        )
      }
    >
      <div className="filters">
        <SearchBox
          label={t('course.search')}
          value={filters.get('q')}
          onChange={(q) => filters.set({ q })}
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
                  to={(row) => `/courses/${row.id}`}
                  columns={[
                    { title: t('common.name'), cell: (row) => row.name },
                    { title: t('group.price'), cell: priceOf },
                    { title: t('course.level'), cell: (row) => row.level },
                    {
                      title: t('common.status'),
                      cell: (row) =>
                        !row.is_active && <Chip tone="off">{t('course.off')}</Chip>,
                    },
                  ]}
                />
                <Pager total={total} filters={filters} />
              </>
            ) : (
              <Empty text={filters.get('q') ? t('common.nothingFound') : t('course.empty')} />
            )
          }
        </Load>
      </Sheet>
      {isAdding && <CourseDialog onClose={() => setAdding(false)} />}
    </Page>
  );
}
