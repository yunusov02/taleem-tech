import { keepPreviousData } from '@tanstack/react-query';
import { $api, type Schema } from '@/api/client';
import { useBranch } from '@/api/lists';
import { t } from '@/i18n';
import { formatMoney, formatNumber, startOfMonth, today } from '@/i18n/format';
import { Empty, Load, Sheet } from '@/ui/page';
import { Table } from '@/ui/table';
import { Figure } from './figure';
import { PeriodFilter, usePeriod } from './period';

type Report = Schema['Marketing'];
type Campaign = Report['campaigns'][number];

/** +125% has earned, −40% has not yet paid for itself. */
function Roi({ campaign: { roi_percent: roi } }: { campaign: Campaign }) {
  if (roi === null) return null;
  return (
    <span className={roi < 0 ? 'debt' : undefined}>
      {roi > 0 && '+'}
      {formatNumber(roi)}%
    </span>
  );
}

function share(students: number, leads: number): string {
  return leads ? `${Math.round((students / leads) * 100)}%` : '';
}

export function MarketingTab() {
  const query = $api.useQuery(
    'get',
    '/analytics/marketing',
    { params: { query: { ...usePeriod(), branch_id: useBranch() } } },
    { placeholderData: keepPreviousData },
  );
  return (
    <>
      <div className="filters">
        <PeriodFilter first={startOfMonth(today())} last={today()} />
      </div>
      <Load query={query}>
        {({ total, campaigns, sources }) => (
          <>
            <Total total={total} />
            <Sheet title={t('ads.campaigns')} isFlush>
              {campaigns.length ? (
                <>
                  <p className="sheet__note">{t('ads.campaignsHint')}</p>
                  <div className="table-tight">
                    <Table
                      rows={campaigns}
                      rowKey={(row) => row.id}
                      columns={[
                        {
                          title: t('common.name'),
                          cell: (row) => (
                            <>
                              {row.name}
                              <small className="cell-note">
                                {t(`leadSource.${row.source}`)}
                              </small>
                            </>
                          ),
                        },
                        {
                          title: t('ads.roi'),
                          cell: (row) => <Roi campaign={row} />,
                          isNumber: true,
                        },
                        {
                          title: t('campaign.leads'),
                          cell: (row) => t('campaign.leadsCount', { count: row.leads }),
                          isNumber: true,
                        },
                        {
                          title: t('campaign.students'),
                          cell: (row) => t('ads.studentsCount', { count: row.students }),
                          isNumber: true,
                        },
                        {
                          title: t('campaign.budget'),
                          cell: (row) => Number(row.spent) > 0 && formatMoney(row.spent),
                          isWideOnly: true,
                          isNumber: true,
                        },
                        {
                          title: t('ads.received'),
                          cell: (row) => (
                            <>
                              <span className="narrow-only">{t('ads.received')} </span>
                              {formatMoney(row.received)}
                            </>
                          ),
                          isNumber: true,
                        },
                        {
                          title: t('campaign.perStudent'),
                          cell: (row) => row.per_student && formatMoney(row.per_student),
                          isNumber: true,
                          isWideOnly: true,
                        },
                      ]}
                    />
                  </div>
                </>
              ) : (
                <Empty text={t('ads.noCampaigns')} />
              )}
            </Sheet>
            <Sheet title={t('ads.sources')} isFlush>
              {sources.length ? (
                <Table
                  rows={sources}
                  rowKey={(row) => row.source}
                  to={(row) => `/leads?source=${row.source}`}
                  columns={[
                    { title: t('lead.source'), cell: (row) => t(`leadSource.${row.source}`) },
                    {
                      title: t('campaign.leads'),
                      cell: (row) => t('campaign.leadsCount', { count: row.leads }),
                      isNumber: true,
                    },
                    {
                      title: t('ads.trials'),
                      cell: (row) => formatNumber(row.trials),
                      isNumber: true,
                      isWideOnly: true,
                    },
                    {
                      title: t('campaign.students'),
                      cell: (row) => t('ads.studentsCount', { count: row.students }),
                      isNumber: true,
                    },
                    {
                      title: t('ads.share'),
                      cell: (row) => share(row.students, row.leads),
                      isNumber: true,
                      isWideOnly: true,
                    },
                    {
                      title: t('ads.received'),
                      cell: (row) => formatMoney(row.received),
                      isNumber: true,
                    },
                  ]}
                />
              ) : (
                <Empty text={t('ads.noLeads')} />
              )}
            </Sheet>
          </>
        )}
      </Load>
    </>
  );
}

function Total({ total }: { total: Report['total'] }) {
  return (
    <div className="numbers">
      <Figure
        name={t('ads.spent')}
        value={formatMoney(total.spent)}
        note={t('ads.spentHint')}
      />
      <Figure name={t('ads.newcomers')} value={formatNumber(total.newcomers)} />
      <Figure
        name={t('ads.perStudent')}
        value={total.per_student && formatMoney(total.per_student)}
        note={t('ads.perStudentHint')}
      />
      <Figure
        name={t('stay.lifetime')}
        value={total.lifetime && formatMoney(total.lifetime)}
        note={
          total.times
            ? t('ads.times', { times: formatNumber(total.times) })
            : t('stay.lifetimeHint')
        }
      />
    </div>
  );
}
