import { keepPreviousData } from '@tanstack/react-query';
import { Plus } from 'lucide-react';
import { useState } from 'react';
import { $api, type Schema } from '@/api/client';
import { t } from '@/i18n';
import { formatDate, formatMoment, formatPhone, localDay } from '@/i18n/format';
import { Button } from '@/ui/button';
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
  type Tone,
} from '@/ui/page';
import { Table } from '@/ui/table';
import { CandidateDialog, STAGES } from './candidate';
import { VacancyDialog, VacancyForm } from './vacancy';

type Vacancy = Schema['VacancyRead'];
type Candidate = Schema['CandidateRead'];

const TONES: Record<Schema['CandidateStage'], Tone> = {
  new: 'warn',
  interview: 'info',
  trial: 'info',
  hired: 'good',
  rejected: 'off',
};

/** Whom the centre is looking for, and who has answered. */
export function HiringPage() {
  const filters = useFilters();
  const vacancies = $api.useQuery('get', '/vacancies');
  const isVacancies = filters.get('tab') === 'vacancies';
  const [isAdding, setAdding] = useState(false);
  const [opened, setOpened] = useState<string | null>(null);
  const shown = vacancies.data?.find(({ id }) => id === opened);
  return (
    <Page
      title={t('menu.hiring')}
      actions={
        <Button variant="primary" icon={Plus} onClick={() => setAdding(true)}>
          {t(isVacancies ? 'vacancy.new' : 'candidate.new')}
        </Button>
      }
    >
      <div className="filters">
        <Segments
          label={t('menu.hiring')}
          value={isVacancies ? 'vacancies' : 'candidates'}
          options={[
            { value: 'candidates', label: t('candidate.all') },
            { value: 'vacancies', label: t('vacancy.all') },
          ]}
          onChange={(tab) =>
            filters.set({
              tab: tab === 'vacancies' ? tab : null,
              q: null,
              stage: null,
              vacancy: null,
            })
          }
        />
        {!isVacancies && <CandidateFilters vacancies={vacancies.data ?? []} />}
      </div>
      <Sheet isFlush>
        {isVacancies ? (
          <Load query={vacancies}>
            {(rows) => <Vacancies rows={rows} onOpen={({ id }) => setOpened(id)} />}
          </Load>
        ) : (
          <Candidates vacancies={vacancies.data ?? []} />
        )}
      </Sheet>
      {isAdding && isVacancies && (
        <VacancyForm
          onClose={() => setAdding(false)}
          onSaved={(id) => {
            setAdding(false);
            setOpened(id);
          }}
        />
      )}
      {isAdding && !isVacancies && (
        <CandidateDialog vacancies={vacancies.data ?? []} onClose={() => setAdding(false)} />
      )}
      {shown && <VacancyDialog vacancy={shown} onClose={() => setOpened(null)} />}
    </Page>
  );
}

function CandidateFilters({ vacancies }: { vacancies: Vacancy[] }) {
  const filters = useFilters();
  return (
    <>
      <SearchBox
        label={t('candidate.search')}
        value={filters.get('q')}
        onChange={(q) => filters.set({ q })}
      />
      <FilterSelect
        label={t('vacancy.one')}
        value={filters.get('vacancy')}
        options={vacancies.map(({ id, title }) => ({ value: id, label: title }))}
        onChange={(vacancy) => filters.set({ vacancy })}
      />
      <FilterSelect
        label={t('candidate.stage')}
        value={filters.get('stage')}
        options={STAGES.map((value) => ({ value, label: t(`candidateStage.${value}`) }))}
        onChange={(stage) => filters.set({ stage })}
      />
    </>
  );
}

function Candidates({ vacancies }: { vacancies: Vacancy[] }) {
  const filters = useFilters();
  const [opened, setOpened] = useState<Candidate | null>(null);
  const params = {
    query: {
      q: filters.sent('q'),
      vacancy_id: filters.sent('vacancy'),
      stage: filters.sent<Schema['CandidateStage']>('stage'),
      ...filters.paging,
    },
  };
  const query = $api.useQuery(
    'get',
    '/candidates',
    { params },
    { placeholderData: keepPreviousData },
  );
  const isFiltered = ['q', 'vacancy', 'stage'].some((name) => filters.get(name));
  return (
    <Load query={query}>
      {({ items, total }) => (
        <>
          {items.length ? (
            <Table
              rows={items}
              rowKey={(row) => row.id}
              onOpen={setOpened}
              columns={[
                { title: t('candidate.name'), cell: (row) => row.name },
                {
                  title: t('common.phone'),
                  cell: (row) => (
                    <span className="number">{formatPhone(row.phone_number)}</span>
                  ),
                },
                { title: t('vacancy.one'), cell: (row) => row.vacancy?.title },
                {
                  title: t('candidate.stage'),
                  cell: (row) => (
                    <Chip tone={TONES[row.stage]}>{t(`candidateStage.${row.stage}`)}</Chip>
                  ),
                },
                {
                  title: t('candidate.meeting'),
                  cell: (row) => row.meeting_at && formatMoment(row.meeting_at),
                  isWideOnly: true,
                },
                {
                  title: t('candidate.cameOn'),
                  cell: (row) => formatDate(localDay(row.created_at)),
                  isWideOnly: true,
                },
              ]}
            />
          ) : (
            <Empty text={t(isFiltered ? 'common.nothingFound' : 'candidate.empty')} />
          )}
          <Pager total={total} filters={filters} />
          {opened && (
            <CandidateDialog
              candidate={opened}
              vacancies={vacancies}
              onClose={() => setOpened(null)}
            />
          )}
        </>
      )}
    </Load>
  );
}

function Vacancies({ rows, onOpen }: { rows: Vacancy[]; onOpen: (row: Vacancy) => void }) {
  if (!rows.length) return <Empty text={t('vacancy.empty')} />;
  return (
    <Table
      rows={rows}
      rowKey={(row) => row.id}
      onOpen={onOpen}
      columns={[
        { title: t('vacancy.title'), cell: (row) => row.title },
        {
          title: t('common.branch'),
          cell: (row) => row.branch?.name ?? t('common.allBranches'),
        },
        { title: t('vacancy.pay'), cell: (row) => row.pay, isWideOnly: true },
        {
          title: t('common.status'),
          cell: (row) => (
            <Chip tone={row.is_open ? 'good' : 'off'}>
              {t(row.is_open ? 'vacancy.open' : 'vacancy.closed')}
            </Chip>
          ),
        },
        {
          title: t('candidate.all'),
          cell: (row) =>
            row.new
              ? t('vacancy.countNew', { count: row.candidates, new: row.new })
              : t('vacancy.count', { count: row.candidates }),
          isNumber: true,
        },
      ]}
    />
  );
}
