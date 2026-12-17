import { keepPreviousData } from '@tanstack/react-query';
import { MessageCircle } from 'lucide-react';
import { useState } from 'react';
import { $api, api, type Schema } from '@/api/client';
import { useBranch } from '@/api/lists';
import { send } from '@/api/query';
import { t } from '@/i18n';
import { addDays, formatDate, formatMoney, formatNumber, localDay, today } from '@/i18n/format';
import { Button } from '@/ui/button';
import { Dialog } from '@/ui/dialog';
import { ChoiceField, FormBody, TextAreaField, useForm } from '@/ui/form';
import { toast } from '@/ui/overlays';
import { Chip, Empty, Load, Loading, Segments, Sheet, useFilters } from '@/ui/page';
import { Table } from '@/ui/table';
import { PhoneLink } from '@/pages/calls/parts';
import { Figure } from './figure';

type Risky = Schema['RiskyStudent'];
type Reason = Schema['Reason'];

function explain({ reason, value }: Reason): string {
  return t(`risk.${reason}`, {
    value: reason === 'debt' ? formatMoney(value) : formatNumber(value),
  });
}

/** Who to call today. Those somebody has just talked with are out of the way. */
export function RisksTab() {
  const filters = useFilters();
  const with_quiet = filters.get('show') === 'all';
  const [chosen, setChosen] = useState<Risky | null>(null);
  const query = $api.useQuery(
    'get',
    '/analytics/risks',
    { params: { query: { branch_id: useBranch(), with_quiet } } },
    { placeholderData: keepPreviousData },
  );
  return (
    <Load query={query}>
      {(risks) => (
        <>
          <div className="numbers">
            <Figure name={t('risk.high')} value={formatNumber(risks.high)} />
            <Figure name={t('risk.medium')} value={formatNumber(risks.medium)} />
            <Figure name={t('risk.quiet')} value={formatNumber(risks.quiet)} />
          </div>
          <p className="hint-box pay-hint">
            {t('risk.how')} {risks.check && <Checked check={risks.check} />}
          </p>
          {risks.quiet > 0 && (
            <div className="filters">
              <Segments
                label={t('risk.show')}
                value={with_quiet ? 'all' : 'call'}
                options={[
                  { value: 'call', label: t('risk.toCall') },
                  { value: 'all', label: t('common.all') },
                ]}
                onChange={(show) => filters.set({ show: show === 'all' ? show : null })}
              />
            </div>
          )}
          <Sheet isFlush>
            {risks.students.length ? (
              <Table
                rows={risks.students}
                rowKey={({ student }) => student.id}
                to={({ student }) => `/students/${student.id}`}
                columns={[
                  {
                    title: t('risk.student'),
                    cell: (row) => (
                      <>
                        {row.student.name}
                        <small className="cell-note">{row.groups.join(', ')}</small>
                      </>
                    ),
                  },
                  {
                    title: t('risk.level'),
                    cell: (row) => (
                      <Chip tone={row.is_high ? 'bad' : 'warn'}>
                        {row.chance === null
                          ? t(row.is_high ? 'risk.isHigh' : 'risk.isMedium')
                          : t('risk.chance', { percent: row.chance })}
                      </Chip>
                    ),
                    isNumber: true,
                  },
                  {
                    title: t('risk.why'),
                    cell: (row) => (
                      <ul className="reasons">
                        {row.reasons.map((reason) => (
                          <li key={reason.reason}>{explain(reason)}</li>
                        ))}
                        {row.reasons.length === 0 && <li>{t('risk.similar')}</li>}
                      </ul>
                    ),
                  },
                  {
                    title: t('risk.contact'),
                    cell: (row) => (
                      <div className="risk-contact">
                        {row.phone && <PhoneLink number={row.phone} />}
                        {row.contact && (
                          <small>
                            {t('risk.talked', {
                              day: formatDate(localDay(row.contact.created_at)),
                              note: row.contact.note,
                            })}
                          </small>
                        )}
                        <Button
                          size="small"
                          icon={MessageCircle}
                          onClick={() => setChosen(row)}
                        >
                          {t('risk.talk')}
                        </Button>
                      </div>
                    ),
                  },
                ]}
              />
            ) : (
              <Empty text={t(risks.quiet ? 'risk.allCalled' : 'risk.empty')} />
            )}
          </Sheet>
          {chosen && <TalkDialog row={chosen} onClose={() => setChosen(null)} />}
        </>
      )}
    </Load>
  );
}

/** The same list some months ago: whether it can be trusted. */
function Checked({ check }: { check: Schema['RiskCheckRead'] }) {
  return (
    <span>
      {t('risk.checked', {
        from: formatDate(check.first_day),
        listed: check.listed,
        left: check.left,
        caught: check.caught,
      })}
    </span>
  );
}

const BREAKS = ['7', '14', '30'] as const;

function TalkDialog({ row: { student }, onClose }: { row: Risky; onClose: () => void }) {
  const params = { path: { student_id: student.id } };
  const before = $api.useQuery('get', '/analytics/risks/{student_id}/contacts', { params });
  const form = useForm({ note: '', days: '14' }, async ({ note, days }) => {
    const body = { note, quiet_days: Number(days) };
    await send(api.POST('/analytics/risks/{student_id}/contacts', { params, body }));
    toast(t('risk.saved'));
    onClose();
  });
  // Earlier talks make the dialog taller: they must not move a button under a finger.
  if (before.isPending)
    return (
      <Dialog title={student.name} onClose={onClose}>
        <Loading />
      </Dialog>
    );
  return (
    <Dialog title={student.name} onClose={onClose}>
      <FormBody form={form} action={t('risk.save')} onCancel={onClose}>
        <TextAreaField
          form={form}
          name="note"
          label={t('risk.note')}
          hint={t('risk.noteHint')}
        />
        <ChoiceField
          form={form}
          name="days"
          label={t('risk.until')}
          options={BREAKS.map((value) => ({ value, label: t(`risk.days${value}`) }))}
        />
        <p className="field__hint">
          {t('risk.untilHint', { day: formatDate(addDays(today(), Number(form.values.days))) })}
        </p>
      </FormBody>
      {before.data && before.data.length > 0 && (
        <section className="talks">
          <h3>{t('risk.before')}</h3>
          <ul className="plain-list">
            {before.data.map((contact) => (
              <li key={contact.id}>
                <span className="long-text">{contact.note}</span>
                <small>
                  {[formatDate(localDay(contact.created_at)), contact.created_by?.name]
                    .filter(Boolean)
                    .join(', ')}
                </small>
              </li>
            ))}
          </ul>
        </section>
      )}
    </Dialog>
  );
}
