import type { UseQueryResult } from '@tanstack/react-query';
import { ArrowLeft, Inbox, Search } from 'lucide-react';
import { useEffect, useRef, useState, type ReactNode } from 'react';
import { Link, useSearchParams } from 'react-router';
import { pageTitle } from '@/api/brand';
import { problem } from '@/api/problem';
import { t } from '@/i18n';
import { Button } from './button';

export function Page({
  title,
  note,
  back,
  actions,
  children,
}: {
  title: string;
  note?: ReactNode;
  back?: { to: string; label: string };
  actions?: ReactNode;
  children: ReactNode;
}) {
  useEffect(() => {
    document.title = pageTitle(title);
  }, [title]);
  return (
    <>
      <header className="page-head">
        <div className="page-head__text">
          {back && (
            <Link to={back.to} className="page-head__back">
              <ArrowLeft aria-hidden />
              {back.label}
            </Link>
          )}
          <h1>{title}</h1>
          {note && <div className="page-head__note">{note}</div>}
        </div>
        {actions && <div className="page-head__actions">{actions}</div>}
      </header>
      {children}
    </>
  );
}

export function Sheet({
  title,
  actions,
  isFlush,
  children,
}: {
  title?: ReactNode;
  actions?: ReactNode;
  isFlush?: boolean;
  children: ReactNode;
}) {
  return (
    <section className={isFlush ? 'sheet sheet--flush' : 'sheet'}>
      {(title || actions) && (
        <header className="sheet__head">
          {title && <h2>{title}</h2>}
          {actions && <div className="sheet__actions">{actions}</div>}
        </header>
      )}
      {children}
    </section>
  );
}

// --- waiting, failure, nothing --------------------------------------------

export function Loading() {
  return (
    <div className="state" role="status">
      <span className="spinner spinner--large" aria-hidden />
      <span className="visually-hidden">{t('common.loading')}</span>
    </div>
  );
}

export function Failure({ error, onRetry }: { error: unknown; onRetry?: () => void }) {
  return (
    <div className="state" role="alert">
      <p>{problem(error)}</p>
      {onRetry && <Button onClick={onRetry}>{t('action.retry')}</Button>}
    </div>
  );
}

export function Empty({ text, children }: { text?: string; children?: ReactNode }) {
  return (
    <div className="state">
      <Inbox aria-hidden />
      <p>{text ?? t('common.empty')}</p>
      {children}
    </div>
  );
}

export function Load<Data>({
  query,
  children,
}: {
  query: UseQueryResult<Data, unknown>;
  children: (data: Data) => ReactNode;
}) {
  if (query.data !== undefined) return children(query.data);
  if (query.error) return <Failure error={query.error} onRetry={() => query.refetch()} />;
  return <Loading />;
}

// --- filters: they live in the address, so "back" and links keep them -----

export const PAGE_SIZE = 25;

export function useFilters() {
  const [params, setParams] = useSearchParams();
  const page = Math.max(1, Number(params.get('page')) || 1);
  return {
    get: (name: string) => params.get(name) ?? '',
    /** For the API: a filter that is not set is left out. */
    sent: <Value extends string = string>(name: string) =>
      (params.get(name) as Value | null) ?? undefined,
    set(changes: Record<string, string | null>) {
      setParams(
        (old) => {
          const next = new URLSearchParams(old);
          if (!('page' in changes)) next.delete('page');
          for (const [name, value] of Object.entries(changes)) {
            if (value) next.set(name, value);
            else next.delete(name);
          }
          return next;
        },
        { replace: true },
      );
    },
    page,
    paging: { skip: (page - 1) * PAGE_SIZE, limit: PAGE_SIZE },
  };
}

export type Filters = ReturnType<typeof useFilters>;

/** Asks the server when the person stops typing. */
export function SearchBox({
  value,
  onChange,
  label,
}: {
  value: string;
  onChange: (value: string) => void;
  label?: string;
}) {
  const [typed, setTyped] = useState(value);
  useEffect(() => {
    if (typed === value) return;
    const timer = setTimeout(() => onChange(typed), 300);
    return () => clearTimeout(timer);
  });
  return (
    <div className="search">
      <Search aria-hidden />
      <input
        type="search"
        value={typed}
        placeholder={label ?? t('action.search')}
        aria-label={label ?? t('action.search')}
        onChange={(event) => setTyped(event.target.value)}
      />
    </div>
  );
}

export function FilterSelect({
  label,
  value,
  options,
  onChange,
}: {
  label: string;
  value: string;
  options: { value: string; label: string }[];
  onChange: (value: string) => void;
}) {
  return (
    <select
      className="filter"
      aria-label={label}
      value={value}
      data-chosen={value ? true : undefined}
      onChange={(event) => onChange(event.target.value)}
    >
      <option value="">{label}</option>
      {options.map((option) => (
        <option key={option.value} value={option.value}>
          {option.label}
        </option>
      ))}
    </select>
  );
}

/** From one day to another. An empty field of a day does not say by itself which it is. */
export function FilterDays({ filters }: { filters: Filters }) {
  const from = filters.get('from');
  const to = filters.get('to');
  return (
    <>
      <label className="filter filter--day" data-chosen={from ? true : undefined}>
        <span>{t('payment.dayFrom')}</span>
        <input
          type="date"
          value={from}
          max={to || undefined}
          onChange={(event) => filters.set({ from: event.target.value })}
        />
      </label>
      <label className="filter filter--day" data-chosen={to ? true : undefined}>
        <span>{t('payment.dayTo')}</span>
        <input
          type="date"
          value={to}
          min={from || undefined}
          onChange={(event) => filters.set({ to: event.target.value })}
        />
      </label>
    </>
  );
}

/**
 * On a phone a long row is scrolled: what is chosen must be seen, and so must be
 * that there is more. The styles fade the side with `data-before` or `data-after`.
 */
export function useLongRow(chosen: string) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const row = ref.current;
    const button = row?.querySelector<HTMLElement>('[aria-pressed="true"]');
    if (row && button) row.scrollLeft = button.offsetLeft - 40;
  }, [chosen]);
  useEffect(() => {
    const row = ref.current;
    if (!row) return;
    const look = () => {
      row.toggleAttribute('data-before', row.scrollLeft > 2);
      row.toggleAttribute('data-after', row.scrollLeft + row.clientWidth < row.scrollWidth - 2);
    };
    look();
    const observer = new ResizeObserver(look);
    observer.observe(row);
    row.addEventListener('scroll', look, { passive: true });
    return () => {
      observer.disconnect();
      row.removeEventListener('scroll', look);
    };
  }, []);
  return ref;
}

/** The same data in another way, or another part of it. */
export function Segments<Value extends string>({
  label,
  value,
  options,
  onChange,
}: {
  label: string;
  value: Value;
  options: { value: Value; label: string }[];
  onChange: (value: Value) => void;
}) {
  const group = useLongRow(value);
  return (
    <div className="segments" role="group" aria-label={label} ref={group}>
      {options.map((option) => (
        <button
          key={option.value}
          type="button"
          aria-pressed={option.value === value}
          onClick={() => onChange(option.value)}
        >
          {option.label}
        </button>
      ))}
    </div>
  );
}

export function Pager({ total, filters }: { total: number; filters: Filters }) {
  const { page } = filters;
  if (total <= PAGE_SIZE && page === 1) return null;
  const from = (page - 1) * PAGE_SIZE + 1;
  return (
    <nav className="pager">
      <span>{t('pager.range', { from, to: Math.min(total, page * PAGE_SIZE), total })}</span>
      <Button
        size="small"
        disabled={page === 1}
        onClick={() => filters.set({ page: String(page - 1) })}
      >
        {t('pager.previous')}
      </Button>
      <Button
        size="small"
        disabled={page * PAGE_SIZE >= total}
        onClick={() => filters.set({ page: String(page + 1) })}
      >
        {t('pager.next')}
      </Button>
    </nav>
  );
}

export type Tone = 'good' | 'warn' | 'bad' | 'info' | 'off';

export function Chip({ tone = 'info', children }: { tone?: Tone; children: ReactNode }) {
  return <span className={`chip chip--${tone}`}>{children}</span>;
}

/** Name and value pairs of a profile. */
export function Facts({ rows }: { rows: [string, ReactNode][] }) {
  return (
    <dl className="facts">
      {rows
        .filter(([, value]) => value !== null && value !== undefined && value !== '')
        .map(([name, value]) => (
          <div key={name}>
            <dt>{name}</dt>
            <dd>{value}</dd>
          </div>
        ))}
    </dl>
  );
}
