import { $api } from '@/api/client';
import { useColleagues } from '@/api/lists';
import { t } from '@/i18n';
import { formatMoment } from '@/i18n/format';
import { toOptions } from '@/ui/form';
import { Chip, Empty, FilterSelect, Load, Pager, Sheet, useFilters } from '@/ui/page';
import { Table } from '@/ui/table';
import { describeChange, ENTITIES, entityName } from './changes';

const TONE = { create: 'good', update: 'info', delete: 'bad' } as const;

/** Who changed what. Nothing here can be changed or deleted. */
export function ChangeLog() {
  const filters = useFilters();
  const staff = useColleagues();
  const query = $api.useQuery('get', '/audit-log', {
    params: {
      query: {
        entity: filters.sent('entity'),
        staff_id: filters.sent('staff'),
        day_from: filters.sent('from'),
        day_to: filters.sent('to'),
        ...filters.paging,
      },
    },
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
        <FilterSelect
          label={t('log.what')}
          value={filters.get('entity')}
          options={ENTITIES.map((value) => ({ value, label: entityName(value) }))}
          onChange={(value) => filters.set({ entity: value })}
        />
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
      </div>
      <Sheet isFlush title={t('settings.log')}>
        <Load query={query}>
          {({ items, total }) =>
            items.length ? (
              <>
                <Table
                  rows={items}
                  rowKey={(row) => row.id}
                  columns={[
                    {
                      title: t('log.what'),
                      cell: (row) => (
                        <>
                          {entityName(row.entity)}
                          {row.name && `: ${row.name}`}
                          <small className="cell-note">
                            {row.staff_name ?? t('log.system')}
                            {row.roles && `, ${row.roles}`}
                          </small>
                        </>
                      ),
                    },
                    {
                      title: t('log.action'),
                      cell: (row) => (
                        <Chip tone={TONE[row.action]}>{t(`log.did.${row.action}`)}</Chip>
                      ),
                    },
                    {
                      title: t('log.changes'),
                      cell: (row) => {
                        const changes = describeChange(row);
                        const list = (
                          <ul className="changes">
                            {changes.map(({ field, text }) => (
                              <li key={field}>
                                <span>{field}:</span> {text}
                              </li>
                            ))}
                          </ul>
                        );
                        if (changes.length < 4) return list;
                        return (
                          <details>
                            <summary>{t('log.fields', { count: changes.length })}</summary>
                            {list}
                          </details>
                        );
                      },
                    },
                    { title: t('log.when'), cell: (row) => formatMoment(row.created_at) },
                  ]}
                />
                <Pager total={total} filters={filters} />
              </>
            ) : (
              <Empty text={t('common.empty')} />
            )
          }
        </Load>
      </Sheet>
    </>
  );
}
