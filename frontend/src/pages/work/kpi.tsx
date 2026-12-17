import { Check, Target } from 'lucide-react';
import { useState } from 'react';
import { $api, api, type Schema } from '@/api/client';
import { useCan } from '@/api/me';
import { send } from '@/api/query';
import { t } from '@/i18n';
import { formatNumber } from '@/i18n/format';
import { MonthPicker, useMonth } from '@/pages/pay/month-picker';
import { Button } from '@/ui/button';
import { Dialog } from '@/ui/dialog';
import { FormBody, plainNumber, TextField, useForm } from '@/ui/form';
import { toast } from '@/ui/overlays';
import { Empty, Load, Sheet } from '@/ui/page';
import { Table } from '@/ui/table';

type Metric = Schema['KpiMetric'];
type Kpi = Schema['KpiRead'];
type Person = Schema['PersonKpi'];

const TEACHING: Metric[] = [
  'lessons',
  'attendance',
  'kept',
  'exams',
  'homework',
  'prompt',
  'observation',
];
const CALLING: Metric[] = ['leads_won', 'tasks_done'];
const METRICS = [...TEACHING, ...CALLING];

function show(metric: Metric, value: string): string {
  const number = formatNumber(value);
  return metric === 'lessons' || metric === 'observation' ? number : `${number}%`;
}

const isMet = (kpi: Kpi, metric: Metric, value: string) =>
  kpi.goals[metric] !== undefined && Number(value) >= Number(kpi.goals[metric]);

function Value({ kpi, person, metric }: { kpi: Kpi; person: Person; metric: Metric }) {
  const value = person.values[metric];
  if (value === undefined) return null;
  return (
    <span className="kpi__value">
      {show(metric, value)}
      {isMet(kpi, metric, value) && <Check aria-label={t('kpi.met')} />}
    </span>
  );
}

// --- everybody ------------------------------------------------------------

export function KpiTab() {
  const canManage = useCan()('staff.manage');
  const [isSetting, setSetting] = useState(false);
  const month = useMonth();
  const query = $api.useQuery('get', '/kpi', { params: { query: { month } } });
  return (
    <>
      <div className="filters">
        <MonthPicker />
        {canManage && query.data && (
          <Button icon={Target} onClick={() => setSetting(true)}>
            {t('kpi.goals')}
          </Button>
        )}
      </div>
      <Load query={query}>
        {(kpi) => (
          <>
            <People kpi={kpi} metrics={TEACHING} title={t('kpi.teachers')} />
            <People kpi={kpi} metrics={CALLING} title={t('kpi.callers')} />
            {!kpi.people.length && (
              <Sheet>
                <Empty text={t('kpi.empty')} />
              </Sheet>
            )}
            {isSetting && <GoalsDialog goals={kpi.goals} onClose={() => setSetting(false)} />}
          </>
        )}
      </Load>
    </>
  );
}

function People({ kpi, metrics, title }: { kpi: Kpi; metrics: Metric[]; title: string }) {
  const people = kpi.people.filter(({ values }) => metrics.some((metric) => values[metric]));
  if (!people.length) return null;
  const goals = metrics.filter((metric) => kpi.goals[metric] !== undefined);
  const metOf = (person: Person) =>
    goals.filter((metric) => {
      const value = person.values[metric];
      return value !== undefined && isMet(kpi, metric, value);
    }).length;
  return (
    <Sheet isFlush title={title}>
      <div className="table-tight">
        <Table
          rows={people}
          rowKey={({ staff }) => staff.id}
          to={({ staff }) => `/staff/${staff.id}`}
          columns={[
            { title: t('staff.name'), cell: ({ staff }) => staff.name },
            ...metrics.map((metric) => ({
              title: t(`kpi.${metric}`),
              cell: (person: Person) => (
                <>
                  <span className="narrow-only">{t(`kpi.${metric}`)} </span>
                  <Value kpi={kpi} person={person} metric={metric} />
                </>
              ),
              isWideOnly: metrics.length > 2,
            })),
            ...(goals.length
              ? [
                  {
                    title: t('kpi.goals'),
                    cell: (person: Person) =>
                      t('kpi.metOf', {
                        met: metOf(person),
                        total: goals.filter((metric) => person.values[metric] !== undefined)
                          .length,
                      }),
                    isNumber: true,
                  },
                ]
              : []),
          ]}
        />
      </div>
    </Sheet>
  );
}

function GoalsDialog({ goals, onClose }: { goals: Kpi['goals']; onClose: () => void }) {
  const form = useForm(
    Object.fromEntries(METRICS.map((metric) => [metric, plainNumber(goals[metric])])) as Record<
      Metric,
      string
    >,
    async (values) => {
      const set = Object.entries(values).filter(([, value]) => value !== '');
      await send(api.PUT('/kpi/goals', { body: { goals: Object.fromEntries(set) } }));
      toast(t('common.saved'));
      onClose();
    },
  );
  return (
    <Dialog title={t('kpi.goals')} onClose={onClose}>
      <p>{t('kpi.goalsText')}</p>
      <FormBody form={form} action={t('action.save')} onCancel={onClose}>
        <div className="kpi-goals">
          {METRICS.map((metric) => (
            <TextField
              key={metric}
              form={form}
              name={metric}
              label={t(`kpi.${metric}`)}
              hint={t(`kpiHint.${metric}`)}
              type="number"
              min={1}
              max={metric === 'observation' ? 5 : metric === 'lessons' ? 1000 : 100}
              step={metric === 'observation' ? 0.1 : 1}
              isOptional
            />
          ))}
        </div>
      </FormBody>
    </Dialog>
  );
}

// --- one person -----------------------------------------------------------

/** Every number with its goal. */
export function KpiFacts({ kpi }: { kpi: Kpi }) {
  const [person] = kpi.people;
  if (!person) return <p className="muted">{t('kpi.nothing')}</p>;
  return (
    <ul className="kpi">
      {METRICS.filter((metric) => person.values[metric] !== undefined).map((metric) => (
        <li key={metric}>
          <span>
            {t(`kpi.${metric}`)}
            <small>{t(`kpiHint.${metric}`)}</small>
          </span>
          <strong>
            <Value kpi={kpi} person={person} metric={metric} />
            {kpi.goals[metric] !== undefined && (
              <small>{t('kpi.goal', { value: show(metric, kpi.goals[metric]) })}</small>
            )}
          </strong>
        </li>
      ))}
    </ul>
  );
}

export function StaffKpi({ staffId }: { staffId: string }) {
  const month = useMonth();
  const params = { query: { month, staff_id: staffId } };
  const query = $api.useQuery('get', '/kpi', { params });
  return (
    <Sheet title={t('kpi.title')} actions={<MonthPicker />}>
      <Load query={query}>{(kpi) => <KpiFacts kpi={kpi} />}</Load>
    </Sheet>
  );
}
