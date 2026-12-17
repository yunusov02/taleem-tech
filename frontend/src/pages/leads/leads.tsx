import { keepPreviousData } from '@tanstack/react-query';
import { Plus } from 'lucide-react';
import { useState, type DragEvent } from 'react';
import { Link } from 'react-router';
import { $api, type Schema } from '@/api/client';
import { useBranch, useCampaigns, useColleagues, useStages } from '@/api/lists';
import { useCan } from '@/api/me';
import { t } from '@/i18n';
import { formatMoment, formatPhone } from '@/i18n/format';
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
  type Filters,
} from '@/ui/page';
import { Table } from '@/ui/table';
import { LeadDialog, SOURCES } from './lead-form';
import { leadName, useMoveLead } from './move';

type Lead = Schema['LeadRead'];
const TONE = { open: 'info', won: 'good', lost: 'off' } as const;

export function StageChip({ stage }: { stage: Schema['StageRead'] }) {
  return <Chip tone={TONE[stage.kind]}>{stage.name}</Chip>;
}

export function LeadsPage() {
  const filters = useFilters();
  const colleagues = useColleagues();
  const campaigns = useCampaigns();
  const stages = useStages();
  const canManage = useCan()('leads.manage');
  const [isAdding, setAdding] = useState(false);
  const view = filters.get('view') === 'list' ? 'list' : 'board';
  const wanted = {
    q: filters.sent('q'),
    branch_id: useBranch(),
    source: filters.sent<Schema['LeadSource']>('source'),
    assigned_to_id: filters.sent('assigned'),
    campaign_id: filters.sent('campaign'),
  };
  return (
    <Page
      title={t('menu.leads')}
      actions={
        canManage && (
          <Button variant="primary" icon={Plus} onClick={() => setAdding(true)}>
            {t('lead.new')}
          </Button>
        )
      }
    >
      <div className="filters">
        <Segments
          label={t('lead.view')}
          value={view}
          options={[
            { value: 'board', label: t('lead.board') },
            { value: 'list', label: t('lead.list') },
          ]}
          onChange={(next) => filters.set({ view: next === 'list' ? 'list' : null, stage: null })}
        />
        <SearchBox
          label={t('lead.search')}
          value={filters.get('q')}
          onChange={(q) => filters.set({ q })}
        />
        <FilterSelect
          label={t('lead.source')}
          value={filters.get('source')}
          options={SOURCES.map((value) => ({ value, label: t(`leadSource.${value}`) }))}
          onChange={(source) => filters.set({ source })}
        />
        <FilterSelect
          label={t('lead.assigned')}
          value={filters.get('assigned')}
          options={toOptions(colleagues)}
          onChange={(assigned) => filters.set({ assigned })}
        />
        {view === 'list' && (
          <FilterSelect
            label={t('lead.stage')}
            value={filters.get('stage')}
            options={toOptions(stages)}
            onChange={(stage) => filters.set({ stage })}
          />
        )}
        {campaigns.length > 0 && (
          <FilterSelect
            label={t('menu.campaigns')}
            value={filters.get('campaign')}
            options={toOptions(campaigns)}
            onChange={(campaign) => filters.set({ campaign })}
          />
        )}
      </div>
      {view === 'board' ? (
        <Board wanted={wanted} filters={filters} />
      ) : (
        <List wanted={wanted} filters={filters} />
      )}
      {isAdding && <LeadDialog onClose={() => setAdding(false)} />}
    </Page>
  );
}

type Wanted = {
  q?: string;
  branch_id?: string;
  source?: Schema['LeadSource'];
  assigned_to_id?: string;
  campaign_id?: string;
};

// --- board ----------------------------------------------------------------

function Board({ wanted, filters }: { wanted: Wanted; filters: Filters }) {
  const canManage = useCan()('leads.manage');
  const { move, dialog } = useMoveLead();
  const [dragged, setDragged] = useState<Lead | null>(null);
  const [over, setOver] = useState<string | null>(null);
  const query = $api.useQuery(
    'get',
    '/leads/board',
    { params: { query: wanted } },
    { placeholderData: keepPreviousData },
  );

  function drop(event: DragEvent, stage: Schema['StageRead']) {
    event.preventDefault();
    if (dragged) move(dragged, stage);
    setDragged(null);
    setOver(null);
  }

  return (
    <Load query={query}>
      {(columns) => (
        <div className="board">
          {columns.map(({ stage, total, leads }) => (
            <section
              key={stage.id}
              className="board__column"
              data-kind={stage.kind}
              data-over={(dragged && over === stage.id) || undefined}
              onDragOver={(event) => {
                if (!dragged) return;
                event.preventDefault();
                setOver(stage.id);
              }}
              onDrop={(event) => drop(event, stage)}
            >
              <header>
                <h2>{stage.name}</h2>
                <span className="number">{total}</span>
              </header>
              <ul>
                {leads.map((lead) => (
                  <li
                    key={lead.id}
                    draggable={canManage}
                    onDragStart={() => setDragged(lead)}
                    onDragEnd={() => setDragged(null)}
                  >
                    <LeadCard lead={lead} />
                  </li>
                ))}
              </ul>
              {!leads.length && <p className="board__empty">{t('lead.emptyStage')}</p>}
              {total > leads.length && (
                <Button
                  variant="quiet"
                  size="small"
                  onClick={() => filters.set({ view: 'list', stage: stage.id })}
                >
                  {t('lead.showAll', { count: total - leads.length })}
                </Button>
              )}
            </section>
          ))}
          {dialog}
        </div>
      )}
    </Load>
  );
}

function LeadCard({ lead }: { lead: Lead }) {
  return (
    <Link to={`/leads/${lead.id}`} className="lead-card" draggable={false}>
      <strong>{leadName(lead)}</strong>
      {lead.name && <span className="number">{formatPhone(lead.phone_number)}</span>}
      {lead.course && <span>{lead.course.name}</span>}
      {lead.lost_reason && <span>{t(`lostReason.${lead.lost_reason}`)}</span>}
      <small>
        {t(`leadSource.${lead.source}`)}, {formatMoment(lead.created_at)}
      </small>
    </Link>
  );
}

// --- list -----------------------------------------------------------------

function List({ wanted, filters }: { wanted: Wanted; filters: Filters }) {
  const isFiltered = !!filters.get('stage') || Object.values(wanted).some(Boolean);
  const query = $api.useQuery(
    'get',
    '/leads',
    { params: { query: { ...wanted, stage_id: filters.sent('stage'), ...filters.paging } } },
    { placeholderData: keepPreviousData },
  );
  return (
    <Sheet isFlush>
      <Load query={query}>
        {({ items, total }) =>
          items.length ? (
            <>
              <Table
                rows={items}
                rowKey={(lead) => lead.id}
                to={(lead) => `/leads/${lead.id}`}
                columns={[
                  { title: t('lead.name'), cell: (lead) => lead.name ?? t('lead.noName') },
                  {
                    title: t('common.phone'),
                    cell: (lead) => (
                      <span className="number">{formatPhone(lead.phone_number)}</span>
                    ),
                  },
                  { title: t('lead.stage'), cell: (lead) => <StageChip stage={lead.stage} /> },
                  { title: t('lead.course'), cell: (lead) => lead.course?.name },
                  {
                    title: t('lead.source'),
                    cell: (lead) => t(`leadSource.${lead.source}`),
                    isWideOnly: true,
                  },
                  {
                    title: t('lead.assigned'),
                    cell: (lead) => lead.assigned_to?.name,
                    isWideOnly: true,
                  },
                  { title: t('lead.created'), cell: (lead) => formatMoment(lead.created_at) },
                ]}
              />
              <Pager total={total} filters={filters} />
            </>
          ) : (
            <Empty text={isFiltered ? t('common.nothingFound') : t('lead.empty')} />
          )
        }
      </Load>
    </Sheet>
  );
}
