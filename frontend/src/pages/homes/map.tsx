import { keepPreviousData } from '@tanstack/react-query';
import { lazy, Suspense, useMemo } from 'react';
import { Link, useNavigate } from 'react-router';
import { $api, type Schema } from '@/api/client';
import { useBranch, useOpenGroups } from '@/api/lists';
import { useCan } from '@/api/me';
import { t } from '@/i18n';
import { formatNumber } from '@/i18n/format';
import { BarChart } from '@/ui/bars';
import { toOptions } from '@/ui/form';
import { Empty, FilterSelect, Load, Page, Sheet, useFilters } from '@/ui/page';
import { placeOf } from '@/ui/place';
import { Table } from '@/ui/table';
import { Figure } from '@/pages/analytics/figure';

const StudentsMap = lazy(async () => ({ default: (await import('@/ui/map')).StudentsMap }));

type Found = Schema['StudentMap'];
type Student = Found['students'][number];
const FARTHEST = 20;

export function MapPage() {
  const filters = useFilters();
  const branch = useBranch();
  const groups = useOpenGroups(branch);
  const group = filters.get('group');
  const query = $api.useQuery(
    'get',
    '/student-map',
    { params: { query: { branch_id: branch, group_id: group || undefined } } },
    { placeholderData: keepPreviousData },
  );
  return (
    <Page title={t('map.title')}>
      <div className="filters">
        <FilterSelect
          label={t('lesson.group')}
          value={group}
          options={toOptions(groups)}
          onChange={(id) => filters.set({ group: id })}
        />
      </div>
      <Load query={query}>{(found) => <Homes found={found} />}</Load>
    </Page>
  );
}

function distance(km: number | null): string {
  return km === null ? '' : t('map.km', { count: formatNumber(km) });
}

function Homes({ found }: { found: Found }) {
  const can = useCan();
  const navigate = useNavigate();
  const { branches, students, areas, distances, located, is_exact, alone } = found;
  const signs = useMemo(
    () =>
      branches.flatMap(({ id, name, ...rest }) => {
        const place = placeOf(rest);
        return place ? [{ id, name, ...place }] : [];
      }),
    [branches],
  );
  const dots = useMemo(
    () =>
      students.map((row) => ({
        id: row.id,
        latitude: row.latitude,
        longitude: row.longitude,
        title: row.name,
        note: [row.branch.name, distance(row.distance_km)].filter(Boolean).join(', '),
        isMarked: row.closer !== null,
      })),
    [students],
  );
  const squares = useMemo(
    () =>
      areas.map((row) => ({ ...row, title: t('map.studentsHere', { count: row.students }) })),
    [areas],
  );
  const missing = branches.filter((row) => placeOf(row) === null);

  return (
    <>
      <div className="numbers">
        <Figure
          name={t('map.located')}
          value={formatNumber(located)}
          note={t('map.ofAll', { count: formatNumber(found.students_total) })}
        />
        <Figure
          name={t('map.average')}
          value={found.average_km === null ? null : distance(found.average_km)}
          note={t('map.straight')}
        />
        <Figure
          name={t('map.closerElsewhere')}
          value={formatNumber(found.closer_elsewhere)}
          note={t('map.closerElsewhereNote')}
        />
      </div>
      {missing.length > 0 && (
        <p className="notice">
          {t('map.branchesMissing', { names: missing.map(({ name }) => name).join(', ') })}{' '}
          {can('branches.manage') && <Link to="/branches">{t('map.setBranches')}</Link>}
        </p>
      )}
      <Sheet isFlush>
        {located === 0 ? (
          <Empty text={t('map.empty')}>
            <p className="muted">{t('map.emptyHint')}</p>
          </Empty>
        ) : (
          <Suspense fallback={<div className="map map--large" aria-busy />}>
            <StudentsMap
              label={t('map.title')}
              branches={signs}
              dots={dots}
              areas={squares}
              onOpen={(id) => navigate(`/students/${id}`)}
            />
          </Suspense>
        )}
        {is_exact && located > 0 && (
          <p className="map-key">
            <span>{t('map.home')}</span>
            {found.closer_elsewhere > 0 && <span data-marked>{t('map.homeCloser')}</span>}
          </p>
        )}
        {!is_exact && located > 0 && (
          <p className="sheet__note">
            {t('map.squares')} {alone > 0 && t('map.alone', { count: alone })}
          </p>
        )}
      </Sheet>
      {distances.length > 0 && (
        <div className={is_exact ? 'columns' : 'below'}>
          {is_exact && <Farthest students={students} />}
          <Sheet title={t('map.distances')}>
            <BarChart
              series={[t('map.students')]}
              groups={distances.map(({ up_to_km: end, students: count }, index) => {
                const start = distances[index - 1]?.up_to_km ?? 0;
                return {
                  key: String(end),
                  label: end === null ? t('map.over', { start }) : `${start}–${end}`,
                  title:
                    end === null
                      ? t('map.overKm', { start })
                      : t('map.km', { count: `${start}–${end}` }),
                  values: [count],
                };
              })}
            />
            <p className="muted">{t('map.distancesNote')}</p>
          </Sheet>
        </div>
      )}
    </>
  );
}

function Farthest({ students }: { students: Student[] }) {
  const rows = students
    .filter(({ distance_km }) => distance_km !== null)
    .toSorted((a, b) => (b.distance_km ?? 0) - (a.distance_km ?? 0))
    .slice(0, FARTHEST);
  return (
    <Sheet title={t('map.farthest')} isFlush>
      <Table
        rows={rows}
        rowKey={(row) => row.id}
        columns={[
          {
            title: t('payment.student'),
            cell: (row) => (
              <>
                <Link to={`/students/${row.id}`}>{row.name}</Link>
                {row.closer && (
                  <small className="cell-note">
                    {t('map.closerTo', { name: row.closer.name })}
                  </small>
                )}
              </>
            ),
          },
          { title: t('common.branch'), cell: (row) => row.branch.name },
          {
            title: t('map.distance'),
            cell: (row) => distance(row.distance_km),
            isNumber: true,
          },
        ]}
      />
    </Sheet>
  );
}
