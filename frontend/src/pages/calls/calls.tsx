import { keepPreviousData } from '@tanstack/react-query';
import { Smartphone } from 'lucide-react';
import { useState } from 'react';
import { $api } from '@/api/client';
import { useBranch } from '@/api/lists';
import { useMe } from '@/api/me';
import { t } from '@/i18n';
import { formatMoment, formatPhone } from '@/i18n/format';
import { Button } from '@/ui/button';
import { Dialog } from '@/ui/dialog';
import {
  Chip,
  Empty,
  Facts,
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
import {
  CallDialog,
  CallIcon,
  nameOf,
  NotConnected,
  resultOf,
  roleOf,
  type Call,
  useSeat,
} from './parts';
import { softphone } from './softphone';

const SHOWN = ['all', 'missed'] as const;
const DIRECTIONS = ['in', 'out'] as const;

/** Is the telephone of this browser connected, and how to have it on a telephone too. */
function MySeat() {
  const seat = useSeat().data;
  const { isReady } = softphone.use();
  const [isOpen, setOpen] = useState(false);
  if (!seat) return null;
  return (
    <>
      <Chip tone={isReady ? 'good' : 'warn'}>
        {t(isReady ? 'softphone.ready' : 'softphone.connecting')}
      </Chip>
      {seat.desk && (
        <Button size="small" icon={Smartphone} onClick={() => setOpen(true)}>
          {t('softphone.desk')}
        </Button>
      )}
      {isOpen && seat.desk && (
        <Dialog title={t('softphone.desk')} onClose={() => setOpen(false)}>
          <p className="muted">{t('softphone.deskHint')}</p>
          <Facts
            rows={[
              [t('softphone.address'), seat.address],
              [t('softphone.login'), seat.desk.login],
              [t('softphone.password'), seat.desk.password],
            ]}
          />
        </Dialog>
      )}
    </>
  );
}

export function CallsPage() {
  const { centre } = useMe();
  const filters = useFilters();
  const [opened, setOpened] = useState<Call | null>(null);
  const shown = SHOWN.find((name) => name === filters.get('show')) ?? 'all';
  const direction = DIRECTIONS.find((name) => name === filters.get('direction'));
  const query = $api.useQuery(
    'get',
    '/calls',
    {
      params: {
        query: {
          q: filters.sent('q'),
          needs_call_back: shown === 'missed' || undefined,
          direction,
          branch_id: useBranch(),
          ...filters.paging,
        },
      },
    },
    { placeholderData: keepPreviousData, refetchInterval: 30_000 },
  );
  const isFiltered = Boolean(filters.get('q') || direction);
  return (
    <Page title={t('menu.calls')} actions={<MySeat />}>
      <div className="filters">
        <Segments
          label={t('menu.calls')}
          value={shown}
          options={SHOWN.map((value) => ({ value, label: t(`call.show.${value}`) }))}
          onChange={(show) => filters.set({ show, direction: null })}
        />
        <SearchBox
          label={t('call.search')}
          value={filters.get('q')}
          onChange={(q) => filters.set({ q })}
        />
        {shown === 'all' && (
          <FilterSelect
            label={t('call.direction')}
            value={filters.get('direction')}
            options={DIRECTIONS.map((value) => ({ value, label: t(`callDirection.${value}`) }))}
            onChange={(value) => filters.set({ direction: value })}
          />
        )}
      </div>
      <Sheet isFlush>
        <Load query={query}>
          {({ items, total }) =>
            items.length ? (
              <>
                <Table
                  rows={items}
                  rowKey={(row) => row.id}
                  onOpen={setOpened}
                  columns={[
                    { title: t('call.who'), cell: (row) => <Who call={row} /> },
                    {
                      title: t('common.phone'),
                      cell: (row) =>
                        row.person?.name &&
                        row.phone_number && (
                          <span className="number">{formatPhone(row.phone_number)}</span>
                        ),
                    },
                    { title: t('call.result'), cell: resultOf },
                    { title: t('call.member'), cell: (row) => row.member?.name },
                    { title: t('call.note'), cell: (row) => row.note, isWideOnly: true },
                    {
                      title: t('call.when'),
                      cell: (row) => formatMoment(row.started_at),
                      isNumber: true,
                    },
                  ]}
                />
                <Pager total={total} filters={filters} />
              </>
            ) : centre.has_phone_line || isFiltered ? (
              <Empty
                text={t(
                  isFiltered
                    ? 'common.nothingFound'
                    : shown === 'missed'
                      ? 'call.nobodyWaits'
                      : 'call.noneYet',
                )}
              />
            ) : (
              <NotConnected />
            )
          }
        </Load>
      </Sheet>
      {opened && <CallDialog call={opened} onClose={() => setOpened(null)} />}
    </Page>
  );
}

function Who({ call }: { call: Call }) {
  const role = roleOf(call);
  return (
    <span className="call-who">
      <CallIcon call={call} />
      <span>
        {nameOf(call)}
        {role && <small>{role}</small>}
      </span>
    </span>
  );
}
