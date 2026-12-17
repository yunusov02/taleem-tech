import { CalendarPlus, Pencil, Plus, Trash2, UserRoundPlus } from 'lucide-react';
import { useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router';
import { $api, api, type Schema } from '@/api/client';
import { useOpenGroups, useStages } from '@/api/lists';
import { useCan } from '@/api/me';
import { send } from '@/api/query';
import { t } from '@/i18n';
import { addDays, formatDay, formatMoment, formatTime, localDay, today } from '@/i18n/format';
import { Button, IconButton, LinkButton } from '@/ui/button';
import { useCustomFacts } from '@/ui/custom-fields';
import { Dialog } from '@/ui/dialog';
import { FormBody, orNull, SelectField, TextField, toOptions, useForm } from '@/ui/form';
import { ask, toast, useAction } from '@/ui/overlays';
import { Empty, Facts, Load, Page, Sheet, useLongRow } from '@/ui/page';
import { CallHistory, PhoneLink } from '@/pages/calls/parts';
import { LeadDialog } from './lead-form';
import { StageChip } from './leads';
import { ConvertDialog, leadName, useMoveLead } from './move';
import { TaskDialog, TaskList } from './tasks';

type Lead = Schema['LeadRead'];

export function LeadPage() {
  const { id = '' } = useParams();
  const query = $api.useQuery('get', '/leads/{lead_id}', { params: { path: { lead_id: id } } });
  return <Load query={query}>{(lead) => <LeadCard lead={lead} />}</Load>;
}

function LeadCard({ lead }: { lead: Lead }) {
  const can = useCan();
  const canManage = can('leads.manage');
  const navigate = useNavigate();
  const { run } = useAction();
  const { move, dialog } = useMoveLead();
  const stages = useStages();
  const custom = useCustomFacts('lead', lead.custom_values);
  const [opened, setOpened] = useState<'edit' | 'task' | 'trial' | 'convert' | null>(null);
  const close = () => setOpened(null);
  const row = useLongRow(lead.stage.id);

  async function remove() {
    const isSure = await ask({
      title: t('common.deleteSure', { name: leadName(lead) }),
      text: t('lead.deleteText'),
      action: t('action.delete'),
      isDangerous: true,
    });
    if (!isSure) return;
    const params = { path: { lead_id: lead.id } };
    const isDone = await run(
      () => send(api.DELETE('/leads/{lead_id}', { params }), { isLeaving: true }),
      t('common.deleted'),
    );
    if (isDone) navigate('/leads');
  }

  return (
    <Page
      title={leadName(lead)}
      back={{ to: '/leads', label: t('menu.leads') }}
      note={
        <>
          <PhoneLink number={lead.phone_number} />
          <StageChip stage={lead.stage} />
        </>
      }
      actions={
        canManage && (
          <>
            {lead.student_id ? (
              can('students.read') && (
                <LinkButton to={`/students/${lead.student_id}`}>{t('lead.student')}</LinkButton>
              )
            ) : (
              can('students.manage') && (
                <Button
                  variant="primary"
                  icon={UserRoundPlus}
                  onClick={() => setOpened('convert')}
                >
                  {t('lead.convert')}
                </Button>
              )
            )}
            <IconButton
              icon={Pencil}
              label={t('action.edit')}
              onClick={() => setOpened('edit')}
            />
            <IconButton icon={Trash2} label={t('action.delete')} onClick={remove} />
          </>
        )
      }
    >
      {canManage && (
        <div className="stages" role="group" aria-label={t('lead.stage')} ref={row}>
          {stages.map((stage) => (
            <button
              key={stage.id}
              type="button"
              data-kind={stage.kind}
              aria-pressed={stage.id === lead.stage.id}
              onClick={() => move(lead, stage)}
            >
              {stage.name}
            </button>
          ))}
        </div>
      )}
      <div className="columns">
        <div>
          <Sheet
            isFlush
            title={t('lead.tasks')}
            actions={
              canManage && (
                <>
                  {can('groups.read') && !lead.student_id && (
                    <Button size="small" icon={CalendarPlus} onClick={() => setOpened('trial')}>
                      {t('trial.set')}
                    </Button>
                  )}
                  <Button size="small" icon={Plus} onClick={() => setOpened('task')}>
                    {t('task.add')}
                  </Button>
                </>
              )
            }
          >
            <Tasks leadId={lead.id} />
          </Sheet>
          <CallHistory lead_id={lead.id} />
        </div>
        <div>
          <Sheet>
            <Facts
              rows={[
                [t('lead.course'), lead.course?.name],
                [t('lead.source'), t(`leadSource.${lead.source}`)],
                [t('menu.campaigns'), lead.campaign?.name],
                [
                  t('student.referredBy'),
                  lead.referred_by && (
                    <Link to={`/students/${lead.referred_by.id}`}>{lead.referred_by.name}</Link>
                  ),
                ],
                [t('common.branch'), lead.branch.name],
                [t('lead.assigned'), lead.assigned_to?.name ?? t('lead.nobody')],
                [t('lead.created'), formatMoment(lead.created_at)],
                [t('lead.notes'), lead.notes],
                [t('lead.lost'), lead.lost_reason && t(`lostReason.${lead.lost_reason}`)],
                [t('common.note'), lead.lost_comment],
                ...custom,
              ]}
            />
          </Sheet>
          <History leadId={lead.id} />
        </div>
      </div>
      {dialog}
      {opened === 'edit' && <LeadDialog lead={lead} onClose={close} />}
      {opened === 'task' && <TaskDialog leadId={lead.id} onClose={close} />}
      {opened === 'trial' && <TrialDialog lead={lead} onClose={close} />}
      {opened === 'convert' && <ConvertDialog lead={lead} onClose={close} />}
    </Page>
  );
}

function Tasks({ leadId }: { leadId: string }) {
  const query = $api.useQuery('get', '/lead-tasks', {
    params: { query: { lead_id: leadId, limit: 100 } },
  });
  return (
    <Load query={query}>
      {({ items }) =>
        items.length ? <TaskList tasks={items} isInLead /> : <Empty text={t('task.empty')} />
      }
    </Load>
  );
}

function History({ leadId }: { leadId: string }) {
  const stages = useStages();
  const query = $api.useQuery('get', '/leads/{lead_id}/history', {
    params: { path: { lead_id: leadId } },
  });
  return (
    <Sheet title={t('lead.history')}>
      <Load query={query}>
        {(changes) => (
          <ol className="plain-list">
            {changes.toReversed().map((change) => (
              <li key={change.created_at}>
                {stages.find(({ id }) => id === change.to_stage_id)?.name ?? t('common.deleted')}
                <small>{formatMoment(change.created_at)}</small>
              </li>
            ))}
          </ol>
        )}
      </Load>
    </Sheet>
  );
}

function TrialDialog({ lead, onClose }: { lead: Lead; onClose: () => void }) {
  const groups = useOpenGroups(lead.branch.id);
  const day = today();
  const form = useForm({ group_id: '', lesson_id: '', note: '' }, async (values) => {
    await send(
      api.PUT('/leads/{lead_id}/trial', {
        params: { path: { lead_id: lead.id } },
        body: { lesson_id: values.lesson_id, note: orNull(values.note) },
      }),
    );
    toast(t('trial.saved'));
    onClose();
  });
  const { group_id } = form.values;
  const lessons = $api
    .useQuery(
      'get',
      '/timetable/calendar',
      { params: { query: { day_from: day, day_to: addDays(day, 14), group_id } } },
      { enabled: !!group_id },
    )
    .data?.filter(
      ({ status, starts_at }) => status === 'planned' && Date.parse(starts_at) > Date.now(),
    );
  return (
    <Dialog title={t('trial.set')} onClose={onClose}>
      <FormBody form={form} action={t('trial.set')} onCancel={onClose}>
        <SelectField
          form={form}
          name="group_id"
          label={t('trial.group')}
          options={toOptions(groups)}
          onChange={() => form.set({ lesson_id: '' })}
        />
        {group_id && (
          <SelectField
            form={form}
            name="lesson_id"
            label={t('trial.lesson')}
            hint={lessons?.length === 0 ? t('trial.noLessons') : undefined}
            options={(lessons ?? []).map((lesson) => ({
              value: lesson.id,
              label: `${formatDay(localDay(lesson.starts_at))}, ${formatTime(lesson.starts_at)}`,
            }))}
          />
        )}
        <TextField form={form} name="note" label={t('common.note')} isOptional />
      </FormBody>
    </Dialog>
  );
}
