import { keepPreviousData } from '@tanstack/react-query';
import { Copy, Pencil, Plus, Trash2 } from 'lucide-react';
import { useState } from 'react';
import { $api, api, type Schema } from '@/api/client';
import { useBranch } from '@/api/lists';
import { useCan } from '@/api/me';
import { send } from '@/api/query';
import { t } from '@/i18n';
import { formatDate, formatMoney } from '@/i18n/format';
import { Button, LinkButton } from '@/ui/button';
import { Dialog } from '@/ui/dialog';
import { Field } from '@/ui/form';
import { ask, toast, useAction } from '@/ui/overlays';
import { Empty, Facts, Load, Page, Pager, SearchBox, Sheet, useFilters } from '@/ui/page';
import { Table } from '@/ui/table';
import { CampaignDialog } from './campaign-form';

type Campaign = Schema['CampaignRead'];
type Opened = { what: 'form'; campaign?: Campaign } | { what: 'links'; campaign: Campaign };

/** What one of them has cost, when there is something to divide. */
function costOf(campaign: Campaign, count: number): string | null {
  const budget = Number(campaign.budget);
  return budget && count ? formatMoney(Math.round(budget / count)) : null;
}

function daysOf({ starts_on: first, ends_on: last }: Campaign): string | null {
  if (first && last) return `${formatDate(first)} – ${formatDate(last)}`;
  if (first) return t('campaign.since', { day: formatDate(first) });
  return last && t('campaign.until', { day: formatDate(last) });
}

export function CampaignsPage() {
  const filters = useFilters();
  const canManage = useCan()('leads.manage');
  const [opened, setOpened] = useState<Opened | null>(null);
  const close = () => setOpened(null);
  const showLinks = (campaign: Campaign) => setOpened({ what: 'links', campaign });
  const params = { query: { q: filters.sent('q'), branch_id: useBranch(), ...filters.paging } };
  const query = $api.useQuery(
    'get',
    '/campaigns',
    { params },
    { placeholderData: keepPreviousData },
  );
  return (
    <Page
      title={t('menu.campaigns')}
      actions={
        canManage && (
          <Button variant="primary" icon={Plus} onClick={() => setOpened({ what: 'form' })}>
            {t('campaign.new')}
          </Button>
        )
      }
    >
      <div className="filters">
        <SearchBox
          label={t('campaign.search')}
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
                  onOpen={showLinks}
                  columns={[
                    { title: t('common.name'), cell: (row) => row.name },
                    { title: t('lead.source'), cell: (row) => t(`leadSource.${row.source}`) },
                    { title: t('campaign.days'), cell: daysOf, isWideOnly: true },
                    {
                      title: t('campaign.leads'),
                      cell: (row) => t('campaign.leadsCount', { count: row.leads }),
                      isNumber: true,
                    },
                    {
                      title: t('campaign.students'),
                      cell: (row) => row.students,
                      isNumber: true,
                      isWideOnly: true,
                    },
                    {
                      title: t('campaign.budget'),
                      cell: (row) => Number(row.budget) > 0 && formatMoney(row.budget),
                      isNumber: true,
                    },
                    {
                      title: t('campaign.perLead'),
                      cell: (row) => costOf(row, row.leads),
                      isNumber: true,
                      isWideOnly: true,
                    },
                  ]}
                />
                <Pager total={total} filters={filters} />
              </>
            ) : (
              <Empty text={filters.get('q') ? t('common.nothingFound') : t('campaign.empty')} />
            )
          }
        </Load>
      </Sheet>
      {opened?.what === 'form' && (
        <CampaignDialog campaign={opened.campaign} onClose={close} onSaved={showLinks} />
      )}
      {opened?.what === 'links' && (
        <LinksDialog
          campaign={opened.campaign}
          onClose={close}
          onEdit={() => setOpened({ what: 'form', campaign: opened.campaign })}
        />
      )}
    </Page>
  );
}

function LinksDialog({
  campaign,
  onClose,
  onEdit,
}: {
  campaign: Campaign;
  onClose: () => void;
  onEdit: () => void;
}) {
  const canManage = useCan()('leads.manage');
  const { run } = useAction();

  async function remove() {
    const isSure = await ask({
      title: t('common.deleteSure', { name: campaign.name }),
      text: t('campaign.deleteText'),
      action: t('action.delete'),
      isDangerous: true,
    });
    if (!isSure) return;
    const params = { path: { campaign_id: campaign.id } };
    const isDone = await run(
      () => send(api.DELETE('/campaigns/{campaign_id}', { params })),
      t('common.deleted'),
    );
    if (isDone) onClose();
  }

  return (
    <Dialog title={campaign.name} onClose={onClose}>
      <p>{t('campaign.linksText')}</p>
      <LinkLine label={t('campaign.formLink')} link={campaign.form_link} />
      {campaign.telegram_link && (
        <LinkLine label={t('campaign.telegramLink')} link={campaign.telegram_link} />
      )}
      <div className="facts-in-two">
        <Facts
          rows={[
            [t('lead.source'), t(`leadSource.${campaign.source}`)],
            [t('common.branch'), campaign.branch.name],
            [t('lead.course'), campaign.course?.name],
            [t('campaign.days'), daysOf(campaign)],
            [t('campaign.budget'), Number(campaign.budget) > 0 && formatMoney(campaign.budget)],
            [t('campaign.leads'), campaign.leads],
            [t('campaign.perLead'), costOf(campaign, campaign.leads)],
            [t('campaign.students'), campaign.students],
            [t('campaign.perStudent'), costOf(campaign, campaign.students)],
          ]}
        />
      </div>
      <div className="form-actions">
        {canManage && (
          <>
            <Button variant="quiet" icon={Trash2} onClick={remove}>
              {t('action.delete')}
            </Button>
            <Button icon={Pencil} onClick={onEdit}>
              {t('action.edit')}
            </Button>
          </>
        )}
        <LinkButton to={`/leads?view=list&campaign=${campaign.id}`} variant="primary">
          {t('campaign.showLeads')}
        </LinkButton>
      </div>
    </Dialog>
  );
}

function LinkLine({ label, link }: { label: string; link: string }) {
  async function copy() {
    try {
      await navigator.clipboard.writeText(link);
      toast(t('campaign.copied'));
    } catch {
      toast(t('campaign.copyFailed'), true); // the browser has not allowed it
    }
  }
  return (
    <Field label={label}>
      {(attributes) => (
        <div className="link-line">
          <input {...attributes} readOnly value={link} onFocus={({ target }) => target.select()} />
          <Button icon={Copy} onClick={copy}>
            {t('campaign.copy')}
          </Button>
        </div>
      )}
    </Field>
  );
}
