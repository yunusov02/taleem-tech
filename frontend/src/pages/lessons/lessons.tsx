import { keepPreviousData } from '@tanstack/react-query';
import { $api } from '@/api/client';
import { useBranch } from '@/api/lists';
import { t, type Key } from '@/i18n';
import { formatMoment, today } from '@/i18n/format';
import { Empty, Load, Page, Pager, Segments, Sheet, useFilters } from '@/ui/page';
import { Table } from '@/ui/table';
import { LessonState, teacherOf } from './parts';

const SHOWN = ['today', 'unmarked', 'held', 'planned', 'cancelled'] as const;
type Shown = (typeof SHOWN)[number];

function filterOf(shown: Shown) {
  const day = today();
  switch (shown) {
    case 'today':
      return { day_from: day, day_to: day };
    case 'unmarked':
      return { unmarked: true };
    case 'planned':
      return { status: 'planned' as const, day_from: day };
    default:
      return { status: shown };
  }
}

export function LessonsPage() {
  const filters = useFilters();
  const branch_id = useBranch();
  const shown = SHOWN.find((name) => name === filters.get('show')) ?? 'today';
  const query = $api.useQuery(
    'get',
    '/lessons',
    { params: { query: { ...filterOf(shown), branch_id, ...filters.paging } } },
    { placeholderData: keepPreviousData },
  );
  return (
    <Page title={t('menu.lessons')}>
      <div className="filters filters--scroll">
        <Segments
          label={t('lesson.state')}
          value={shown}
          options={SHOWN.map((value) => ({ value, label: t(`lesson.show.${value}` as Key) }))}
          onChange={(show) => filters.set({ show })}
        />
      </div>
      <Sheet isFlush>
        <Load query={query}>
          {({ items, total }) =>
            items.length ? (
              <>
                <Table
                  rows={items}
                  rowKey={(lesson) => lesson.id}
                  to={(lesson) => `/lessons/${lesson.id}`}
                  columns={[
                    { title: t('lesson.group'), cell: (lesson) => lesson.group.name },
                    { title: t('common.time'), cell: (lesson) => formatMoment(lesson.starts_at) },
                    { title: t('lesson.state'), cell: (lesson) => <LessonState lesson={lesson} /> },
                    { title: t('lesson.teacher'), cell: teacherOf },
                    { title: t('lesson.room'), cell: (lesson) => lesson.room?.name },
                    {
                      title: t('lesson.topic'),
                      cell: (lesson) => lesson.topic?.name ?? lesson.cancel_reason,
                      isWideOnly: true,
                    },
                  ]}
                />
                <Pager total={total} filters={filters} />
              </>
            ) : (
              <Empty
                text={
                  shown === 'unmarked'
                    ? t('lesson.noUnmarked')
                    : shown === 'today'
                      ? t('today.noLessons')
                      : undefined
                }
              />
            )
          }
        </Load>
      </Sheet>
    </Page>
  );
}
