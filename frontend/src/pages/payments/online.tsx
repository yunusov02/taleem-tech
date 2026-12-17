import { keepPreviousData } from '@tanstack/react-query';
import { FileSpreadsheet } from 'lucide-react';
import { useState } from 'react';
import { $api, api, type Schema } from '@/api/client';
import { send } from '@/api/query';
import { problem } from '@/api/problem';
import { t } from '@/i18n';
import { formatDay, formatMoment, formatMoney, today } from '@/i18n/format';
import { Button } from '@/ui/button';
import { Dialog } from '@/ui/dialog';
import { Balance } from '@/ui/money';
import { Chip, Empty, FilterSelect, Load, Pager, Sheet, useFilters } from '@/ui/page';
import { Table } from '@/ui/table';

type Online = Schema['OnlinePaymentRead'];
type Kind = Online['provider'];

const KINDS: Kind[] = ['payme', 'click', 'uzum'];
const STATES: Online['state'][] = ['created', 'paid', 'cancelled', 'refunded'];
const TONE = { created: 'info', paid: 'good', cancelled: 'off', refunded: 'warn' } as const;

export function OnlinePayments() {
  const filters = useFilters();
  const [isComparing, setComparing] = useState(false);
  const days = $api.useQuery('get', '/online-payments/days');
  const query = $api.useQuery(
    'get',
    '/online-payments',
    {
      params: {
        query: {
          provider: filters.sent<Kind>('provider'),
          state: filters.sent<Online['state']>('state'),
          ...filters.paging,
        },
      },
    },
    { placeholderData: keepPreviousData },
  );
  return (
    <>
      <Sheet
        title={t('online.days')}
        actions={
          <Button size="small" icon={FileSpreadsheet} onClick={() => setComparing(true)}>
            {t('online.compare')}
          </Button>
        }
      >
        <Load query={days}>{(rows) => <Days rows={rows} />}</Load>
      </Sheet>
      <div className="filters filters--next">
        <FilterSelect
          label={t('payment.method')}
          value={filters.get('provider')}
          options={KINDS.map((value) => ({ value, label: t(`method.${value}`) }))}
          onChange={(provider) => filters.set({ provider })}
        />
        <FilterSelect
          label={t('common.status')}
          value={filters.get('state')}
          options={STATES.map((value) => ({ value, label: t(`onlineState.${value}`) }))}
          onChange={(state) => filters.set({ state })}
        />
      </div>
      <Sheet isFlush>
        <Load query={query}>
          {({ items, total }) =>
            items.length ? (
              <>
                <Rows rows={items} />
                <Pager total={total} filters={filters} />
              </>
            ) : (
              <Empty text={t('online.empty')} />
            )
          }
        </Load>
      </Sheet>
      {isComparing && <CompareDialog onClose={() => setComparing(false)} />}
    </>
  );
}

function Days({ rows }: { rows: Schema['OnlineDay'][] }) {
  if (!rows.length) return <p className="muted">{t('online.noDays')}</p>;
  return (
    <Table
      rows={rows}
      rowKey={(row) => `${row.day} ${row.provider}`}
      columns={[
        { title: t('common.date'), cell: (row) => formatDay(row.day) },
        { title: t('payment.method'), cell: (row) => t(`method.${row.provider}`) },
        { title: t('online.count'), cell: (row) => row.count, isNumber: true },
        { title: t('online.paid'), cell: (row) => formatMoney(row.paid), isNumber: true },
        {
          title: t('online.refunded'),
          cell: (row) => Number(row.refunded) > 0 && <Balance value={`-${row.refunded}`} />,
          isNumber: true,
        },
      ]}
    />
  );
}

function Rows({ rows }: { rows: Online[] }) {
  return (
    <Table
      rows={rows}
      rowKey={(row) => row.id}
      columns={[
        { title: t('payment.student'), cell: (row) => `${row.student.name} (${row.student.code})` },
        { title: t('common.time'), cell: (row) => formatMoment(row.paid_at ?? row.created_at) },
        { title: t('payment.method'), cell: (row) => t(`method.${row.provider}`) },
        { title: t('online.number'), cell: (row) => row.external_id, isWideOnly: true },
        {
          title: t('common.status'),
          cell: (row) => <Chip tone={TONE[row.state]}>{t(`onlineState.${row.state}`)}</Chip>,
        },
        {
          title: t('online.receipt'),
          cell: (row) =>
            row.receipt_url && (
              <a href={row.receipt_url} target="_blank" rel="noreferrer">
                {t('online.open')}
              </a>
            ),
          isWideOnly: true,
        },
        { title: t('common.amount'), cell: (row) => formatMoney(row.amount), isNumber: true },
      ]}
    />
  );
}

function CompareDialog({ onClose }: { onClose: () => void }) {
  const providers = $api.useQuery('get', '/online-payments/providers');
  const [chosen, setChosen] = useState('');
  const [from, setFrom] = useState(today());
  const [to, setTo] = useState(today());
  const [result, setResult] = useState<Schema['Comparison'] | null>(null);
  const [failure, setFailure] = useState<string | null>(null);
  const [isBusy, setBusy] = useState(false);

  async function upload(provider_id: string, file: File) {
    setBusy(true);
    setFailure(null);
    setResult(null);
    try {
      const request = api.POST('/online-payments/compare', {
        params: { query: { provider_id, day_from: from, day_to: to } },
        body: { file: '' },
        bodySerializer: () => {
          const form = new FormData();
          form.append('file', file);
          return form;
        },
      });
      setResult(await send(request));
    } catch (error) {
      setFailure(problem(error));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Dialog title={t('online.compare')} onClose={onClose}>
      <p className="muted">{t('online.compareText')}</p>
      <Load query={providers}>
        {(rows) => {
          const provider = chosen || rows[0]?.id;
          if (!provider) return <Empty text={t('online.notConnected')} />;
          return (
            <>
              <div className="filters">
                <select
                  className="filter"
                  aria-label={t('payment.method')}
                  value={provider}
                  onChange={(event) => setChosen(event.target.value)}
                >
                  {rows.map(({ id, kind }) => (
                    <option key={id} value={id}>
                      {t(`method.${kind}`)}
                    </option>
                  ))}
                </select>
                <input
                  type="date"
                  className="filter"
                  aria-label={t('payment.dayFrom')}
                  value={from}
                  max={to}
                  onChange={(event) => setFrom(event.target.value)}
                />
                <input
                  type="date"
                  className="filter"
                  aria-label={t('payment.dayTo')}
                  value={to}
                  min={from}
                  onChange={(event) => setTo(event.target.value)}
                />
              </div>
              <label className="drop">
                {isBusy ? <span className="spinner" aria-hidden /> : <FileSpreadsheet aria-hidden />}
                <strong>{t('online.file')}</strong>
                <input
                  type="file"
                  accept=".xlsx"
                  aria-label={t('online.file')}
                  disabled={isBusy || !from || !to}
                  onChange={(event) => {
                    const file = event.target.files?.[0];
                    if (file) void upload(provider, file);
                    event.target.value = '';
                  }}
                />
              </label>
            </>
          );
        }}
      </Load>
      {failure && (
        <p className="form-error" role="alert">
          {failure}
        </p>
      )}
      {result && <Result result={result} />}
    </Dialog>
  );
}

function Result({ result }: { result: Schema['Comparison'] }) {
  const { matched, only_here, not_paid_here, only_there } = result;
  const isClean = !only_here.length && !not_paid_here.length && !only_there.length;
  const names = (rows: Online[]) =>
    rows.map((row) => `${row.external_id}, ${row.student.name}, ${formatMoney(row.amount)}`);
  return (
    <div role="status" className="differences">
      <p>
        <strong>{t('online.matched', { count: matched })}</strong>{' '}
        {isClean && t('online.allMatched')}
      </p>
      <Difference title={t('online.onlyHere')} rows={names(only_here)} />
      <Difference title={t('online.notPaidHere')} rows={names(not_paid_here)} />
      <Difference title={t('online.onlyThere')} rows={only_there} />
    </div>
  );
}

function Difference({ title, rows }: { title: string; rows: string[] }) {
  if (!rows.length) return null;
  return (
    <>
      <h3>{title}</h3>
      <ul className="plain-list">
        {rows.map((row) => (
          <li key={row}>{row}</li>
        ))}
      </ul>
    </>
  );
}
