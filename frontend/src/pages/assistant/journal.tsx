import { $api } from '@/api/client';
import { useColleagues } from '@/api/lists';
import { t } from '@/i18n';
import { formatMoment } from '@/i18n/format';
import { toOptions } from '@/ui/form';
import { Empty, FilterSelect, Load, Pager, Sheet, useFilters } from '@/ui/page';
import { Table } from '@/ui/table';
import { toolNames } from './tools';

/** What was read by the AI, and for whom. */
export function Journal() {
  const filters = useFilters();
  const staff = useColleagues();
  const query = $api.useQuery('get', '/assistant/calls', {
    params: { query: { staff_id: filters.sent('staff'), ...filters.paging } },
  });
  return (
    <>
      <div className="filters">
        <FilterSelect
          label={t('log.who')}
          value={filters.get('staff')}
          options={toOptions(staff)}
          onChange={(value) => filters.set({ staff: value })}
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
                  columns={[
                    {
                      title: t('assistant.whatRead'),
                      cell: (row) => (
                        <>
                          {toolNames([row.tool])}
                          <small className="cell-note">{inWords(row.arguments)}</small>
                          {row.error && <small className="cell-note debt">{row.error}</small>}
                        </>
                      ),
                    },
                    { title: t('log.who'), cell: (row) => row.member.name },
                    {
                      title: t('assistant.through'),
                      cell: (row) => row.connection?.name ?? t('assistant.chat'),
                    },
                    { title: t('log.when'), cell: (row) => formatMoment(row.created_at) },
                  ]}
                />
                <Pager total={total} filters={filters} />
              </>
            ) : (
              <Empty text={t('assistant.nothingRead')} />
            )
          }
        </Load>
      </Sheet>
    </>
  );
}

const inWords = (given: Record<string, unknown>) =>
  Object.entries(given)
    .map(([name, value]) => `${name}: ${String(value)}`)
    .join(', ');
